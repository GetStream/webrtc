#!/usr/bin/env bash
# On a CI machine, macOS can remount the iOS runtime about 30 seconds after a
# simulator command. The runtime looks available until then, and disappears
# during the remount. Tests that start in that window lose their simulator.
# Trigger the remount, then wait until the runtime stays available.
# ponytail: fixed polling for a CI image problem. Remove this once the image
# no longer remounts the runtime during a job.
set -euo pipefail

VERSION=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --version) VERSION="$2"; shift 2 ;;
    *) echo "wait-ios-runtime.sh: unknown flag $1" >&2; exit 1 ;;
  esac
done
[[ -n "$VERSION" ]] || { echo "wait-ios-runtime.sh requires --version" >&2; exit 1; }

# The SDK can report 26.5 while its runtime reports 26.5.1.
runtime_available() {
  { xcrun simctl list runtimes --json 2>/dev/null || true; } | python3 -c '
import json, sys

want = sys.argv[1]
try:
    runtimes = json.load(sys.stdin).get("runtimes") or []
except ValueError:
    sys.exit(1)
for runtime in runtimes:
    have = runtime.get("version") or ""
    if (
        ".iOS-" in (runtime.get("identifier") or "")
        and runtime.get("isAvailable")
        and (have + ".").startswith(want + ".")
    ):
        sys.exit(0)
sys.exit(1)
' "$VERSION"
}

echo "waiting for the iOS ${VERSION} simulator runtime to stay available"
xcrun simctl runtime list || true
xcrun simctl list devices >/dev/null || true
# 45 polls in a row are at least 90 seconds, well past the start of a remount.
stable=0
for ((poll = 1; poll <= 150; poll++)); do
  if runtime_available; then
    stable=$((stable + 1))
  else
    ((stable == 0)) || echo "runtime became unavailable at poll ${poll}"
    stable=0
  fi
  if ((stable == 45)); then
    echo "iOS ${VERSION} simulator runtime is available after ${poll} polls"
    xcrun simctl runtime list || true
    exit 0
  fi
  sleep 2
done

echo "error: the iOS ${VERSION} simulator runtime did not stay available" >&2
xcrun simctl runtime list >&2 || true
exit 1
