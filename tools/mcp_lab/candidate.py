import subprocess
from dataclasses import dataclass
from pathlib import Path

from .contracts import canonical
from .errors import LabError
from .files import sha256
from .json_types import JsonObject

ROOT = Path(__file__).resolve().parents[2]
CLI_SHA256 = "d6c10daf971fbf299936e7c6b9b6b24de34c7fddb3ee99e22f7964957e2ac745"


@dataclass(frozen=True, slots=True)
class Candidate:
    identity: bytes
    digest: str
    cli: Path

    @classmethod
    def capture(cls):
        import hashlib
        cli = ROOT / "build/vehicle_cli.exe"
        if sha256(cli) != CLI_SHA256:
            raise LabError("dependency_missing", "new-build vehicle_cli hash differs from approved REQ-029 build")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout.decode().strip()
        dirty = subprocess.run(["git", "diff", "--binary", "--", "src", "include", "adapters", "CMakeLists.txt"],
                               cwd=ROOT, capture_output=True, check=True).stdout
        paths = [p for folder in ("tools/mcp_lab", "src", "include") for p in (ROOT / folder).rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts]
        paths += [ROOT / "tests/data/dynamic-d1.json", ROOT / "tests/data/dynamic-d2.json"]
        paths += [ROOT / "docs/design/DES-022.md", ROOT / "docs/design/DES-024.md", ROOT / "docs/ACCEPTANCE_CONDITIONS.md"]
        data = {"head": head, "nativeBinarySha256": CLI_SHA256, "buildEvidence": "REV-033 bootstrap-build/20261020-114753",
                "cppDirtyDiffSha256": hashlib.sha256(dirty).hexdigest(), "python": "3.12.6",
                "files": {str(p.relative_to(ROOT)).replace("\\", "/"): sha256(p) for p in sorted(paths)}}
        raw = canonical(data)
        return cls(raw, hashlib.sha256(raw).hexdigest(), cli)

    def check_binary(self) -> None:
        if sha256(self.cli) != CLI_SHA256:
            raise LabError("dependency_missing", "vehicle_cli changed after candidate freeze")

    def freeze_sources(self, folder: Path) -> None:
        import json
        import zipfile
        files = json.loads(self.identity)["files"]
        with zipfile.ZipFile(folder / "candidate-source.zip", "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, digest in files.items():
                path = ROOT / name
                if sha256(path) != digest:
                    raise LabError("identity_mismatch", "candidate input changed while freezing sources")
                archive.write(path, name.replace("\\", "/"))
