#!/bin/sh
set -u
family=$1
scenario=$2
label="profile-$family-$scenario"
out="$(pwd)/.omo/evidence/issue29-timeout-diagnosis-20261115"
bin="$(pwd)/build-format-macos/issue29-diagnostic/$family-prefix"
test ! -e "$out/$label.log" || exit 2
printf '%s\n' "$bin 4 $scenario; sample <child-pid> 3 1 -file $out/$label.sample" > "$out/$label.command"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$out/$label.started"
"$bin" 4 "$scenario" > "$out/$label.log" 2> "$out/$label.stderr" &
child=$!
printf '%s\n' "$child" > "$out/$label.pid"
sleep 1
/usr/bin/sample "$child" 3 1 -file "$out/$label.sample" > "$out/$label.sampler.log" 2>&1
sample_rc=$?
printf '%s\n' "$sample_rc" > "$out/$label.sampler.exit"
wait "$child"
rc=$?
printf '%s\n' "$rc" > "$out/$label.exit"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$out/$label.finished"
printf 'probe_exit=%s sampler_exit=%s\n' "$rc" "$sample_rc"
exit "$rc"
