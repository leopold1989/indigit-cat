# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: rtk R:/.venv/Scripts/python.exe -X utf8 -B <this-file>
"""Conservative source-route separation, including all emitted torus clamps."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

type Vec = tuple[float, float, float]
HERE: Final = Path(__file__).resolve().parent
CHECKER: Final = Path("C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-renderer")


@dataclass(frozen=True, slots=True)
class Segment:
    route: str
    index: int
    a: Vec
    b: Vec
    radius: float


def sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a: Vec, b: Vec) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def distance(first: Segment, second: Segment) -> float:
    """Minimize squared distance on two closed line segments (no mesh predicate)."""
    u, v, w = sub(first.b, first.a), sub(second.b, second.a), sub(first.a, second.a)
    aa, bb, cc, dd, ee = dot(u, u), dot(u, v), dot(v, v), dot(u, w), dot(v, w)
    determinant = aa * cc - bb * bb
    candidates = [(0., max(0., min(1., ee / cc))), (1., max(0., min(1., (ee + bb) / cc))),
                  (max(0., min(1., -dd / aa)), 0.), (max(0., min(1., (bb - dd) / aa)), 1.)]
    if determinant > 1e-15 * aa * cc:
        s, t = (bb * ee - cc * dd) / determinant, (aa * ee - bb * dd) / determinant
        if 0 <= s <= 1 and 0 <= t <= 1:
            candidates.append((s, t))
    return math.sqrt(min(sum((w[i] + s * u[i] - t * v[i]) ** 2 for i in range(3)) for s, t in candidates))


def main() -> None:
    assert Path.cwd() == CHECKER
    assert datetime.now(timezone.utc) < datetime.fromisoformat("2026-11-03T07:04:35.002+00:00")
    source = json.loads((HERE / "source-recipe.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(Path(source["source"]["path"]).read_bytes()).hexdigest() == source["source"]["sha256"]
    results = []
    for mode in source["modes"]:
        segments = []
        for route in mode["routes"]:
            if not route["active"]:
                continue
            for index, (a, b) in enumerate(itertools.pairwise(route["points"])):
                segments.append(Segment(route["id"], index, tuple(a), tuple(b), route["radius"] + .0035))
        pairs = []
        for first, second in itertools.combinations(segments, 2):
            if first.route == second.route and abs(first.index - second.index) <= 1:
                continue  # Adjacent elbow joints are tested separately on actual material.
            gap = distance(first, second) - first.radius - second.radius
            pairs.append({"first": first.route, "firstSegment": first.index, "second": second.route,
                          "secondSegment": second.index, "lowerBoundM": gap, "certifies1mm": gap >= .001})
        results.append({"mode": mode["mode"], "segmentPairs": len(pairs), "minimumLowerBoundM": min(p["lowerBoundM"] for p in pairs),
                        "unresolved": [p for p in pairs if not p["certifies1mm"]], "pairs": pairs})
    report = {"kind": "SOURCE_ROUTE_BOUNDS_ONLY", "source": source["source"], "observedUtc": datetime.now(timezone.utc).isoformat(),
              "method": "Every pipe and its end torus lie in the closed segment capsule of radius route.radius+.0035; minimum axis distance subtracts both capsule radii. No collision witnesses or contact boxes used.",
              "modes": results, "allRouteBoundsCertify1mm": all(not row["unresolved"] for row in results),
              "scope": "All active route/route pairs and nonadjacent segments; does not certify sockets, occupied hosts, supports, harness, hood or full material acceptance.", "nativeRuns": 0}
    (HERE / "route-bounds.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"allRouteBoundsCertify1mm": report["allRouteBoundsCertify1mm"], "modes": [{k: v for k, v in row.items() if k != "pairs"} for row in results]}))


if __name__ == "__main__":
    main()
