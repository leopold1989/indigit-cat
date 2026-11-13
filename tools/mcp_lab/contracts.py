import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import assert_never

from jsonschema import Draft202012Validator, FormatChecker

from .errors import LabError
from .schema_build import PARAMETERS
from .json_types import Json, JsonObject
from .sources import SourceCatalog

SCHEMA_ROOT = Path(__file__).parent / "schemas"
KINDS = ("campaign-1", "scenario-1", "prototype-scenario-1",
         "prototype-study-scenario-1", "challenge-1", "assessment-1", "record-1")


@dataclass(frozen=True, slots=True)
class Document:
    kind: str
    canonical: bytes
    raw_sha256: str
    catalog_sha256: str | None = None

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical).hexdigest()

    def data(self) -> JsonObject:
        return json.loads(self.canonical)


def _pairs(pairs: list[tuple[str, Json]]) -> JsonObject:
    result = {}
    for key, value in pairs:
        if key in result:
            raise LabError("schema_invalid", f"duplicate key: {key}")
        result[key] = value
    return result


def _constant(value: str) -> None:
    raise LabError("schema_invalid", f"nonfinite number: {value}")


def _normalize(value: Json) -> Json:
    match value:
        case float():
            if not math.isfinite(value):
                raise LabError("schema_invalid", "nonfinite number")
            return 0 if value == 0 else value
        case list():
            return [_normalize(item) for item in value]
        case dict():
            return {key: _normalize(item) for key, item in value.items()}
        case None | bool() | int() | str():
            return value
        case unexpected:
            assert_never(unexpected)


