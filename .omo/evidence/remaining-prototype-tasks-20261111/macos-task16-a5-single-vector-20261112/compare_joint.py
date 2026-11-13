"""Compare preregistered trajectories on the exact shared public grid."""

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from sys import argv
from typing import Final


LEVELS: Final = ("h", "h2", "h4")
PAIRS: Final = (("h", "h2"), ("h2", "h4"), ("h", "h4"))
GRID = (0., .004, .008, .012, .016)
METADATA: Final = {"public_step", "time_s", "snapshot_sha256", "mechanical_residual_J", "energy_total_J", "energy_anchor_J", "c_fl_m", "c_fr_m", "c_rl_m", "c_rr_m"}
LIMIT: Final = .01
# All preregistered SI floor scales are numerically 1 for this assumed case.
SCALE: Final = 1.


class ComparisonError(RuntimeError):
    """The supplied evidence does not meet the comparison input contract."""


@dataclass(frozen=True, slots=True)
class PairMaximum:
    coarse: str
    fine: str
    component: str
    absolute: float
    absolute_time_s: float
    relative: float
    relative_time_s: float
    roundoff_only: bool


def read_samples(file: Path) -> tuple[dict[str, str], ...]:
    with file.open(newline="") as stream:
        rows = tuple(csv.DictReader(stream))
    if tuple(float(row["time_s"]) for row in rows) != GRID:
        raise ComparisonError(f"{file.name}: comparison grid mismatch")
    return rows


def compare(coarse: str, fine: str, key: str, rows: dict[str, tuple[dict[str, str], ...]]) -> PairMaximum:
    """Find the absolute and scaled maxima; classify differences within 32 ULP separately."""
    a = [float(row[key]) for row in rows[coarse]]
    b = [float(row[key]) for row in rows[fine]]
    if not all(math.isfinite(x) for x in (*a, *b)):
        raise ComparisonError(f"Non-finite component {key} in {coarse}/{fine}")
    absolute = [abs(x - y) for x, y in zip(a, b, strict=True)]
    relative = [delta / max(abs(y), SCALE) for delta, y in zip(absolute, b, strict=True)]
    ia = max(range(len(GRID)), key=absolute.__getitem__)
    ir = max(range(len(GRID)), key=relative.__getitem__)
    # The rise is derived by subtracting ambient from absolute node temperature;
    # its precision is bounded by the input temperatures, not by ULPs of the rise.
    noise_scale = 300. if key == "temperature_rise_K" else 1.
    roundoff = all(
        d <= 32 * math.ulp(max(abs(x), abs(y), noise_scale))
        for d, x, y in zip(absolute, a, b, strict=True)
    )
    return PairMaximum(coarse, fine, key, absolute[ia], GRID[ia], relative[ir], GRID[ir], roundoff)


def run(directory: Path) -> None:
    """Write all pair maxima and report separately on the numerical threshold and convergence warnings."""
    rows = {level: read_samples(directory / f"{level}.csv") for level in LEVELS}
    first = rows["h"][0]
    columns = tuple(name for name in first if name not in METADATA)
    if not all(tuple(row) == tuple(first) for group in rows.values() for row in group):
        raise ComparisonError("Trajectory columns differ")
    if not all(group[0][name] == first[name] for group in rows.values() for name in columns):
        raise ComparisonError("Numeric initial states differ")
    results = {
        (coarse, fine): [compare(coarse, fine, name, rows) for name in columns]
        for coarse, fine in PAIRS
    }
    with (directory / "differences.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("coarse", "fine", "component", "max_abs", "max_abs_time_s", "max_scaled",
                         "max_scaled_time_s", "roundoff_only"))
        for pair in PAIRS:
            for item in results[pair]:
                writer.writerow((item.coarse, item.fine, item.component, item.absolute,
                                 item.absolute_time_s, item.relative, item.relative_time_s,
                                 item.roundoff_only))
    coarse_pair = results[("h", "h2")]
    fine_pair = results[("h2", "h4")]
    not_decreasing = [
        f.component for c, f in zip(coarse_pair, fine_pair, strict=True)
        if f.absolute > c.absolute and not f.roundoff_only
    ]
    roundoff_or_constant = [
        f.component for c, f in zip(coarse_pair, fine_pair, strict=True)
        if f.roundoff_only and c.roundoff_only
    ]
    worst = max((r for r in fine_pair if r.component != "temperature_rise_K"),
                key=lambda r: r.relative)
    summary = {
        "grid_s": GRID, "compared_components": len(columns),
        "worst_finest_pair_component": worst.component,
        "worst_finest_pair_scaled_difference": worst.relative,
        "worst_finest_pair_time_s": worst.relative_time_s,
        "finest_pair_exceeding_frozen_1_percent": [
            r.component for r in fine_pair if r.component != "temperature_rise_K" and r.relative > LIMIT
        ],
        "nonmonotonic_max_absolute_differences": not_decreasing,
        "roundoff_or_constant_at_both_refinements": roundoff_or_constant,
        "roundoff_screen": "32 ULP at max(abs(x),abs(y),1 SI); derived rise uses ambient 300 K as numerical floor only",
        "status": "This script compares aligned samples only. The A5 verdict additionally needs actual joint trial/event evidence and independent review.",
    }
    (directory / "comparison-summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    if len(argv) >= 3:
        GRID = tuple(float(argv[2]) * i for i in range((int(argv[3]) if len(argv) == 4 else 4) + 1))
    run(Path(argv[1]))
