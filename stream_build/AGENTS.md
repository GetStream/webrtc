# WebRTC Makefile wrapper

Public API:

```
cd stream_build
make bootstrap            # once; CONFIRM=1 in CI
make build|test|package ios|android|macos|windows [VAR=value ...]
make combine
make rename apple|android
make sbom ios|macos|android  # after build
make migrate plan|prepare|open
make docker-cleanup
```

`make migrate plan` prints whether Chromium extended stable is ahead of the fork.
`prepare` fetches that milestone. `open` checks the merge and opens the pull
request. These do not require `make bootstrap`. `FORCE=1` on `make migrate plan`
ignores an existing pull request for the same milestone.

`build` is gn+ninja. `package` only copies/lipo/zips artifacts already in `OUT`, then writes `LICENSE.md` unless `SKIP_LICENSES=1`.
Do not reintroduce Fastlane or wrap `tools_webrtc/ios/build_ios_libs.py`.

Apple package writes per-platform trees so they do not overwrite:

```
$(PRODUCTS)/ios/WebRTC.xcframework
$(PRODUCTS)/ios/WebRTC.xcframework.zip
$(PRODUCTS)/macos/WebRTC.xcframework
$(PRODUCTS)/macos/WebRTC.xcframework.zip
$(PRODUCTS)/WebRTC.xcframework              # make combine
```

`make combine` globs `$(PRODUCTS)/*/WebRTC.xcframework` (ios, macos, and any
future sibling such as visionos/tvos). One match is copied to the stable
output path; two or more are merged with `xcodebuild -create-xcframework`.
Apple package commands create XCFramework ZIPs by default. CI transfers
these ZIPs and extracts them before combining, preserving the internal
symlinks in versioned macOS and Catalyst frameworks.

Apple packaging also requires the generated dSYMs and writes
`WebRTC.dSYMs.zip` separately for every configuration, grouped by platform.
`CONFIG=debug` also embeds dSYMs in the XCFramework. `CONFIG=release` keeps
them only in the separate symbol archive, outside the XCFramework.
For `CONFIG=release`, Build uploads per-slice symbols as `build-ios-dsyms`
and `build-macos-dsyms`, without running packaging. Package and Release upload
the per-platform ZIPs as `products-ios-dsyms` and `products-macos-dsyms`, then
combine them into `final-apple-dsyms`. Release attaches `WebRTC.dSYMs.zip`
to both stable releases and prereleases. These separate CI artifacts depend
on the build configuration, not prerelease status; debug symbols stay embedded.

Package and Release produce upstream artifacts: `WebRTC.xcframework`,
`libwebrtc.aar`, and the applicable symbols and Windows products.
Every Android build runs two jobs. One packages `libwebrtc.aar`. The other
sets `ANDROID_NAMESPACE=io.getstream.webrtc`, which rewrites the Java package,
JNI symbols, and `libjingle_peerconnection_so` before `make build android`,
then packages `libwebrtc-repackaged.aar`. The WebRTC GitHub release holds
both. stream-video-android-webrtc publishes them from there, in one
`variant=all` run. `make rename` remains an optional local command;
the workflows do not call it.

## Audio-only Apple build

