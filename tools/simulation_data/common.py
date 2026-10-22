"""Small shared numerical and exclusive, hash-bound artifact primitives."""
import csv
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import platform


PLATFORM = {"id": "generic-lab-v1", "provenance": "assumed", "mass_kg": 1600.,
            "sprung_mass_kg": 1440., "unsprung_mass_each_kg": 40.,
            "wheelbase_m": 2.6, "track_m": 1.6, "radius_m": .31,
            "cg_height_m": .55, "Ixx_kgm2": 650., "Iyy_kgm2": 2400.,
            "g_mps2": 9.80665}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def finite(values):
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) for v in values):
        raise ValueError("nonfinite or nonnumeric value")


def rk4_step(rhs, t, state, h):
    finite([t, h, *state])
    if h <= 0:
        raise ValueError("step must be positive")
    k1 = rhs(t, state)
    k2 = rhs(t + h/2, [y+h*k/2 for y, k in zip(state, k1)])
    k3 = rhs(t + h/2, [y+h*k/2 for y, k in zip(state, k2)])
    k4 = rhs(t + h, [y+h*k for y, k in zip(state, k3)])
    if any(len(k) != len(state) for k in (k1, k2, k3, k4)):
        raise ValueError("derivative dimension mismatch")
    result = [y+h*(a+2*b+2*c+d)/6 for y, a, b, c, d in zip(state, k1, k2, k3, k4)]
    finite(result)
    return result


def safe_relative(name):
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
        raise ValueError("unsafe artifact path")
    return path


class Package:
    """New directory only. COMPLETE binds the manifest, written last."""
    def __init__(self, root, name, config):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=False)
        self.name = name
        self.json("configuration.json", config)
        self.json("generator.json", {
            "python": platform.python_version(),
            "files": {p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
            "reproduce": "See repository tools/simulation_data/README.md and DES-028",
        })

    def __enter__(self):
        return self

    def __exit__(self, kind, error, trace):
        if error is not None:
            self.json("FAILED.json", {"execution": "failed", "error": str(error)})
        elif not (self.root / "COMPLETE").exists():
            self.json("FAILED.json", {"execution": "partial", "error": "not finalized"})
        return False

    def path(self, name):
        result = self.root.joinpath(*safe_relative(name).parts)
        result.parent.mkdir(parents=True, exist_ok=True)
        return result

    def json(self, name, value):
        # Serialize before opening: serialization failure cannot leave invalid JSON.
        payload = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        with self.path(name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(payload + "\n")

    def text(self, name, value):
        with self.path(name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(value)

    def csv(self, name, columns, rows):
        count = 0
        with self.path(name).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(columns)
            for row in rows:
                if len(row) != len(columns):
                    raise ValueError("CSV row width mismatch")
                finite(v for v in row if not isinstance(v, str) and v is not None)
                writer.writerow(format(v, ".12g") if isinstance(v, float) else v for v in row)
                count += 1
        return count

    def finish(self, validation):
        if validation.get("execution") != "complete":
            raise ValueError("incomplete computation cannot get COMPLETE")
        self.json("validation.json", validation)
        files = {}
        for file in sorted(self.root.rglob("*")):
            if file.is_symlink():
                raise ValueError("symlinks not permitted")
            if file.is_file():
                files[file.relative_to(self.root).as_posix()] = {
                    "sha256": digest(file), "bytes": file.stat().st_size}
        manifest = {"schema": "simulation-package-1", "package": self.name,
                    "origin": "simulation", "scientific_state": "unvalidated",
                    "independent_review": "missing", "map_eligible": False,
                    "frame": "body_x_forward_y_left_z_up", "files": files}
        self.json("manifest.json", manifest)
        self.text("COMPLETE", digest(self.root / "manifest.json") + "\n")
        return manifest


def verify_package(root):
    root = Path(root)
    if root.is_symlink() or (root / "FAILED.json").exists():
        raise ValueError("failed or linked package")
    for p in root.rglob("*"):
        if p.is_symlink():
            raise ValueError("linked artifact")
    if (root / "COMPLETE").read_text(encoding="utf-8").strip() != digest(root / "manifest.json"):
        raise ValueError("manifest checksum mismatch")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("schema") != "simulation-package-1" or
            manifest.get("scientific_state") != "unvalidated" or manifest.get("map_eligible") is not False):
        raise ValueError("invalid package contract")
    expected = set(manifest["files"]) | {"manifest.json", "COMPLETE"}
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if expected != actual:
        raise ValueError("artifact inventory mismatch")
    for name, record in manifest["files"].items():
        file = root.joinpath(*safe_relative(name).parts)
        if file.stat().st_size != record["bytes"] or digest(file) != record["sha256"]:
            raise ValueError("artifact checksum mismatch: " + name)
    return manifest
