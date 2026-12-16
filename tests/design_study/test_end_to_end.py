import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Final
import unittest

ROOT: Final = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("VEHICLE_STUDY_CMAKE"), "explicit CMake install integration entry required")
class InstalledWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory(prefix="study-r10-install-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.build = cls.root / "build"
        cls.prefix = cls.root / "installed 中文"
        cls.work = cls.root / "outside source"
        cls.work.mkdir()
        cls.environment = dict(os.environ)
        cls.environment.update(PYTHONPATH=str(cls.prefix / "share/vehicle"), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        command = [os.environ["VEHICLE_STUDY_CMAKE"], "-S", str(ROOT), "-B", str(cls.build), "-G", "Ninja",
                   "-DVEHICLE_DESKTOP=OFF", "-DBUILD_TESTING=OFF", "-DVEHICLE_INSTALL_DESIGN_STUDY=ON",
                   "-DVEHICLE_ENABLE_DESIGN_STUDY_TESTS=OFF", "-DCMAKE_DISABLE_FIND_PACKAGE_Python3=TRUE"]
        for variable in ("CMAKE_CXX_COMPILER", "CMAKE_MAKE_PROGRAM"):
            if os.environ.get("VEHICLE_STUDY_" + variable):
                command.append("-D" + variable + "=" + os.environ["VEHICLE_STUDY_" + variable])
        configured = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
        if configured.returncode:
            raise AssertionError(configured.stdout + configured.stderr)
        installed = subprocess.run([command[0], "--install", str(cls.build), "--prefix", str(cls.prefix), "--component", "design_study"],
                                   capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
        if installed.returncode:
            raise AssertionError(installed.stdout + installed.stderr)

    def invoke(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-m", "tools.design_study", *arguments], cwd=self.work, env=self.environment,
                              capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)

    def test_installed_modules_resolve_outside_source_without_source_pythonpath(self) -> None:
        result = self.invoke("validate", "--input", str(self.prefix / "share/vehicle/tools/design_study/examples/workflow-ice.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["case_count"], 6)
        modules = [path.stem for path in (ROOT / "tools/design_study").glob("*.py")]
        probe = ("import importlib.util,json; modules=" + repr(modules) + ";"
                 "print(json.dumps({name:importlib.util.find_spec('tools.design_study'+('' if name=='__init__' else '.'+name)).origin for name in modules}))")
        origin = subprocess.run([sys.executable, "-c", probe], cwd=self.work, env=self.environment,
                                capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
        self.assertEqual(origin.returncode, 0, origin.stderr)
        origins = json.loads(origin.stdout)
        self.assertIn("bundle", origins)
        for path in origins.values():
            self.assertTrue(Path(path).resolve().is_relative_to(self.prefix.resolve()), path)

    def test_two_explicit_workflows_plan_required_targets_objectives_and_sensitivities(self) -> None:
        for name, powertrain in (("workflow-ice", "combustion"), ("workflow-ev", "electric")):
            path = self.prefix / "share/vehicle/tools/design_study/examples" / (name + ".json")
            result = self.invoke("plan", "--input", str(path))
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual((plan["powertrain"], len(plan["cases"]), plan["estimated_invocations"]), (powertrain, 6, 12))
            definition = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(any(target["required"] for target in definition["targets"]))
            self.assertEqual(definition["objectives"], [{"metric": "final_speed_mps", "direction": "maximize"}])
            self.assertEqual(definition["sensitivities"][0]["id"], "mass_speed")

    def test_installed_component_has_only_expected_files_with_source_hashes(self) -> None:
        source = ROOT / "tools/design_study"
        expected = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in source.glob("*.py")}
        for relative in ("README.md", "DESIGN.md", "examples/legacy-ice.json", "examples/legacy-ev.json",
                         "examples/extended-ice.json", "examples/extended-ev.json", "examples/workflow-ice.json", "examples/workflow-ev.json"):
            expected[relative] = hashlib.sha256((source / relative).read_bytes()).hexdigest()
        installed = self.prefix / "share/vehicle/tools/design_study"
        actual = {path.relative_to(installed).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in installed.rglob("*") if path.is_file()}
        self.assertEqual(actual, expected)

    def test_missing_installed_input_is_explicit_and_does_not_create_output(self) -> None:
        path = self.work / "absent.json"
        result = self.invoke("plan", "--input", str(path))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["error"]["path"], str(path))
        self.assertFalse(path.exists())

    def test_installed_road_load_brief_reads_a_study_outside_source(self) -> None:
        from tests.design_study.test_road_load import create_study

        with tempfile.TemporaryDirectory(prefix="brief-study-", dir=self.work) as temporary:
            study = create_study(Path(temporary))
            result = self.invoke("road-load", "--study", str(study), "--format", "brief")
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            brief = json.loads(result.stdout)
            self.assertEqual(brief["schema"], "longitudinal-road-load-brief-1")
            self.assertEqual((len(brief["comparisons"]), len(brief["case_evidence"])), (4, 12))
            self.assertEqual((brief["index_numerical_reproduction"], brief["replay"]["status"]), ("not_checked", "not_checked"))
            self.assertFalse((study / "replays").exists())

    def test_wrong_external_solver_is_rejected_by_installed_replay(self) -> None:
        fixture = json.loads((ROOT / "tests/design_study/fixtures/native_legacy.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="wrong-solver-", dir=self.work) as temporary:
            study = Path(temporary)
            for relative, contents in fixture["files"].items():
                path = study / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(contents.encode("utf-8"))
            solver = self.work / "vehicle_cli.exe"
            solver.write_bytes(b"not a native solver, must never execute")
            result = self.invoke("replay", "--study", str(study), "--solver", str(solver))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(json.loads(result.stderr)["error"]["path"], "$arguments.--solver")
            self.assertFalse((study / "replays").exists())