`make build|package <platform> AUDIO_ONLY=1` (`ios`, `macos`) builds the audio-only framework
(`stream_audio_only`; GN overlay `gn/audio-only.args`) with the regular slices:
device, simulator and Catalyst for `ios` (`SKIP_MACCATALYST=1` drops Catalyst),
arm64 and x64 for `macos`. It builds in `$(OUT)/audio-only` and has no tests.
It fails early when `$(WEBRTC_SRC)/webrtc.gni` has no `stream_audio_only` (a
webrtc_ref from before PR #159). The overlay turns on ThinLTO, which needs lld.
The Catalyst slices link with ld64 (`use_lld=false` in `gn/slices.tsv`), so the
Makefile (`audio_catalyst_args`) adds `use_thin_lto=false` for them, for
`AUDIO_ONLY=1` only. The regular `args.gn` is unchanged. The macOS framework
(`mac_framework_objc`) honors `stream_audio_only` like the iOS one; the Makefile
fails early when `$(WEBRTC_SRC)/sdk/BUILD.gn` has no
`stream_audio_only_objc_headers` (a webrtc_ref without the macOS audio-only
build).

GN fixes the framework name to `WebRTC`, so `package` leaves the products under
their regular names in `$(OUT)/audio-only/_package/<platform>` (never under
`$(PRODUCTS)`, so a plain `make combine` cannot see them). The `package` CI job
combines the platforms with `make combine`, then renames the result with
`rename-apple.sh --new WebRTCAudioOnly` (the xcframework and the dSYMs) and zips
`WebRTCAudioOnly.xcframework.zip` and `WebRTCAudioOnly.dSYMs.zip`. The CI jobs
`build_ios_audio_only` and `build_macos_audio_only` follow the `config` input
like the video and audio jobs. They pull the build cache
`webrtc-build-cache-<configuration>-<platform>-audio-only` (members
`out/audio-only/<slice>`), which only Update WebRTC Build Cache pushes, so a
release never waits on an upload. The dSYMs ship for `release` only, as for the
video and audio build (`audio-only-products-<platform>-dsyms`,
`WebRTCAudioOnly.dSYMs.zip`). Release attaches both ZIPs and
`webrtc-apple-audio-only.cdx.json`.

## Audio-only Android build

`make build|package android AUDIO_ONLY=1` applies the same overlay to the
Android slices in `$(OUT)/audio-only` and packages `libwebrtc-audio-only.aar`
(`libwebrtc-repackaged-audio-only.aar` with `io.getstream.webrtc`) under
`$(PRODUCTS)`, next to the regular AAR. `sdk/android` swaps the software video
codec JNI targets for stubs under `stream_audio_only`, so the Java API and
`verify-android-natives.sh` stay unchanged. No tests and no SBOM. In CI the job
`build_android_audio_only` (both namespaces, artifacts `audio-only-products-android`
and `audio-only-products-android-repackaged`) pulls the build cache for its
namespace (see below), and Release attaches `libwebrtc-audio-only.aar` and
`libwebrtc-repackaged-audio-only.aar`.

### Android build caches

Each namespace has its own caches, because the rewrite to `io.getstream.webrtc`
changes the JNI names and ninja would rebuild everything that depends on them.
Members are `out/android-*` (production) and `out/audio-only/android-*`
(audio-only) for both. `webrtc-cache.sh build-image-for` takes the namespace as
an optional fourth argument; the pull and push actions take a `namespace` input
(empty is `org.webrtc`). Update WebRTC Build Cache builds and pushes every row
below, with `ANDROID_NAMESPACE` set to the row's namespace.

| Job | Namespace | Config | Image (`ghcr.io/getstream/`) |
|---|---|---|---|
| `build_android` | `org.webrtc` | release / debug | `webrtc-build-cache-<config>-android` |
| `build_android` | `io.getstream.webrtc` | release / debug | `webrtc-build-cache-<config>-android-repackaged` |
| `build_android_audio_only` | `org.webrtc` | release / debug | `webrtc-build-cache-<config>-android-audio-only` |
| `build_android_audio_only` | `io.getstream.webrtc` | release / debug | `webrtc-build-cache-<config>-android-repackaged-audio-only` |
| `test_android` | `org.webrtc` | debug | `webrtc-test-cache-android` |

The rewrite runs in `make build android` (the `rewrite-android-namespace`
prerequisite), after `pull-build-cache` has restored `out/` and aged the
sources to the year 2000. The sources are a fresh checkout, not a cached tree.
By default the rewrite gives each file it changes a new modification time. That
is wanted locally: after a `make build android` with org.webrtc, a build with
`ANDROID_NAMESPACE=io.getstream.webrtc` in the same tree must rebuild the JNI
headers and re-run GN for the renamed library. In CI that rebuilds the whole
Java and JNI side, because every rewritten file looks newer than the restored
cache. So `pull-build-cache` exports `STREAM_REWRITE_KEEP_MTIMES=1` through
`GITHUB_ENV` when, and only when, the `namespace` input is `io.getstream.webrtc`
and it restored that namespace's image and aged the sources (not on a cache
miss, a failed fetch of the cached revision or a DEPS change; a build cache
never falls back to another image). The Makefile then passes `--keep-mtimes` to
`rewrite-android-namespace.sh`, which keeps each rewritten file's mtime
(`touch -r` the backup), so ninja rebuilds only what changed since the cached
revision. Local builds do not set the variable.
`scripts/tests/rewrite-android-namespace-test.sh` asserts both modes.