def canonical(value: Json) -> bytes:
    return (json.dumps(_normalize(value), sort_keys=True, ensure_ascii=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def decode(raw: bytes, *, max_bytes: int = 262144) -> Json:
    if len(raw) > max_bytes or raw.startswith(b"\xef\xbb\xbf"):
        raise LabError("schema_invalid", "JSON exceeds configured byte limit or contains BOM")
    try:
        return _normalize(json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_pairs,
                                     parse_constant=_constant))
    except (UnicodeError, ValueError, RecursionError) as error:
        raise LabError("schema_invalid", str(error)) from error


def completion_steps(duration: float, step: float) -> int:
    count = math.ceil(duration / step)
    while count > 1 and (count - 1) * step >= duration:
        count -= 1
    while count * step < duration:
        count += 1
    return count


def _parameters(data: JsonObject, sources: list, *, snapshot: bool = False, catalog: SourceCatalog | None = None, input_hash: str | None = None) -> None:
    mode = data["modelMode"]
    power = data["powertrain"]
    dynamic = mode == "dynamic"
    if dynamic and power != "combustion":
        raise LabError("domain_invalid", "dynamic requires combustion")
    identity = "des004-synthetic-only" if dynamic else "assumed-demo-only"
    if data["applicableIdentity"] != identity:
        raise LabError("domain_invalid", "template identity mismatch")
    if "templateId" in data:
        expected = {"d1", "d2"} if dynamic else {f"{mode}-{power}"}
        if data["templateId"] not in expected:
            raise LabError("domain_invalid", "template/mode mismatch")
    params = data["parameterSnapshot" if snapshot else "parameters"]
    allowed = {"durationS", "stepS"} if dynamic else set(PARAMETERS) - (
        {"airDensityKgM3"} if mode == "extended" else {"ambientTemperatureK", "accessoryPowerW"})
    if set(params) != allowed:
        raise LabError("domain_invalid", f"required/unsupported parameters: {sorted(set(params) ^ allowed)}")
    source_ids = {item["sourceId"] for item in sources}
    if len(source_ids) != len(sources):
        raise LabError("schema_invalid", "duplicate sourceId")
    for name, param in params.items():
        unit, lo, hi, _ = PARAMETERS[name]
        if dynamic:
            lo, hi = (.001, .15) if name == "durationS" else (.0005, .001)
        if param["unit"] != unit:
            raise LabError("domain_invalid", f"non-SI or wrong unit: {name}")
        if not set(param["sourceBasis"]) <= source_ids:
            raise LabError("schema_invalid", f"unknown source reference: {name}")
        if param["provenance"] != "assumed" and catalog is None:
            raise LabError("schema_invalid", f"verified local source catalog required: {name}")
        value = param["value"]
        if value is None:
            if not param["missingReason"] or param["range"] is not None or param["sensitivity"]["levels"]:
                raise LabError("schema_invalid", f"missing value metadata inconsistent: {name}")
            continue
        if param["missingReason"] is not None:
            raise LabError("schema_invalid", f"value with missingReason: {name}")
        bounds = param["range"]
        levels = param["sensitivity"]["levels"]
        if bounds is None or not lo <= bounds[0] <= value <= bounds[1] <= hi:
            raise LabError("domain_invalid", f"value/range outside domain: {name}")
        if not levels or any(not bounds[0] <= level <= bounds[1] for level in levels):
            raise LabError("domain_invalid", f"sensitivity outside range: {name}")
        if param["sensitivity"]["method"] == "fixed" and (bounds != [value, value] or levels != [value]):
            raise LabError("schema_invalid", f"fixed parameter inconsistent: {name}")
    duration, step = params["durationS"]["value"], params["stepS"]["value"]
    if duration is not None and step is not None:
        if duration < step or completion_steps(duration, step) > 120000:
            raise LabError("domain_invalid", "duration/step or output count exceeds domain")
    if catalog is not None:
        catalog.verify(data, snapshot=snapshot, input_hash=input_hash)


def require_runnable(document: Document) -> None:
    data = document.data()
    if any(p["value"] is None for p in data["parameters"].values()):
        raise LabError("domain_invalid", "required run input is missing")


def _utc_time(value: str) -> tuple[datetime, Decimal]:
    parts = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?Z", value, flags=re.ASCII)
    if parts is None:
        raise LabError("schema_invalid", "record timestamp must be UTC RFC3339 with Z")
    try:
        whole = datetime.strptime(parts[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
    except ValueError as error:
        raise LabError("schema_invalid", f"invalid record timestamp: {value}") from error
    return whole, Decimal("0." + (parts[2] or "0"))


def parse(raw: bytes, kind: str, *, catalog: SourceCatalog | None = None, input_hash: str | None = None, max_bytes: int = 262144) -> Document:
    if kind not in KINDS:
        raise LabError("version_unsupported", kind)
    if kind == "prototype-scenario-1":
        from .prototype_backend import parse_scenario
        parsed = parse_scenario(raw)
        return Document(kind, parsed.canonical, parsed.raw_sha256)
    if kind == "prototype-study-scenario-1":
        from .prototype_study import parse_scenario
        parsed = parse_scenario(raw)
        return Document(kind, parsed.canonical, parsed.raw_sha256)
    data = decode(raw, max_bytes=max_bytes)
    schema = json.loads((SCHEMA_ROOT / f"{kind}.json").read_bytes())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(data), key=lambda e: str(list(e.path)))
    if errors:
        code = "policy_missing" if kind == "campaign-1" and isinstance(data, dict) and "budgetPolicy" not in data else "schema_invalid"
        raise LabError(code, f"{list(errors[0].path)}: {errors[0].message}")
    if kind == "scenario-1":
        _parameters(data, data["sourceBasis"], catalog=catalog)
    if kind == "challenge-1":
        for item in data["challenges"]:
            if item['modelMode'] == 'dynamic' and 'templateId' not in item:
                raise LabError('domain_invalid', 'dynamic challenge requires frozen templateId d1 or d2')
            _parameters(item | {"sourceBasis": data["sourceBasis"]}, data["sourceBasis"], catalog=catalog)
    if kind == "record-1":
        _parameters(data, data["sourceBasis"], snapshot=True, catalog=catalog, input_hash=input_hash)
        if _utc_time(data["finishedAt"]) < _utc_time(data["startedAt"]):
            raise LabError("schema_invalid", "record timestamps reversed")
        if data["executionStatus"] == "succeeded" and (data["recordingStatus"] != "complete" or data["error"] is not None):
            raise LabError("schema_invalid", "success requires complete recording without error")
    if kind == "campaign-1":
        if data["models"]["A"]["family"] != "GLM" or data["models"]["B"]["family"] != "DeepSeek":
            raise LabError("schema_invalid", "role model families mismatch")
    return Document(kind, canonical(data), hashlib.sha256(raw).hexdigest(), catalog.sha256 if catalog else None)
