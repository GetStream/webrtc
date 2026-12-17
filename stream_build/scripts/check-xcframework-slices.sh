#!/usr/bin/env bash
# Fail unless an xcframework has exactly the expected slices, and each slice's
# binary has the architectures its Info.plist lists.
# usage: check-xcframework-slices.sh <X.xcframework> <LibraryIdentifier>...
set -euo pipefail

[[ $# -ge 2 ]] || { echo "usage: check-xcframework-slices.sh <X.xcframework> <LibraryIdentifier>..." >&2; exit 2; }
xcf="$1"
shift
plist="$xcf/Info.plist"
[[ -f "$plist" ]] || { echo "check-xcframework-slices: no $plist" >&2; exit 1; }

# plist_get KEY: print the raw value of KEY in Info.plist.
plist_get() { plutil -extract "$1" raw -o - "$plist"; }

actual=()
problems=()
count="$(plist_get AvailableLibraries)"
for ((i = 0; i < count; i++)); do
  key="AvailableLibraries.$i"
  id="$(plist_get "$key.LibraryIdentifier")"
  actual+=("$id")
  listed=""
  n="$(plist_get "$key.SupportedArchitectures")"
  for ((j = 0; j < n; j++)); do
    listed+="$(plist_get "$key.SupportedArchitectures.$j")"$'\n'
  done
  listed="$(printf '%s' "$listed" | sort | paste -sd ' ' -)"
  lib="$(plist_get "$key.LibraryPath")"
  built="$(lipo -archs "$xcf/$id/$lib/${lib%.framework}" 2>/dev/null | tr ' ' '\n' | sort | paste -sd ' ' -)" || built=""
  if [[ "$listed" != "$built" ]]; then
    problems+=("$id: Info.plist lists [${listed}], the binary has [${built:-nothing}]")
  fi
done

for want in "$@"; do
  [[ " ${actual[*]-} " == *" $want "* ]] || problems+=("missing slice: $want")
done
for got in ${actual[@]+"${actual[@]}"}; do
  [[ " $* " == *" $got "* ]] || problems+=("unexpected slice: $got")
done

if [[ ${#problems[@]} -gt 0 ]]; then
  echo "check-xcframework-slices: $xcf is wrong (expected: $*; found: ${actual[*]-none})" >&2
  printf '  %s\n' "${problems[@]}" >&2
  exit 1
fi
echo "check-xcframework-slices: $xcf has ${actual[*]}"