## CI inputs

The CI inputs are a cross product. The platforms `ios` (with Catalyst), `macos`,
`android` and `windows` combine with the `variant` choice: `video and audio`
(`WebRTC.xcframework`, AAR, Windows libs), `audio only` (the audio-only products
of the platforms that have them) or `all` (both, the default). The plan job
turns the variant into the outputs `build_video_and_audio` and
`build_audio_only`, which every job reads. Every selected platform gets a job
for every product the variant selects, and Windows, the only platform without an
audio-only build, still gets its `build_windows_audio_only` job, which runs
`make build windows AUDIO_ONLY=1` and fails at the Makefile guard
(`AUDIO_ONLY_PLATFORMS`, the only check). That job is in the `package` job's
`needs`, so a failure blocks packaging, the release and the downstream triggers.
`validate_inputs` only checks the variant, that a platform is selected, and that
tests have a video build. Tests need `video and audio` or `all`. A release
copies a product group the variant did not select from an earlier release (the
`fill` step), never one that a selected pair failed to build. The jobs are
`build_<platform>` and `test_<platform>` for `build_video_and_audio`, and
`build_<platform>_audio_only` for `build_audio_only`. Update WebRTC Build Cache
builds the audio-only variant for every platform it covers (ios, macos,
android); a ref without the audio-only build fails at the Makefile.

### Adding audio-only for Windows

Windows is the only platform without an audio-only build. Adding it touches:

1. The Makefile guard: add `windows` to `AUDIO_ONLY_PLATFORMS`, after the GN
   work (`stream_audio_only` for the Windows target).
2. The `build_windows_audio_only` job in `_make.yml`: package and upload
   `audio-only-products-windows` (model it on `build_android_audio_only`) and
   pull the audio-only build cache.
3. Packaging in the `package` job and the release asset that carries the Windows
   libs.
4. The release group in the `fill` step's `groups`, and a `trigger_*` output of
   `fill` if another repository should release the new file.
5. `webrtc-cache.sh`: a `windows` case under `audio-only)` in
   `build-members-for` (the image
   `webrtc-build-cache-release-windows-audio-only` follows from it).
6. The cache producer: a Windows entry in `platforms` in
   `update-webrtc-build-cache.yml`.
7. The `variant` descriptions in `build.yml`, `package.yml` and `release.yml`.
8. The assertions in `check.sh` (the Windows guard and job checks).

A release that builds only some products copies the others from the latest
non-draft, non-pre-release release of the same major.minor (the `github_release`
job, `fill` step; it warns and publishes partially when there is none). The
copies are not attested again. The downstream triggers follow the files this
run adds, built or copied, not ones an earlier run attached:
`WebRTC.xcframework.zip` triggers Swift, any Android AAR Android.

`make sbom` writes a CycloneDX 1.6 SBOM of the third-party code a build links
(`SBOM=path`, default `$(PRODUCTS)/sbom-<platform>.cdx.json`). It asks
`gn desc` for the deps of the targets `generate_licenses.py` uses, drops
host-toolchain deps, and reads each library's `README.chromium` and its pin in
`DEPS`. Package and Release build jobs upload these as `sbom-part-*`; the
Package job merges them per release file with `sbom.py finalize`, which adds the
file's SHA-256, and uploads `final-sbom`. Release attaches
`webrtc-apple.cdx.json`, `webrtc-android.cdx.json` and
`webrtc-android-repackaged.cdx.json` and attests each as the SBOM of its
binary. Every SBOM step
has `continue-on-error`, so it never blocks a release. The names carry no
version, so they survive promote-release.

