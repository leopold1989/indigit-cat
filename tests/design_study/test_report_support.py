import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest

from tools.design_study.cli import plan_document
from tools.design_study.definition import load_definition
from tools.design_study.planning import make_plan

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class ReportFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-report-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.study = self.unpack("legacy")

    def unpack(self, name: str) -> Path:
        raw = json.loads((FIXTURES / ("native_" + name + ".json")).read_text(encoding="utf-8"))
        study = Path(tempfile.mkdtemp(prefix=name, dir=self.root))
        for relative, content in raw["files"].items():
            path = study / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        return study

    def csv(self) -> Path:
        raw = json.loads((self.study / "execution.json").read_text())
        return self.study / raw["cases"][0]["csv"]

    def synthetic_envelope(self, raw) -> None:
        path = self.study / "definition.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        definition = load_definition(path)
        (self.study / "plan.json").write_text(plan_document(make_plan(definition)), encoding="utf-8")
        for name in ("execution.json", "execution-start.json"):
            path = self.study / name
            record = json.loads(path.read_text())
            record["study_identity"] = definition.study_identity
            path.write_text(json.dumps(record), encoding="utf-8")

    def hashes(self):
        return {path.relative_to(self.study).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in self.study.rglob("*") if path.is_file()}


class ParsedReport(HTMLParser):
    def __init__(self, data: bytes) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[tuple[str, tuple[tuple[str, str | None], ...]]] = []
        self.content: list[str] = []
        self.feed(data.decode("utf-8"))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.append((tag, tuple(attrs)))

    def handle_data(self, data: str) -> None:
        self.content.append(data)

    def attributes(self, tag: str, name: str) -> tuple[str, ...]:
        return tuple(value for element, attrs in self.elements if element == tag
                     for attribute, value in attrs if attribute == name and value is not None)
