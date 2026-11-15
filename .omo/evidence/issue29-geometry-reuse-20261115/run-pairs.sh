#!/bin/sh
set -eu
evidence="$PWD/.omo/evidence/issue29-geometry-reuse-20261115"
run() {
    label=$1 family=$2 divisor=$3 scenario=$4 build=$5 mode=$6
    log="$evidence/$label-$family-$scenario-r$divisor"
    test ! -e "$log.log"
    trace="$PWD/$build/probes/$label-$family-$scenario-r$divisor.csv"
    date -u +%FT%TZ > "$log.started"
    printf '%s\n' "$PWD/$build/probes/$family-$mode $divisor $scenario $trace" > "$log.command"
    set +e
    /usr/bin/time -p "$build/probes/$family-$mode" "$divisor" "$scenario" "$trace" > "$log.log" 2> "$log.time"
    code=$?
    set -e
    printf '%s\n' "$code" > "$log.exit"
    date -u +%FT%TZ > "$log.finished"
    printf '%s exit=%s ' "$label-$family-$scenario-r$divisor" "$code"
    tail -1 "$log.log"
    if [ "$code" -ne 0 ]; then exit "$code"; fi
}
case "$1" in
screen)
    for scenario in mode drive; do
        for arm in A1 B1 B2 A2; do
            case "$arm" in A*) build=build-reuse-baseline;; B*) build=build-reuse-candidate;; esac
            for family in suspension prototype; do run "$arm" "$family" 1 "$scenario" "$build" timing; done
        done
    done
    ;;
refinement)
    for divisor in 2 4; do
        for scenario in mode drive; do
            for family in suspension prototype; do
                run scale-A "$family" "$divisor" "$scenario" build-reuse-baseline timing
                run scale-B "$family" "$divisor" "$scenario" build-reuse-candidate timing
            done
        done
    done
    ;;
allocations)
    for scenario in mode drive; do
        run count-A suspension 1 "$scenario" build-reuse-baseline allocations
        run count-B suspension 1 "$scenario" build-reuse-candidate allocations
    done
    ;;
*) exit 2;;
esac