## Layout

- `Makefile` — verb + platform dispatch
- `gn/common.args` — Stream policy GN args
- `gn/audio-only.args` — overlay for `AUDIO_ONLY=1` (iOS, macOS and Android)
- `gn/slices.tsv` — slice → ninja target + GN overlay
- `scripts/bootstrap.sh` — wrap this checkout as Chromium `webrtc/src`
- `webrtc.mk` — catch-all parent `webrtc/Makefile` template (copied if missing)
- `scripts/deps.sh` — `gclient sync` at `DEPS_ROOT`; uses this `src` (no second clone)
- `scripts/gn-gen.sh` — args.gn + gn gen
- `scripts/package-apple.sh` — lipo + create-xcframework + separate dSYM archive
- `scripts/combine-apple.sh` — discover platform xcframeworks and merge
- `scripts/rename-apple.sh` — copy WebRTC.xcframework (or WebRTC.dSYMs) → StreamWebRTC (`--new NAME` picks another)
- `scripts/rename-android.sh` — copy libwebrtc.aar into PRODUCTS/renamed/
- `scripts/rewrite-android-namespace.sh` — rewrite org.webrtc to io.getstream.webrtc before the Android build
- `scripts/package-android.sh` — zip libwebrtc.aar or libwebrtc-repackaged.aar
- `scripts/package-windows.sh` — copy Windows libs
- `scripts/sbom.py` — `collect` a platform SBOM after build, `finalize` one per release file
- `scripts/run-ios-tests.sh`
- `scripts/wait-ios-runtime.sh` — on CI, wait until the iOS simulator runtime stays available
- `scripts/check.sh`

Required tree (gclient parent **must** be named `webrtc`, checkout **must**
be named `src`):

```
.gclient-git-cache/          # GIT_CACHE_PATH (outside the gclient root)
webrtc/                      # DEPS_ROOT / gclient root
  Makefile                   # bootstrap copies webrtc.mk if missing
  .gclient
  src/                       # this git checkout (WEBRTC_SRC)
    DEPS
    stream_build/
    third_party/             # gclient writes here
  out/                       # ninja (sibling of src)
```

The git cache must not be the gclient root, be inside it, or contain it.
gclient rejects such a cache since depot_tools 9be95df5, and CI always
clones depot_tools at HEAD. `default_git_cache_path` in
`scripts/common.sh` (and the Makefile default) puts it next to `webrtc/`.
`make bootstrap` and `make deps` move an older `webrtc/.gclient-git-cache`
there when the new one is missing or empty.

`solutions.name = src`, `managed: False`. `src` is this worktree, not a
symlink and not a second clone. Official DEPS stays (`src/build`,
`src/third_party`, `gclient_gn_args_file = src/build/config/gclient_args.gni`).

`make bootstrap` (interactive; `CONFIRM=1` in CI) renames/wraps into that
layout. Other verbs
(except `help` / `check` / `bootstrap`) go through
`scripts/bootstrap.sh --check` and fail with `run: make bootstrap` unless
the tree is `webrtc/src` (real directory, not a symlink). `deps` /
`build` / `test` / `package` / `runhooks` also require parent `.gclient`
(`--check --gclient`). `make bootstrap` copies `webrtc.mk` to
`$(DEPS_ROOT)/Makefile` if that file is missing (parent is outside git).

CI checks out with `path: src` so `GITHUB_WORKSPACE` is the webrtc-named
folder. `DEPS_ROOT=$GITHUB_WORKSPACE`. `OUT` is `$DEPS_ROOT/out`
(sibling of `src`). There is no shared Linux Deps job. iOS, macOS,
and Android jobs run in parallel after Plan:

1. `actions/checkout` `src` at `webrtc_ref`
2. HIT Hetzner `build-ios` / `build-macos` / `build-android` (`if_missing:
   skip`; Build dispatch `skip_deps_cache` skips the download)
