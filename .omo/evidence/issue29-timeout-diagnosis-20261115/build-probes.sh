#!/bin/sh
set -eu
root=$(pwd)
case "$root" in */issue29-full-format/project) ;; *) exit 2;; esac
out="$root/build-format-macos/issue29-diagnostic"
src="$root/.omo/evidence/issue29-timeout-diagnosis-20261115/prefix.cpp"
set -x
/usr/bin/clang++ -O3 -DNDEBUG -std=c++20 -isysroot /Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk -Iinclude -DPROTOTYPE_PROBE "-DPROBE_SOURCE=\"$root/tests/prototype_drive_tests.cpp\"" '-DTASK13_EVIDENCE_DIR="/private/tmp/unused-issue29-prefix"' "$src" build-format-macos/libvehicle_core.a build-format-macos/libvehicle_common.a -o "$out/prototype-prefix"
/usr/bin/clang++ -O3 -DNDEBUG -std=c++20 -isysroot /Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk -Iinclude "-DPROBE_SOURCE=\"$root/tests/component_suspension_tests.cpp\"" "$src" build-format-macos/libvehicle_core.a build-format-macos/libvehicle_common.a -o "$out/suspension-prefix"
