# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: C:/Python312/python.exe .omo/evidence/prototype-product-ten-rounds-20261023/r2/verify.py

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = Path(__file__).resolve().parent


def main() -> int:
    environment = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    commands = []
    assertions = []
    with tempfile.TemporaryDirectory(prefix="cli-r2-") as temporary:
        sandbox = Path(temporary)

        def run(label: str, arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
            argv = [sys.executable, *arguments]
            result = subprocess.run(argv, cwd=ROOT, env=environment, capture_output=True, check=False)
            (EVIDENCE / (label + ".stdout")).write_bytes(result.stdout)
            (EVIDENCE / (label + ".stderr")).write_bytes(result.stderr)
            commands.append({"label": label, "argv": argv, "cwd": str(ROOT), "exit": result.returncode})
            return result

        targeted = run("targeted-final", ["-m", "unittest", "discover", "-s", "tests/design_study", "-p", "test_templates.py", "-v"])
        full = run("full", ["-m", "unittest", "discover", "-s", "tests/design_study", "-p", "test_*.py", "-v"])
        assert targeted.returncode == full.returncode == 0
        for name in ("legacy-ice", "legacy-ev", "extended-ice", "extended-ev"):
            output = sandbox / (name + " 中文.json")
            created = run(name + "-template", ["-m", "tools.design_study", "template", "--name", name, "--output", str(output)])
            assert created.returncode == 0, created.stderr
            (EVIDENCE / (name + "-generated.json")).write_bytes(output.read_bytes())
            valid = run(name + "-validate", ["-m", "tools.design_study", "validate", "--input", str(output)])
            planned = run(name + "-plan", ["-m", "tools.design_study", "plan", "--input", str(output)])
            assert valid.returncode == planned.returncode == 0
            plan = json.loads(planned.stdout)
            assert len(plan["cases"]) == 9 and plan["estimated_invocations"] == 18
            assert plan["estimated_rows"] == 1809
            expected = ("assumed-1d-v0.1", "assumed-1d-grade-v0.1")
            schemas = ("longitudinal-demo-1", "longitudinal-grade-demo-1")
            if name.startswith("extended"):
                expected = ("assumed-fixed-split-slip-thermal-v0.8", "assumed-fixed-split-grade-slip-thermal-v0.5")
                schemas = ("longitudinal-slip-thermal-8", "longitudinal-grade-slip-thermal-5")
            for case in plan["cases"]:
                grade = case["scenario_id"] == "uphill"
                assert case["contract"]["model_version"] == expected[grade]
                assert case["contract"]["csv_schema"] == schemas[grade]
                assert case["contract"]["manifest_schema"] == "vehicle-experiment-manifest-1"
            raw = json.loads(output.read_bytes())
            for variant in (*raw["candidates"], *raw["scenarios"]):
                variant["label"] = "Changed label " + variant["id"]
            relabeled = sandbox / (name + "-relabeled.json")
            relabeled.write_text(json.dumps(raw), encoding="utf-8")
            second = run(name + "-relabeled-plan", ["-m", "tools.design_study", "plan", "--input", str(relabeled)])
            assert second.returncode == 0
            renamed_plan = json.loads(second.stdout)
            assert plan["study_identity"] != renamed_plan["study_identity"]
            assert plan["cases"] == renamed_plan["cases"]
            assertions.append({"template": name, "cases": 9, "rows": 1809, "label_options_and_case_identity_equal": True})
        sentinel = sandbox / "existing binary 中文.json"
        sentinel.write_bytes(b"existing-output\x00\xff\r\n")
        before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        rejected = run("existing-output", ["-m", "tools.design_study", "template", "--name", "extended-ev", "--output", str(sentinel)])
        after = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        assert rejected.returncode == 1 and rejected.stdout == b""
        diagnostic = json.loads(rejected.stderr)["error"]
        assert diagnostic["code"] == "output_io" and diagnostic["path"] == str(sentinel)
        assert before == after
        assertions.append({"existing_output_sha256_before": before, "existing_output_sha256_after": after,
                           "exit": rejected.returncode, "actual_path_reported": True})
    result = {"python": sys.version, "environment": {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"},
              "commands": commands, "assertions": assertions,
              "cleanup": {"temporary_directory": temporary, "context_cleanup_completed": True,
                          "subprocess_calls_completed": len(commands), "native_solver_invocations": 0,
                          "preexisting_product_pycache": "preserved; no deletion attempted"}}
    (EVIDENCE / "verification.json").write_text(json.dumps(result, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"commands": len(commands), "assertions": len(assertions), "status": "passed"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
