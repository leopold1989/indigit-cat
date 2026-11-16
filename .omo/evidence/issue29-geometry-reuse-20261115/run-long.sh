#!/bin/sh
set -u
evidence="$PWD/.omo/evidence/issue29-geometry-reuse-20261115"
python=/Users/wuray/Downloads/digit-cat/project/tools/python/cpython-3.12.6-macos-x86_64-none/bin/python3.12
ctest=/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/ctest
if [ -e "$evidence/long-coupled" ] || [ -e "$evidence/long-suspension" ]; then exit 2; fi
"$python" "$evidence/monitor_run.py" "$evidence/long-coupled" /usr/bin/caffeinate -i "$ctest" --test-dir build-reuse-candidate -R '^prototype_drive\.coupled_pitch$' -j 1 -VV --output-junit "$evidence/long-coupled.xml"
coupled=$?
cp build-reuse-candidate/Testing/Temporary/LastTest.log "$evidence/long-coupled/LastTest.log" || exit 3
"$python" "$evidence/monitor_run.py" "$evidence/long-suspension" /usr/bin/caffeinate -i "$ctest" --test-dir build-reuse-candidate -R '^suspension\.refinement$' -j 1 -VV --output-junit "$evidence/long-suspension.xml"
suspension=$?
cp build-reuse-candidate/Testing/Temporary/LastTest.log "$evidence/long-suspension/LastTest.log" || exit 3
printf 'coupled_ctest_exit=%s\nsuspension_ctest_exit=%s\n' "$coupled" "$suspension" > "$evidence/long-exit-codes.txt"
if [ "$coupled" -ne 0 ]; then exit "$coupled"; fi
exit "$suspension"
