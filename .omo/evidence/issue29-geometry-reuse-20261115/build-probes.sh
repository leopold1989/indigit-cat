#!/bin/sh
set -eu
root=$(pwd)
evidence="$root/.omo/evidence/issue29-geometry-reuse-20261115"
build=$1
case "$build" in build-reuse-baseline|build-reuse-candidate) ;; *) exit 2;; esac
mkdir -p "$build/probes"
set -x
for family in prototype suspension; do
    extra=
    source=component_suspension_tests.cpp
    if [ "$family" = prototype ]; then
        extra=-DPROTOTYPE_PROBE
        source=prototype_drive_tests.cpp
    fi
    for mode in timing allocations; do
        count=
        if [ "$mode" = allocations ]; then count=-DCOUNT_ALLOCATIONS; fi
        /usr/bin/clang++ -O3 -DNDEBUG -std=c++20 -isysroot /Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk -Iinclude $extra $count "-DPROBE_SOURCE=\"$root/tests/$source\"" '-DTASK13_EVIDENCE_DIR="/private/tmp/unused-issue29-reuse-prefix"' "$evidence/prefix.cpp" "$build/libvehicle_core.a" "$build/libvehicle_common.a" -o "$build/probes/$family-$mode"
    done
done
