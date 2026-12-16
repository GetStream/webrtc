#!/usr/bin/env python3
"""Writes a CycloneDX 1.6 SBOM of the third-party code linked into a release.

collect runs after a platform build. It asks gn which third_party libraries
the shipped targets link, the same way tools_webrtc/libs/generate_licenses.py
does for LICENSE.md, and reads each library's README.chromium and its pin in
DEPS. It writes one BOM per platform.

finalize runs where the release file exists. It merges the platform BOMs of
that file and records the file's SHA-256 on the root component.

  sbom.py collect --src SRC --platform ios --target //sdk:framework_objc \
      --out-dir OUT/ios-arm64-device [--out-dir ...] --output ios.cdx.json
  sbom.py finalize --part ios.cdx.json [--part ...] \
      --file WebRTC.xcframework.zip --version 156.0.7 --output webrtc-apple.cdx.json
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from urllib.parse import quote

SPEC_VERSION = "1.6"
REPOSITORY = "https://github.com/GetStream/webrtc"
SUPPLIER = {"name": "Stream.io Inc", "url": ["https://getstream.io"]}
PROPERTY_PREFIX = "io.getstream.webrtc:"

# The library name after the last third_party/ of a gn label, as
# tools_webrtc/libs/generate_licenses.py parses it for LICENSE.md.
LIBRARY_NAME = re.compile(r"^.*/third_party/(rust/\w+/\w+|[\w\-+]+)")
RUST_STD = "//build/rust/std:"
# Libraries that are not in the shipped binary: generate_licenses.py's entries
# without a license (build tools, collections, compile-time Java), and SDKs
# the platform provides at run time.
NOT_SHIPPED = {
    "android_build_tools", "android_deps", "android_sdk", "android_toolchain",
    "androidx", "jdk", "ow2_asm", "rust/cxxbridge_macro/v1",
}
# README.chromium values that are not a version.
NO_VERSION = {"", "n/a", "na", "deps", "master", "main", "head", "git", "unknown", "0"}
COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
# SPDX ids the README.chromium files of WebRTC's dependencies use. Others,
# such as LicenseRef-* or Chromium's own names, are written as license names.
SPDX_IDS = {
    "0BSD", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "BSD-4-Clause",
    "BSL-1.0", "CC0-1.0", "dtoa", "IJG", "ISC", "Libpng", "MIT", "MPL-2.0", "NCSA",
    "OpenSSL", "Unicode-3.0", "Unicode-DFS-2016", "Unlicense", "Zlib",
}


def log(message):
    print(f"sbom: {message}", file=sys.stderr)


def parse_readme(path):
    """Returns the fields of a README.chromium, up to its Description."""
    fields = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as readme:
            for line in readme:
                line = line.rstrip("\n")
                if line.startswith("Description:"):
                    break
                key, sep, value = line.partition(":")
                if sep and key and not key.startswith(" ") and key not in fields:
                    fields[key.strip()] = value.strip()
    except FileNotFoundError:
        return None
    return fields


def parse_deps(path):
    """Returns {checkout path: (url, revision)} for the git entries of DEPS."""
    with open(path, encoding="utf-8") as deps_file:
        source = deps_file.read()

    def var(name):
        return "{%s}" % name

    scope = {"Var": var, "Str": str, "__builtins__": {"True": True, "False": False}}
    exec(compile(source, path, "exec"), scope)  # DEPS is gclient's Python dialect.
    variables = {key: value for key, value in scope.get("vars", {}).items() if isinstance(value, str)}

    def expand(value):
        for _ in range(5):
            if "{" not in value:
                break
            try:
                value = value.format(**variables)
            except (KeyError, IndexError, ValueError):
                break
        return value

    entries = {}
    for checkout, spec in scope.get("deps", {}).items():
        if isinstance(spec, dict):
            if spec.get("dep_type", "git") != "git":
                continue
            spec = spec.get("url")
        if not isinstance(spec, str):
            continue
        url, _, revision = expand(spec).rpartition("@")
        if url:
            entries[checkout] = (url, revision)
    return entries


def library_name(label):
    """Returns the third-party library a gn label belongs to, or None."""
    if label.startswith(RUST_STD):
        return "rust_stdlib"
    match = LIBRARY_NAME.match(label)
    return match.group(1) if match else None


def library_dir(src, label, name):
    """Returns the directory that holds the README.chromium of a library.

    A label can sit outside the library's own directory, such as
    //buildtools/third_party/libc++ for third_party/libc++, or inside a
    dependency of it, such as BoringSSL's own third_party/fiat.
    """
    if name == "rust_stdlib":
        return "build/rust/std"
    path = label[2:].split(":")[0].split("(")[0]
    starts = [match.start() for match in re.finditer(r"(?:^|/)third_party/", path)]
    candidates = []
    for start in reversed(starts):
        prefix = path[:start].strip("/")
        tail = re.match(r"/?third_party/(rust/\w+/\w+|[\w\-+]+)", path[start:])
        if tail:
            candidates.append("/".join(filter(None, [prefix, "third_party", tail.group(1)])))
    candidates.insert(1, "third_party/" + name)
    for candidate in candidates:
        if os.path.isfile(os.path.join(src, candidate, "README.chromium")):
            return candidate
    return candidates[-1]


def gn_deps(src, out_dir, target):
    """Returns every dependency label of target in out_dir, as gn desc lists it."""
    sys.path.insert(0, os.path.join(src, "tools_webrtc", "libs"))
    import generate_licenses  # pylint: disable=import-outside-toplevel

    described = json.loads(generate_licenses.LicenseBuilder._run_gn(out_dir, target))  # pylint: disable=protected-access
    labels = set()
    for description in described.values():
        labels.update(description.get("deps", []))
    return labels


def linked_libraries(src, labels):
    """Maps dependency labels to the library directories linked into the binary.

    Labels with a toolchain suffix are built for the host, such as nasm or
    protoc, and are not linked into the shipped binary.
    """
    directories = set()
    for label in labels:
        if "(" in label:
            continue
        name = library_name(label)
        if name and name not in NOT_SHIPPED:
            directories.add(library_dir(src, label, name))
    return directories


def license_choices(expression):
    choices = []
    for name in (part.strip() for part in expression.split(",")):
        if not name:
            continue
        if name in SPDX_IDS:
            choices.append({"license": {"id": name}})
        else:
            choices.append({"license": {"name": name}})
    return choices


def cpe23(prefix, version):
    """Turns a README.chromium CPEPrefix into a CPE 2.3 name with a version.

    Returns None when neither the prefix nor version gives one, since a CPE
    without a version matches every release of the product.
    """
    if prefix.startswith("cpe:2.3:"):
        parts = prefix.split(":")[2:]
    elif prefix.startswith("cpe:/"):
        parts = prefix[len("cpe:/"):].split(":")
    else:
        return None
    parts = [part if part else "*" for part in parts]
    parts += ["*"] * (11 - len(parts))
    if parts[3] in ("*", "-"):
        if not version:
            return None
        parts[3] = re.sub(r"([^\w.\-])", r"\\\1", version)
    return "cpe:2.3:" + ":".join(parts[:11])


def purl_version(value):
    return quote(value, safe=".-_~+")


GITHUB = re.compile(
    r"^https://(?:chromium\.googlesource\.com/external/)?github\.com/([\w.\-]+)/([\w.\-]+?)(?:\.git)?/?$"
)


def package_url(name, website, version, vcs, own_pin, upstream_revision, crate):
    """Builds a package URL: cargo for Rust crates, github, or generic with vcs_url.

    A github purl needs a commit of that repository: the DEPS pin when DEPS
    checks out a mirror of it, or the README.chromium Revision when the code
    is copied into another repository.
    """
    if crate and version:
        return f"pkg:cargo/{quote(name, safe='-_')}@{purl_version(version)}"
    github = None
    if own_pin and GITHUB.match(vcs[0]) and vcs[1]:
        github = (GITHUB.match(vcs[0]), vcs[1])
    elif not own_pin and GITHUB.match(website) and upstream_revision:
        github = (GITHUB.match(website), upstream_revision)
    if github:
        owner, repo = github[0].groups()
        return f"pkg:github/{owner.lower()}/{repo.lower()}@{purl_version(github[1])}"
    purl = f"pkg:generic/{quote(name, safe='-_.')}"
    if version:
        purl += "@" + purl_version(version)
    if vcs and vcs[1]:
        purl += "?vcs_url=" + quote(f"git+{vcs[0]}@{vcs[1]}", safe="")
    return purl


def meaningful(value):
    value = (value or "").strip()
    return "" if value.lower() in NO_VERSION else value


def rust_toolchain_version(src):
    """Returns the version and commit of Chromium's Rust toolchain.

    Its VERSION file starts with "rustc <version> <commit> (<revision> chromium)".
    """
    path = os.path.join(src, "third_party", "rust-toolchain", "VERSION")
    try:
        with open(path, encoding="utf-8") as version_file:
            match = re.match(r"rustc\s+(\S+)(?:\s+([0-9a-f]{7,40}))?", version_file.readline())
    except FileNotFoundError:
        return "", ""
    return (match.group(1), match.group(2) or "") if match else ("", "")


def property_list(values):
    return [{"name": PROPERTY_PREFIX + key, "value": value} for key, value in values if value]


def component(src, directory, deps, webrtc_commit):
    """Describes one library directory as a CycloneDX component."""
    if directory == "build/rust/std":
        version, commit = rust_toolchain_version(src)
        result = {
            "type": "library",
            "bom-ref": directory,
            "name": "rust-std",
            "description": "Rust standard library",
            "licenses": license_choices("Apache-2.0, MIT"),
            "purl": package_url("rust-std", "", version, None, False, "", False),
            "externalReferences": [{"type": "website", "url": "https://www.rust-lang.org/"}],
            "properties": property_list([
                ("source_path", "third_party/rust-toolchain"),
                ("upstream_revision", commit),
            ]),
        }
        if version:
            result["version"] = version
            result["cpe"] = cpe23("cpe:2.3:a:rust-lang:rust", version)
        return result

    readme = parse_readme(os.path.join(src, directory, "README.chromium")) or {}
    crate = directory.startswith("third_party/rust/")
    name = readme.get("Name") if crate and readme.get("Name") else os.path.basename(directory)

    checkout = "src/" + directory
    pins = sorted(
        (path for path in deps if path == checkout or path.startswith(checkout + "/")),
        key=len,
    )
    vcs = deps[pins[0]] if pins else None
    if vcs is None and not directory.startswith("third_party/"):
        vcs = (REPOSITORY + ".git", webrtc_commit)
    elif vcs is None and "src/third_party" in deps:
        vcs = deps["src/third_party"]

    readme_revision = meaningful(readme.get("Revision"))
    upstream_revision = readme_revision if COMMIT.match(readme_revision) else ""
    revision = vcs[1] if pins else upstream_revision
    readme_version = meaningful(readme.get("Version"))
    odd_version = ""
    if not re.fullmatch(r"[\w.\-+~]+", readme_version):
        odd_version, readme_version = readme_version, ""
    if COMMIT.match(readme_version) and revision.startswith(readme_version):
        readme_version = ""
    cpe = cpe23(readme.get("CPEPrefix", ""), readme_version)
    cpe_version = cpe.split(":")[5] if cpe else ""
    version = readme_version or cpe_version.replace("\\", "") or revision

    url = readme.get("URL", "")
    website = url if url.startswith(("http://", "https://")) else ""
    result = {"type": "library", "bom-ref": directory, "name": name}
    if version:
        result["version"] = version
    if readme.get("Name") and readme.get("Name") != name:
        result["description"] = readme["Name"]
    licenses = license_choices(readme.get("License", ""))
    if licenses:
        result["licenses"] = licenses
    if cpe:
        result["cpe"] = cpe
    result["purl"] = package_url(name, website, version, vcs, bool(pins), upstream_revision, crate)
    references = []
    if website:
        references.append({"type": "website", "url": website})
    if vcs:
        references.append({"type": "vcs", "url": vcs[0], "comment": f"Revision {vcs[1]}"})
    if references:
        result["externalReferences"] = references
    result["properties"] = property_list([
        ("source_path", directory),
        ("cpe_prefix", readme.get("CPEPrefix", "") if not cpe else ""),
        ("upstream_revision", readme_revision if readme_revision != revision else ""),
        ("readme_version", odd_version),
        ("readme", "" if readme else "missing"),
    ])
    return result


def git_commit(src):
    try:
        return subprocess.check_output(
            ["git", "-C", src, "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def new_bom(components, root, dependencies):
    return {
        "bomFormat": "CycloneDX",
        "specVersion": SPEC_VERSION,
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "lifecycles": [{"phase": "build"}],
            "tools": {"components": [{
                "type": "application",
                "name": "stream_build/scripts/sbom.py",
                "externalReferences": [{"type": "vcs", "url": REPOSITORY}],
            }]},
            "component": root,
            "supplier": SUPPLIER,
        },
        "components": components,
        "dependencies": dependencies,
    }


def root_component(version, commit):
    root = {
        "type": "library",
        "bom-ref": "webrtc",
        "supplier": SUPPLIER,
        "name": "webrtc",
        "description": "Stream's build of WebRTC",
        "licenses": license_choices("BSD-3-Clause"),
        "externalReferences": [{"type": "vcs", "url": REPOSITORY}],
        "properties": property_list([("commit", commit)]),
    }
    if version:
        root["version"] = version
        root["purl"] = f"pkg:github/getstream/webrtc@{purl_version(version)}"
    return root


def collect(args):
    deps = parse_deps(os.path.join(args.src, "DEPS"))
    commit = git_commit(args.src)
    directories = set()
    out_dirs = [path for path in args.out_dir if os.path.isdir(path)]
    for missing in sorted(set(args.out_dir) - set(out_dirs)):
        log(f"skipping {missing}, which does not exist")
    if not out_dirs:
        raise SystemExit("sbom: no build output directory to describe")
    for out_dir in out_dirs:
        for target in args.target:
            directories |= linked_libraries(args.src, gn_deps(args.src, out_dir, target))
    write_platform_bom(args.src, deps, commit, directories, args.platform, out_dirs, args.output)


def write_platform_bom(src, deps, commit, directories, platform, out_dirs, output):
    components = []
    for directory in sorted(directories):
        item = component(src, directory, deps, commit)
        item["properties"].append({"name": PROPERTY_PREFIX + "platforms", "value": platform})
        components.append(item)
    root = root_component("", commit)
    root["properties"] += property_list([
        ("platforms", platform),
        ("slices", " ".join(os.path.basename(path.rstrip("/")) for path in out_dirs)),
    ])
    bom = new_bom(components, root, [
        {"ref": "webrtc", "dependsOn": [item["bom-ref"] for item in components]},
    ] + [{"ref": item["bom-ref"]} for item in components])
    write_json(bom, output)
    log(f"wrote {output}: {len(components)} components for {platform}")


def merge_properties(target, source, key):
    name = PROPERTY_PREFIX + key
    values = []
    for item in (target, source):
        for prop in item.get("properties", []):
            if prop["name"] == name:
                values += prop["value"].split()
    merged = " ".join(sorted(set(values)))
    target["properties"] = [prop for prop in target.get("properties", []) if prop["name"] != name]
    if merged:
        target["properties"].append({"name": name, "value": merged})


def finalize(args):
    components = {}
    commits = set()
    root_properties = {}
    for part in args.part:
        with open(part, encoding="utf-8") as part_file:
            bom = json.load(part_file)
        root = bom["metadata"]["component"]
        for prop in root.get("properties", []):
            key = prop["name"][len(PROPERTY_PREFIX):]
            if key == "commit":
                commits.add(prop["value"])
            else:
                root_properties.setdefault(key, set()).update(prop["value"].split())
        for item in bom.get("components", []):
            existing = components.get(item["bom-ref"])
            if existing is None:
                components[item["bom-ref"]] = item
            else:
                merge_properties(existing, item, "platforms")
    if len(commits) > 1:
        raise SystemExit(f"sbom: the parts come from different commits: {sorted(commits)}")
    commit = next(iter(commits), "")

    digest = hashlib.sha256()
    with open(args.file, "rb") as binary:
        for chunk in iter(lambda: binary.read(1 << 20), b""):
            digest.update(chunk)

    root = root_component(args.version or commit, commit)
    root["hashes"] = [{"alg": "SHA-256", "content": digest.hexdigest()}]
    root["properties"] = property_list(
        [("commit", commit), ("file", os.path.basename(args.file))]
        + [(key, " ".join(sorted(values))) for key, values in sorted(root_properties.items())]
    )
    ordered = [components[key] for key in sorted(components)]
    bom = new_bom(ordered, root, [
        {"ref": "webrtc", "dependsOn": [item["bom-ref"] for item in ordered]},
    ] + [{"ref": item["bom-ref"]} for item in ordered])
    write_json(bom, args.output)
    log(f"wrote {args.output}: {len(ordered)} components for {os.path.basename(args.file)}")


def write_json(bom, output):
    directory = os.path.dirname(os.path.abspath(output))
    os.makedirs(directory, exist_ok=True)
    with open(output, "w", encoding="utf-8") as out:
        json.dump(bom, out, indent=2, ensure_ascii=False)
        out.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    collect_parser = commands.add_parser("collect", help="describe one platform's build")
    collect_parser.add_argument("--src", required=True, help="the webrtc/src checkout")
    collect_parser.add_argument("--platform", required=True)
    collect_parser.add_argument("--target", action="append", required=True, help="gn target that ships")
    collect_parser.add_argument("--out-dir", action="append", required=True, help="gn output directory of a slice")
    collect_parser.add_argument("--output", required=True)
    collect_parser.set_defaults(run=collect)

    finalize_parser = commands.add_parser("finalize", help="describe one release file")
    finalize_parser.add_argument("--part", action="append", required=True, help="a BOM written by collect")
    finalize_parser.add_argument("--file", required=True, help="the release file")
    finalize_parser.add_argument("--version", default="", help="the release tag")
    finalize_parser.add_argument("--output", required=True)
    finalize_parser.set_defaults(run=finalize)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
