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
    verify = sub.add_parser("verify")
    verify.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "powertrain":
        from .powertrain import generate_powertrain
        result = generate_powertrain(args.source, args.output)
    elif args.command == "ride":
        from .ride import generate_ride
        result = generate_ride(args.output)
    else:
        result = verify_package(args.path)
        result = {key: value for key, value in result.items() if key != "files"}
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
