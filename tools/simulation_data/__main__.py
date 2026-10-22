"""Explicit finite offline runs; never starts a scheduler or uploads data."""
import argparse
import json
from pathlib import Path
from .common import verify_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    power = sub.add_parser("powertrain")
    power.add_argument("--source", required=True, type=Path)
    power.add_argument("--output", required=True, type=Path)
    ride = sub.add_parser("ride")
    ride.add_argument("--output", required=True, type=Path)
    prepare = sub.add_parser("cfd-prepare")
    prepare.add_argument("--output", required=True, type=Path)
    run = sub.add_parser("cfd-run")
    run.add_argument("--cases", required=True, type=Path)
    run.add_argument("--case")
    collect = sub.add_parser("cfd-collect")
    collect.add_argument("--cases", required=True, type=Path)
    collect.add_argument("--output", required=True, type=Path)
    verify = sub.add_parser("verify")
    verify.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "powertrain":
        from .powertrain import generate_powertrain
        result = generate_powertrain(args.source, args.output)
    elif args.command == "ride":
        from .ride import generate_ride
        result = generate_ride(args.output)
    elif args.command == "cfd-prepare":
        from .cfd import prepare_cases
        result = prepare_cases(args.output)
    elif args.command == "cfd-run":
        from .cfd import run_cases
        result = run_cases(args.cases, args.case)
    elif args.command == "cfd-collect":
        from .cfd import collect_cfd
        result = collect_cfd(args.cases, args.output)
    else:
        result = verify_package(args.path)
        result = {key: value for key, value in result.items() if key != "files"}
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
