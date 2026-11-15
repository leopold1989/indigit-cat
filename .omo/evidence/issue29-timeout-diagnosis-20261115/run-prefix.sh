#!/bin/sh
set -u
label=$1
family=$2
divisor=$3
scenario=$4
root=$(pwd)
out="$root/.omo/evidence/issue29-timeout-diagnosis-20261115"
bin="$root/build-format-macos/issue29-diagnostic/$family-prefix"
test ! -e "$out/$label.log" || exit 2
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$out/$label.started"
/usr/bin/pmset -g therm > "$out/$label.thermal" 2>&1
if test "$#" = 5; then
    trace="$root/build-format-macos/issue29-diagnostic/$label-steps.csv"
    printf '%s\n' "/usr/bin/time -p $bin $divisor $scenario $trace" > "$out/$label.command"
    /usr/bin/time -p "$bin" "$divisor" "$scenario" "$trace" > "$out/$label.log" 2> "$out/$label.time"
else
    printf '%s\n' "/usr/bin/time -p $bin $divisor $scenario" > "$out/$label.command"
    /usr/bin/time -p "$bin" "$divisor" "$scenario" > "$out/$label.log" 2> "$out/$label.time"
fi
rc=$?
printf '%s\n' "$rc" > "$out/$label.exit"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$out/$label.finished"
tail -1 "$out/$label.log"
printf 'exit=%s\n' "$rc"
exit "$rc"
