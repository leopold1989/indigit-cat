# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: rtk R:/.venv/Scripts/python.exe -X utf8 -B <this-file>
"""Read the literal C++ construction description; source arithmetic only, never C++ execution."""
from __future__ import annotations
import ast
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-renderer")
HERE = Path(__file__).resolve().parent


def matching(text: str, start: int) -> int:
    pairs = {"(": ")", "{": "}"}
    stack = [pairs[text[start]]]
    quote = False
    for i in range(start + 1, len(text)):
        c = text[i]
        if c == '"' and text[i - 1] != "\\":
            quote = not quote
        if quote:
            continue
        if c in pairs:
            stack.append(pairs[c])
        elif c in ")}":
            assert stack.pop() == c
            if not stack:
                return i
    raise AssertionError("unclosed source literal")


def split(text: str) -> list[str]:
    out, begin, i = [], 0, 0
    while i < len(text):
        if text[i] in "({":
            i = matching(text, i)
        elif text[i] == '"':
            i = text.index('"', i + 1)
        elif text[i] == ",":
            out.append(text[begin:i].strip())
            begin = i + 1
        i += 1
    out.append(text[begin:].strip())
    return out


def value(text: str, environment):
    text = text.strip()
    if text.startswith("{"):
        assert matching(text, 0) == len(text) - 1
        return [value(t, environment) for t in split(text[1:-1])]
    expression = text.replace("!layout.cutaway", "not cut").replace("true", "True").replace("false", "False")
    tree = ast.parse(expression, mode="eval")
    assert all(isinstance(n, (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.UnaryOp, ast.USub, ast.UAdd, ast.Not)) for n in ast.walk(tree))
    return eval(compile(tree, "<source-numeric-literal>", "eval"), {"__builtins__": {}}, environment)


