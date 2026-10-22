"""Pinned measured mean-flow extraction for REQ-032; no scientific validation."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys


BYTE_LIMIT = 12 * 1024 * 1024
LINE_LIMIT = 512
POINT_LIMIT = 150000
SOURCE = {
    "id": "10.17028/rd.lboro.12881213.v1;file=24605960",
    "sha256": "25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc",
    "member": "FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat",
    "url": "https://ndownloader.figshare.com/files/24605960",
    "license": "CC-BY-NC-4.0",
    "authors": ["Varney", "Passmore", "Wittmeier", "Kuthada"],
    "provenance": "measured",
}
VARIABLES = (
    "x (m)", "y (m)", "z (m)", "u_mean (m/s)", "w_mean (m/s)",
    "RMS_u_prime (m/s)", "RMS_w_prime (m/s)", "velocity_magnitude (m/s)",
)
TITLE = re.compile(r'TITLE\s*=\s*"[^"\r\n]*"')
ZONE = re.compile(
    r'ZONE\s+T\s*=\s*"[^"\r\n]*"\s*,\s*I\s*=\s*([0-9]+)'
    r'\s*,\s*J\s*=\s*([0-9]+)\s*,\s*K\s*=\s*([0-9]+)'
)
NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def parse_dat(text: str) -> dict:
    """Parse this DAT dialect into ascending source X/Z axes and x-fast data.

    Self-written small fixtures are supported here for software tests. This
    parser alone does not establish source identity; extract owns admission.
    Source I counts Z and J counts X; no body-frame transformation is made.
    """
    if not isinstance(text, str) or len(text) > BYTE_LIMIT:
        raise ValueError("DAT exceeds byte limit or is not text")
    try:
        raw = text.encode("ascii")
    except UnicodeEncodeError as error:
        raise ValueError("DAT must be ASCII") from error
    if b"\x00" in raw:
        raise ValueError("DAT contains NUL")
    lines = raw.splitlines()
    if any(len(line) > LINE_LIMIT for line in lines):
        raise ValueError("DAT exceeds line byte limit")
    if len(lines) < 3 or not TITLE.fullmatch(lines[0].decode("ascii").strip()):
        raise ValueError("invalid DAT TITLE header")
    expected_variables = r'VARIABLES\s*=\s*' + r'\s*,\s*'.join(
        '"' + re.escape(name) + '"' for name in VARIABLES
    )
    if not re.fullmatch(expected_variables, lines[1].decode("ascii").strip()):
        raise ValueError("invalid DAT VARIABLES header")
    zone = ZONE.fullmatch(lines[2].decode("ascii").strip())
    if zone is None:
        raise ValueError("invalid DAT ZONE header")
    nz, nx, depth = (int(value) for value in zone.groups())
    count = nx * nz
    if nx < 2 or nz < 2 or depth != 1 or count > POINT_LIMIT:
        raise ValueError("DAT dimensions or point limit invalid")
    if len(lines) != count + 3:
        raise ValueError("DAT row count differs from dimensions")

    points = {}
    x_values = set()
    z_values = set()
    for line in lines[3:]:
        tokens = line.decode("ascii").split()
        if len(tokens) != len(VARIABLES) or any(not NUMBER.fullmatch(token) for token in tokens):
            raise ValueError("DAT row must contain eight numeric fields")
        values = [float(token) for token in tokens]
        if not all(math.isfinite(value) for value in values):
            raise ValueError("DAT contains nonfinite value")
        x, y, z, u, w, *_ = values
        if y != 0:
            raise ValueError("DAT must have y=0 source plane")
        sentinel_count = sum(value == -9999 for value in values[3:])
        if sentinel_count not in (0, 5):
            raise ValueError("DAT contains partial sentinel")
        if (x, z) in points:
            raise ValueError("DAT contains duplicate coordinate")
        valid = sentinel_count == 0
        points[x, z] = (u if valid else None, w if valid else None, valid)
        x_values.add(x)
        z_values.add(z)
    if len(x_values) != nx or len(z_values) != nz:
        raise ValueError("DAT is not a rectangular grid matching I/Z and J/X")

    x_axis = sorted(x_values)
    z_axis = sorted(z_values)
    u_values, w_values, mask = [], [], []
    for z in z_axis:
        for x in x_axis:
            if (x, z) not in points:
                raise ValueError("DAT contains missing grid coordinate")
            u, w, valid = points[x, z]
            u_values.append(u)
            w_values.append(w)
            mask.append(valid)
    return {"x": x_axis, "z": z_axis, "u": u_values, "w": w_values,
            "valid": mask, "y_m": 0}


def extract(input_path: Path, output_dir: Path) -> Path:
    """Admit the pinned bytes, validate, then exclusively create a local package."""
    with input_path.open("rb") as stream:
        raw = stream.read(BYTE_LIMIT + 1)
    if len(raw) > BYTE_LIMIT:
        raise ValueError("DAT exceeds byte limit")
    if hashlib.sha256(raw).hexdigest() != SOURCE["sha256"]:
        raise ValueError("DAT SHA256 does not match the pinned source")
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("DAT must be ASCII") from error
    grid = parse_dat(text)
    package = {
        "schema": "mean-flow-2d-1", "source": SOURCE,
        "scientificState": "unvalidated", "map_eligible": False,
        "frame": "source_xz", "units": {"position": "m", "velocity": "m/s"},
        **grid,
    }
    encoded = (json.dumps(package, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")) + "\n").encode("ascii")
    output_dir.mkdir(parents=True, exist_ok=False)
    output_path = output_dir / "flow.json"
    with output_path.open("xb") as stream:
        stream.write(encoded)
    # A partial flow is never marked successful. COMPLETE is the final write.
    marker = output_dir / "COMPLETE"
    marker_created = False
    try:
        with marker.open("xb") as stream:
            marker_created = True
            stream.write(b"mean-flow-2d-1\n")
    except OSError:
        if marker_created:
            marker.unlink(missing_ok=True)
        raise
    return output_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        output = extract(args.input, args.output_dir)
    except (OSError, ValueError) as error:
        print(f"mean-flow: {error}", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
