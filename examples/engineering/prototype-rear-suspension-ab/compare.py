"""Decode accepted snapshots: python compare.py BASE.csv REAR.csv NEW.csv.

Uses CPython 3.12.6 and only the standard library, as required by ENVIRONMENT.
Pitch is body rotation about +Y (rad); speed is world XY speed (m/s).
Contact slip and wheel loads require evaluation and are not inferred here.
"""

import csv
import hashlib
import math
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class InvalidJournal(ValueError):
    """The accepted snapshot or public-time alignment cannot be verified."""


@dataclass(frozen=True, slots=True)
class Response:
    step: int
    time_s: float
    pitch_rad: float
    speed_mps: float


def fields(data: bytes) -> Mapping[str, str]:
    prefix = b"prototype-snapshot-1"
    if not data.startswith(prefix):
        raise InvalidJournal("unsupported snapshot schema")
    offset = len(prefix)
    values: dict[str, str] = {}
    while offset < len(data):
        pair: list[str] = []
        for _ in range(2):
            colon = data.index(b":", offset)
            size = int(data[offset:colon])
            start = colon + 1
            offset = start + size
            if size < 0 or offset > len(data):
                raise InvalidJournal("invalid canonical field length")
            pair.append(data[start:offset].decode("utf-8"))
        key, value = pair
        if key in values:
            raise InvalidJournal(f"duplicate canonical field: {key}")
        values[key] = value
    return values


def responses(path: Path) -> tuple[Response, ...]:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(line for line in stream if not line.startswith("#"))
        result: list[Response] = []
        for row in rows:
            state = bytes.fromhex(row["state_hex"])
            if hashlib.sha256(state).hexdigest() != row["snapshot_sha256"]:
                raise InvalidJournal(f"snapshot hash mismatch: {path}")
            values = fields(state)
            step, time_s = int(row["accepted_step"]), float(row["time_s"])
            if step != int(values["steps"]) or time_s != float(values["time"]):
                raise InvalidJournal(f"public endpoint mismatch: {path}")
            pitch = float(values["y5"])
            speed = math.hypot(float(values["y14"]), float(values["y15"]))
            if not all(math.isfinite(value) for value in (time_s, pitch, speed)):
                raise InvalidJournal(f"nonfinite response: {path}")
            result.append(Response(step, time_s, pitch, speed))
    if not result:
        raise InvalidJournal(f"empty journal: {path}")
    return tuple(result)


def compare(base: Path, rear: Path, output: Path) -> None:
    left, right = responses(base), responses(rear)
    if [(r.step, r.time_s) for r in left] != [(r.step, r.time_s) for r in right]:
        raise InvalidJournal("different accepted public endpoints; interpolation is forbidden")
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("time_s", "base_pitch_rad", "rear_pitch_rad", "delta_pitch_rad",
                         "base_speed_mps", "rear_speed_mps", "delta_speed_mps"))
        for a, b in zip(left, right, strict=True):
            writer.writerow((a.time_s, a.pitch_rad, b.pitch_rad, b.pitch_rad - a.pitch_rad,
                             a.speed_mps, b.speed_mps, b.speed_mps - a.speed_mps))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    compare(*(Path(arg) for arg in sys.argv[1:]))
