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

run_probe() {
    name=$1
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
}

run_probe rear-array
test "$status" -eq 2
grep -Fq -- 'expected finite number' "$out/rear-array.stderr"
test ! -e "$csv"
test ! -e "$csv.manifest.json"

run_probe rear-key
test "$status" -eq 0
test -s "$csv"
test -s "$csv.manifest.json"
"$cli" --replay "$csv.manifest.json" >"$out/rear-key.replay.stdout" 2>"$out/rear-key.replay.stderr"
grep -Fq -- '-> REPRODUCED' "$out/rear-key.replay.stdout"
printf 'DES-065 rear scalar reproduced. The rear array was rejected.\n'
