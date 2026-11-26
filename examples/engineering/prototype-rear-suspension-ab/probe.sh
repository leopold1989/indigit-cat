#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
    printf 'Usage: sh %s VEHICLE_CLI NEW_OUTPUT_DIR\n' "$0" >&2
    exit 2
fi

example_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
fixture_dir="$example_dir/../../../tests/data/prototype"
fixture="$fixture_dir/ev-assumed.json"
cli=$1
out=$2
mkdir -- "$out"
cp -- "$fixture_dir/definition-ev.json" "$out/definition-ev.json"

# The original fixture is a positive control for the CLI and the frozen definition.
if "$cli" --model prototype --prototype-config "$fixture" --output "$out/control.csv" \
    >"$out/control.stdout" 2>"$out/control.stderr"; then
    control_status=0
else
    control_status=$?
fi
printf 'control cli_exit=%s\n' "$control_status"
if [ "$control_status" -ne 0 ]; then
    cat "$out/control.stderr" >&2
    exit 1
fi
test -s "$out/control.csv"
test -s "$out/control.csv.manifest.json"

check_rejection() {
    name=$1
    diagnostic=$2
    config="$out/$name.json"
    csv="$out/$name.csv"
    patch --batch --fuzz=0 -s -o "$config" "$fixture" "$example_dir/$name.patch"
    if "$cli" --model prototype --prototype-config "$config" --output "$csv" \
        >"$out/$name.stdout" 2>"$out/$name.stderr"; then
        status=0
    else
        status=$?
    fi
    printf '%s cli_exit=%s\n' "$name" "$status"
    cat "$out/$name.stderr"
    test "$status" -eq 2 && grep -Fq -- "$diagnostic" "$out/$name.stderr" &&
        test ! -e "$csv" && test ! -e "$csv.manifest.json"
}

check_rejection rear-array 'expected finite number'
check_rejection rear-key 'unknown field: rearDamperNspm'
printf 'M40 rear-only damper input rejected in both checks. No A/B was run.\n'