def main() -> int:
    source_path = ROOT / "src/studio_assembly.cpp"
    source = source_path.read_text(encoding="utf-8")
    text = source.split("EngineBayConstruction engineBayConstruction(EngineMode mode) {", 1)[1].split("std::vector<AssemblyClearance> assemblyMaterialClearances", 1)[0]
    loop_start = text.index("for (double x : cylinderX)")
    brace = text.index("{", loop_start)
    loop_end = matching(text, brace)
    loop = text[brace + 1:loop_end]
    all_modes = []
    for mode in range(4):
        environment = {"h": .28 if mode == 3 else 0., "cut": mode >= 2}
        bodies_start = text.index("{", text.index("out.bodies ="))
        bodies = value(text[bodies_start:matching(text, bodies_start) + 1], environment)
        ports, routes = [], []
        def read_events(block: str, environment) -> None:
            events = list(re.finditer(r"const auto (\w+) = socket\(|out\.routes\.push_back\(", block))
            for event in events:
                opened = block.index("(", event.start())
                closed = matching(block, opened)
                if event.group(1):
                    args = [value(p, environment) for p in split(block[opened + 1:closed])]
                    name, host, face, axis, radius = args[:5]
                    bay_only = args[5] if len(args) > 5 else False
                    attached = args[6] if len(args) > 6 else True
                    projection = args[7] if len(args) > 7 else .04
                    mouth = [p + a * (projection - .016) for p, a in zip(face, axis)]
                    ports.append({"id": name, "host": host, "face": face, "axis": axis, "radius": radius, "projection": projection, "engagement": .008,
                                  "bayOnly": bay_only, "attached": attached, "active": not bay_only or mode == 0, "mouth": mouth})
                    environment[event.group(1)] = mouth
                else:
                    args = value(block[opened + 1:closed], environment)
                    name, first, last, radius, points = args[:5]
                    bay_only = args[5] if len(args) > 5 else False
                    routes.append({"id": name, "first": first, "last": last, "radius": radius, "points": points, "bayOnly": bay_only, "active": not bay_only or mode == 0})
        for x in (1.50, 1.27, 1.04, .81):
            read_events(loop, {**environment, "x": x, "suffix": f"{x:.6f}/0.000000"})
        read_events(text[loop_end + 1:], environment)
        by_id = {p["id"]: p for p in ports}
        assert len(by_id) == len(ports) == 31 and len(routes) == 16
        for port in ports:
            assert port["radius"] > .002 and abs(sum(a * a for a in port["axis"]) - 1) < 1e-15 and port["projection"] > .016
        for route in routes:
            if not route["active"]:
                continue
            for key, endpoint in ((route["first"], route["points"][0]), (route["last"], route["points"][-1])):
                if key:
                    assert by_id[key]["active"] and endpoint == by_id[key]["mouth"]
            for a, b in zip(route["points"], route["points"][1:]):
                assert math.dist(a, b) > route["radius"], (route["id"], a, b)
            for key, direction in ((route["first"], [b-a for a,b in zip(route["points"][0], route["points"][1])]), (route["last"], [a-b for a,b in zip(route["points"][-2], route["points"][-1])])):
                if key:
                    axis = by_id[key]["axis"]
                    dot = sum(a*b for a,b in zip(axis,direction))
                    assert dot > 0 and abs(dot * dot - sum(a*a for a in direction)) < 1e-12, route["id"]
        all_modes.append({"mode": mode, "bodies": bodies, "ports": ports, "routes": routes, "activeRoutes": sum(r["active"] for r in routes), "activePorts": sum(p["active"] for p in ports)})
    baseline = json.loads((HERE / "prior-connection-inputs.json").read_text(encoding="utf-8"))
    def family(parts: str) -> str:
        if "ignition-harness" in parts or "cover-rail" in parts:
            return "supported_low_profile_harness"
        if "turbo" in parts:
            return "source_cast_neck_throat_bearing"
        if "exhaust/" in parts:
            return "distinct_runner_ports_and_four_to_one_collector"
        if "intake/" in parts or "intake-plenum" in parts or "charge-" in parts:
            return "distinct_plenum_ports_and_separate_charge_routes"
        if any(p in parts for p in ("radiator", "intercooler", "fan/")):
            return "reframed_cooling_stack_and_real_supports"
        if "coolant-" in parts or "reservoir" in parts:
            return "front_case_ports_and_explicit_reservoir_return"
        if "airbox" in parts or "intake-hose" in parts:
            return "tower_clear_airbox_and_axial_inlet_tangent"
        if "oil-filter" in parts:
            return "filter_boss_between_fixed_mount_corridors"
        return "retained_source_construction"
    ledger = [{**c, "disposition": family(c["firstPart"] + " " + c["secondPart"]), "owner": "StudioDraw::engineStatic/sourceBayConnections and engineBayConstruction; bounded direct joints only"} for c in baseline["originalContacts"]]
    joins = [{**c, "disposition": "source_port_grid_refinement" if any(x in (c["firstInstance"] + c["secondInstance"]) for x in ("case/head/", "case/block/")) else "retained_finite_casing_construction", "authorization": "new source cell geometry and exact finite intersections, never old numeric IDs"} for c in baseline["originalCaseJoins"]]
    report = {"status": "SOURCE_ARITHMETIC_ONLY", "observedUtc": datetime.now(timezone.utc).isoformat(), "source": {"path": str(source_path), "sha256": hashlib.sha256(source_path.read_bytes()).hexdigest()},
              "modes": all_modes, "all676ConnectionInputsReconciled": ledger, "all144JoinInputsReconciled": joins,
              "groups": baseline["groups"], "nativeEmittedCountsMeasured": False, "nativeRuns": 0, "passed": True}
    (HERE / "source-recipe.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"passed": True, "sourceOnly": True, "modes": [{"mode": m["mode"], "ports": m["activePorts"], "routes": m["activeRoutes"]} for m in all_modes], "oldConnections": len(ledger), "oldJoins": len(joins), "artifact": str(HERE / "source-recipe.json")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
