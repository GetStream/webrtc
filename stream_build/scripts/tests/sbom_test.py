#!/usr/bin/env python3
"""Fixture test for sbom.py. Builds a tiny WebRTC-shaped tree with DEPS and
README.chromium files, feeds it gn labels, and checks the SBOM it writes.

Run: python3 stream_build/scripts/tests/sbom_test.py
"""

import argparse
import hashlib
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
import sbom  # pylint: disable=wrong-import-position

DEPS = """
vars = {
  'chromium_git': 'https://chromium.googlesource.com',
}
deps = {
  'src/third_party':
    'https://chromium.googlesource.com/chromium/src/third_party@1111111111111111111111111111111111111111',
  'src/third_party/boringssl/src':
    'https://boringssl.googlesource.com/boringssl.git@2222222222222222222222222222222222222222',
  'src/third_party/dav1d/libdav1d':
    Var('chromium_git') + '/external/github.com/videolan/dav1d.git' + '@' + '3333333333333333333333333333333333333333',
  'src/third_party/libsrtp':
    'https://chromium.googlesource.com/chromium/deps/libsrtp.git@4444444444444444444444444444444444444444',
  'src/third_party/libc++/src':
    'https://chromium.googlesource.com/external/github.com/llvm/llvm-project/libcxx.git@5555555555555555555555555555555555555555',
  'src/third_party/rust-toolchain': {
    'dep_type': 'gcs',
    'objects': [],
  },
}
"""

READMES = {
    "third_party/boringssl": "Name: BoringSSL\nURL: https://boringssl.googlesource.com/boringssl\n"
                             "Version: N/A\nRevision: 2222222222222222222222222222222222222222\n"
                             "License: Apache-2.0, BSD-3-Clause\nCPEPrefix: cpe:/a:google:boringssl:0.20260413.0\n",
    "third_party/dav1d": "Name: dav1d is an AV1 decoder :)\nShort Name: dav1d\n"
                         "URL: https://code.videolan.org/videolan/dav1d\nVersion: master\n"
                         "License: BSD-2-Clause\nCPEPrefix: cpe:/a:videolan:dav1d\n",
    "third_party/libsrtp": "Name: libsrtp\nURL: https://github.com/cisco/libsrtp\n"
                           "Version: 24b3bf8 (v2.8.0)\nLicense: BSD-3-Clause\n",
    "third_party/libc++": "Name: libcxx\nShort Name: libc++\nVersion: N/A\n"
                          "Revision: 5555555555555555555555555555555555555555\n"
                          "License: NCSA, Apache-with-LLVM-Exception, MIT\n",
    "third_party/opus": "Name: opus\nURL: https://github.com/xiph/opus\nVersion: 1.5.2\n"
                        "Revision: 6666666666666666666666666666666666666666\nLicense: Opus-Patent-BSD-3-Clause\n"
                        "CPEPrefix: cpe:/a:opus-codec:opus\n\nDescription:\nName: not a field\n",
    "third_party/rust/cxx/v1": "Name: cxx\nURL: https://crates.io/crates/cxx\nVersion: 1.0.202\nLicense: Apache-2.0\n",
    "modules/third_party/g711": "Name: In line A-law and u-law conversion routines\nShort Name: g711\n"
                                "Version: N/A\nLicense: LicenseRef-Public-Domain-SpanDSP\n",
}

LABELS = [
    "//third_party/boringssl:boringssl",
    "//third_party/boringssl/src/third_party/fiat:fiat_license",
    "//third_party/dav1d:dav1d",
    "//third_party/libsrtp:libsrtp",
    "//buildtools/third_party/libc++:libc++",
    "//third_party/opus:opus",
    "//third_party/rust/cxx/v1:lib",
    "//third_party/rust/cxxbridge_macro/v1:lib",
    "//build/rust/std:std",
    "//modules/third_party/g711:g711_3p",
    "//third_party/nasm:nasm(//build/toolchain/mac:clang_arm64)",
    "//third_party/android_sdk:android_sdk_java",
    "//api:libjingle_peerconnection_api",
]


class SbomTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.src = os.path.join(self.tmp.name, "src")
        os.makedirs(self.src)
        with open(os.path.join(self.src, "DEPS"), "w", encoding="utf-8") as deps:
            deps.write(DEPS)
        for directory, text in READMES.items():
            os.makedirs(os.path.join(self.src, directory))
            with open(os.path.join(self.src, directory, "README.chromium"), "w", encoding="utf-8") as readme:
                readme.write(text)
        os.makedirs(os.path.join(self.src, "third_party", "rust-toolchain"))
        with open(os.path.join(self.src, "third_party", "rust-toolchain", "VERSION"), "w", encoding="utf-8") as version:
            version.write("rustc 1.91.0 1edd55dcf (1edd55dcf-2-llvmorg chromium)\n")

    def tearDown(self):
        self.tmp.cleanup()

    def platform_bom(self, platform, labels):
        output = os.path.join(self.tmp.name, f"{platform}.cdx.json")
        sbom.write_platform_bom(
            self.src, sbom.parse_deps(os.path.join(self.src, "DEPS")), "f" * 40,
            sbom.linked_libraries(self.src, labels), platform, [f"/out/{platform}-arm64"], output)
        return output

    def test_linked_libraries(self):
        self.assertEqual(sorted(sbom.linked_libraries(self.src, LABELS)), [
            "build/rust/std",
            "modules/third_party/g711",
            "third_party/boringssl",
            "third_party/dav1d",
            "third_party/libc++",
            "third_party/libsrtp",
            "third_party/opus",
            "third_party/rust/cxx/v1",
        ])

    def test_components(self):
        with open(self.platform_bom("ios", LABELS), encoding="utf-8") as bom_file:
            components = {item["bom-ref"]: item for item in json.load(bom_file)["components"]}

        boringssl = components["third_party/boringssl"]
        self.assertEqual(boringssl["version"], "0.20260413.0")
        self.assertEqual(boringssl["cpe"], "cpe:2.3:a:google:boringssl:0.20260413.0:*:*:*:*:*:*:*")
        self.assertIn("vcs_url=git%2Bhttps%3A%2F%2Fboringssl.googlesource.com%2Fboringssl.git%40222", boringssl["purl"])
        self.assertEqual(boringssl["licenses"], [{"license": {"id": "Apache-2.0"}}, {"license": {"id": "BSD-3-Clause"}}])

        dav1d = components["third_party/dav1d"]
        self.assertEqual(dav1d["purl"], "pkg:github/videolan/dav1d@" + "3" * 40)
        self.assertNotIn("cpe", dav1d)

        srtp = components["third_party/libsrtp"]
        self.assertEqual(srtp["version"], "4" * 40)
        self.assertTrue(srtp["purl"].startswith("pkg:generic/libsrtp@"), srtp["purl"])

        opus = components["third_party/opus"]
        self.assertEqual(opus["version"], "1.5.2")
        self.assertEqual(opus["cpe"], "cpe:2.3:a:opus-codec:opus:1.5.2:*:*:*:*:*:*:*")
        self.assertEqual(opus["purl"], "pkg:github/xiph/opus@" + "6" * 40)

        self.assertEqual(components["third_party/rust/cxx/v1"]["purl"], "pkg:cargo/cxx@1.0.202")
        self.assertEqual(components["build/rust/std"]["version"], "1.91.0")
        self.assertEqual(components["third_party/libc++"]["licenses"][1], {"license": {"name": "Apache-with-LLVM-Exception"}})
        self.assertIn("github.com%2FGetStream%2Fwebrtc.git%40fff", components["modules/third_party/g711"]["purl"])

    def test_finalize(self):
        ios = self.platform_bom("ios", LABELS)
        macos = self.platform_bom("macos", [label for label in LABELS if "dav1d" not in label])
        binary = os.path.join(self.tmp.name, "WebRTC.xcframework.zip")
        with open(binary, "wb") as out:
            out.write(b"binary")
        output = os.path.join(self.tmp.name, "webrtc-apple.cdx.json")
        sbom.finalize(argparse.Namespace(part=[ios, macos], file=binary, version="156.0.7", output=output))
        with open(output, encoding="utf-8") as bom_file:
            bom = json.load(bom_file)

        root = bom["metadata"]["component"]
        self.assertEqual(root["version"], "156.0.7")
        self.assertEqual(root["purl"], "pkg:github/getstream/webrtc@156.0.7")
        self.assertEqual(root["hashes"], [{"alg": "SHA-256", "content": hashlib.sha256(b"binary").hexdigest()}])
        properties = {prop["name"]: prop["value"] for prop in root["properties"]}
        self.assertEqual(properties["io.getstream.webrtc:platforms"], "ios macos")
        self.assertEqual(properties["io.getstream.webrtc:commit"], "f" * 40)

        platforms = {
            item["name"]: [prop["value"] for prop in item["properties"] if prop["name"].endswith(":platforms")]
            for item in bom["components"]
        }
        self.assertEqual(platforms["dav1d"], ["ios"])
        self.assertEqual(platforms["boringssl"], ["ios macos"])
        self.assertEqual(len(bom["dependencies"][0]["dependsOn"]), len(bom["components"]))


if __name__ == "__main__":
    unittest.main()
