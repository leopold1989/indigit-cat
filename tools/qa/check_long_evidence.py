"""Match the seven embedded long-test cases to the tagged run without running a solver."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

TAG = "qa-refactor-20261215"
REPORT = "specs/001-simplify-code-index/refactor-20261215-evidence.json"
CASES = {
    "suspension.refinement", "suspension.static_equilibrium", "suspension.accel_brake",
    "suspension.left_right", "suspension.coupled_energy", "prototype_drive.coupled_pitch",
    "prototype_powertrain.integration_refinement",
}
TRACES = {f"{kind}-{level}{suffix}.csv" for kind in ("mode", "drive")
          for level in (1, 2, 4) for suffix in ("", "-steps")}


def tagged_run(root: Path, platform: str) -> tuple[dict, dict]:
    """The working copy of the report cannot override the annotated tag."""
    ref = f"refs/tags/{TAG}"
    git = ["git", "-C", str(root), "cat-file"]
    tag = subprocess.check_output([*git, "tag", ref])
    report = subprocess.check_output([*git, "blob", f"{ref}:{REPORT}"])
    pin = b"evidence-sha256 " + hashlib.sha256(report).hexdigest().encode()
    if pin not in tag.splitlines():
        raise ValueError("tag does not bind this evidence file")
    data = json.loads(report)
    sources = data["long"]["input_sha256_lf"]
    run = data["long"][platform]
    if data["tag"] != TAG or not isinstance(sources, dict) or len(sources) != 69 or set(run["cases"]) != CASES:
        raise ValueError("incomplete reference for the tagged calculation")
    if any(c["status"] != "PASS" for c in run["cases"].values()) or set(run["trace_sha256"]) != TRACES:
        raise ValueError("reference does not cover seven successful cases and twelve files")
    return sources, run


def differences(root: Path, expected: dict, *, sources: bool) -> list[str]:
    """Source checkouts can be LF or CRLF. Output CSVs must match byte for byte."""
    root = root.resolve(strict=True)
    changed = [] if sources else sorted(p.name for p in root.iterdir() if p.name not in expected)
    for name, digest in expected.items():
        path = root / name
        if not path.is_relative_to(root) or ".." in path.parts or path.resolve() != path or not path.is_file():
            changed.append(name)
            continue
        if sources:
            actual = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        else:
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != digest:
            changed.append(name)
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("windows", "linux"),
                        help="historical execution profile to look up")
    parser.add_argument("--traces", type=Path, help="optional existing directory of twelve Task13 CSVs")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    try:
        sources, run = tagged_run(root, args.platform)
        changed = differences(root, sources, sources=True)
        if args.traces is not None:
            changed.extend(differences(args.traces, run["trace_sha256"], sources=False))
    except (OSError, subprocess.CalledProcessError, KeyError, ValueError, TypeError) as exc:
        print(f"UNAVAILABLE {TAG} {exc}", file=sys.stderr)
        return 2
    if changed:
        print("DIFFERENT", *changed, sep="\n")
        return 1
    traces = "MATCH" if args.traces is not None else "NOT_CHECKED"
    print(f"MATCH {TAG} {args.platform} embedded_inputs=69 traces={traces}")
    print("Historical evidence only. Current toolchain, runtime and scientific validation NOT_CHECKED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