3. `make deps` (`RUN_HOOKS=1`, host GCS rust-toolchain on Apple)
4. `make build` / `make test` (`SKIP_DEPS=1`)
5. Build jobs `artifact-put` `.gclient-git-cache` plus reusable
   `src/resources` and `.cipd` if non-empty (always after miss /
   `skip_deps_cache`; skip PUT when HIT size delta is < 1GiB).
   Test jobs HIT only and do not put.

Keys: `artifacts/<github.repository>/build-{ios,macos,android}.tar`.
Same-OS only (Linux tree on Mac is forbidden). Members: required
`.gclient-git-cache`; `src/resources` and `.cipd` if non-empty.
Not packed: working trees (`src/third_party`, `src/build`,
`src/buildtools`, `src/testing`, `src/tools`, `src/ios`), `out/`,
`.gclient` / `.gclient_entries` (setup-webrtc writes `.gclient` every
job), `src/.git`, Stream-tracked `src` files, `products/`. On the runner
the cache lives at `GIT_CACHE_PATH`
(`$(dirname $GITHUB_WORKSPACE)/.gclient-git-cache`, outside the gclient
root). setup-webrtc and restore-git-cache export that path; do not
override it in workflow or step env. `restore-tools` then runs
`git checkout -- resources`, because that package is published from
another branch and would replace this checkout's `BUILD.gn`. Untracked
downloaded media stays. Do not strip git alternates; `make deps` runs
`rewrite_git_cache_alternates` so Linux-packed cache paths retarget
to this runner. Always `make deps` after HIT (cheap from cache).
Build `CONFIG` is dispatch (default release); `make test` always uses debug
in `out/ios_tests` / `out/webrtc_tests` / `src/out/android_tests`, so those
subdirs do not mix with slice dirs. Android tests stay inside `src/` because
Chromium maps data dependencies by stripping `..` from the output directory,
and that only reaches `resources/` from an out dir under `src`. test.yml HITs the same
`build-ios` / `build-macos` / `build-android` keys. Pull requests run
Test for iOS, macOS, and Android (`rtc_unittests` on an x64 emulator).
Manual Test still picks platforms; Android defaults off there.
Windows jobs use the same GHCR git cache. There is no `deps-windows` artifact.
Package/Release Build jobs also `make package` and upload `products-*`
(GitHub). Package combine consumes `products-*` (no third ninja) and
uploads `final-*`. Release attaches `final-*`. `TARGET_OS` is the
platform of that job (`ios`, `mac`, `android,unix`).

Hetzner: `artifact-download` Range-GETs with
`s3api get-object --range bytes=${have}-` into a partial file and
resumes from bytes already on disk (not `s3 cp` from 0).
While GET runs, logs `have / ContentLength (%)` every ~15s.
`artifact-put` tars to a file then multipart `aws s3 cp` to
`<bucket>/artifacts/<github.repository>/<stem>.tar` with
`--endpoint-url https://hel1.your-objectstorage.com` and region
`hel1`. A pipe GET/PUT is one HTTP body; a drop is IncompleteRead
of the whole object. Peak disk is tar + tree (~2x); delete the tar
after extract/upload. `aws s3 cp` / `s3api` talk to Hetzner's
S3-compatible API, not AWS.
No workflow calls these actions, and `restore-tree` does not take
Hetzner inputs. Composite actions must not use `${{ secrets.* }}`.
`products-*` / `final-*` stay on `actions/upload-artifact`.

## Host gates

- bootstrap: any host (writes layout + `.gclient`; no depot_tools)
- ios / macos / combine / rename apple: Darwin
- android / rename android: Linux runs build/package/test directly. macOS and Windows re-exec the same `make` inside a local `linux/amd64` container (`stream_build/scripts/android-docker.sh`). The checkout is mounted at `/webrtc/src` in the container, so a git worktree does not have to be renamed. `out/` and `products/` stay in the checkout. The Debian sysroot is extracted into the checkout with the rest of `src/build`. Nothing is mounted inside that directory, because gclient has to be able to replace it. rename android is a file copy on any host. `make test android ARCH=x64|arm64`. `ADB_SERVER=host:port` uses the first emulator on that server whose ABI matches `ARCH`. Omit `ADB_SERVER` to boot an API 34 emulator in the Linux environment (`-accel off` when `/dev/kvm` is missing).
- windows: Windows
- deps / runhooks: any host with depot_tools

## Overrides

| Name | Role |
|------|------|
| `CONFIG` | `release` (default, `is_debug=false`) or `debug`. `make test` always uses debug. |
| `GN_ARGS` | extra `key=value` tokens, applied last |
| `DEPS_ROOT` | gclient parent (`webrtc/`; `.gclient` + `src/` + `out/`) |
| `WEBRTC_SRC` | this git checkout (`webrtc/src`; default: parent of `stream_build/`) |
| `OUT` / `PRODUCTS` | ninja dirs / packaged output (default under `DEPS_ROOT`, sibling of `src`) |
| `GIT_CACHE_PATH` | gclient object cache (default `DEPS_ROOT/../.gclient-git-cache`; must be outside the gclient root) |
| `ARCHS` | android ABI or windows cpu (`arm64-v8a`, `x64`, …) |
| `ARCH` | Android test CPU: `x64` (default, CI emulator) or `arm64`. Output is `src/out/android_tests` or `src/out/android_tests_arm64`. |
| `ADB_SERVER` | `host:port` of an adb server. Before the test compile, the first emulator whose ABI matches `ARCH` is selected; a non-emulator device is used only when no emulator matches. Loopback is rewritten to `host.docker.internal` inside the container. Omit it to boot an emulator in the Linux environment. |
| `JOBS` | ninja/gclient parallelism |
| `SHALLOW` | `1` (default) `gclient sync --no-history --shallow`. `0` = full history. |
| `ZIP` | Defaults to `1` for Apple package commands (`0` opts out); `0` for combine/Windows (`1` opts in). |
| `XCFRAMEWORK` | input for `make rename apple` (default `$(PRODUCTS)/WebRTC.xcframework`) |
| `ANDROID_NAMESPACE` | `org.webrtc` (default) or `io.getstream.webrtc`. The latter rewrites sources before `make build android` and packages `libwebrtc-repackaged.aar`. |
| `AAR` | input for `make rename android` (default `$(PRODUCTS)/libwebrtc.aar`) |
| `RENAMED` | output dir for `make rename` (default `$(PRODUCTS)/renamed`) |
| `SKIP_DEPS` | `1` skips gclient sync only; build still runs. Default `0`. |
| `SKIP_LICENSES` | `1` skips `LICENSE.md` generation only; lipo/zip still run. Default `0`. |
| `SKIP_MACCATALYST` | `1` drops `catalyst-arm64` and `catalyst-x64` from ios build+package only. Default `0`. |

```bash
make bootstrap CONFIRM=1
make build ios
make build ios SKIP_DEPS=1
make build ios SKIP_MACCATALYST=1
make build android ARCHS=arm64-v8a SKIP_DEPS=1
make build android ANDROID_NAMESPACE=io.getstream.webrtc
make package ios SKIP_DEPS=1 SKIP_LICENSES=1
make package macos SKIP_DEPS=1 SKIP_LICENSES=1
make combine SKIP_LICENSES=1
make rename apple
make rename android
```

## GitHub Actions

Dispatch workflows. Each can `workflow_dispatch` on its own. Test also
runs on pull requests.

| UI name | File |
|---|---|
| Build | `.github/workflows/build.yml` |
| Test | `.github/workflows/test.yml` |
| Package | `.github/workflows/package.yml` |
| Release | `.github/workflows/release.yml` |
| Promote Release | `.github/workflows/promote-release.yml` |

Reusable: `.github/workflows/_make.yml` (`name: WebRTC make`).
Actions: `restore-tree`, `artifact-put`, `artifact-download`,
`setup-webrtc`, `prepare-common`.
