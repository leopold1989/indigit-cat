import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .errors import LabError
from .json_types import JsonObject
from .source_schema import catalog_schema
from .schema_build import PARAMETERS
from jsonschema import Draft202012Validator, FormatChecker

if TYPE_CHECKING:
    from .store import Store


@dataclass(frozen=True, slots=True)
class SourceCatalog:
    root: Path
    canonical: bytes
    sha256: str

    @classmethod
    def load(cls, path: Path, expected_sha256: str):
        from .contracts import canonical, decode
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected_sha256:
            raise LabError("artifact_corrupt", "source catalog hash differs from local approval")
        data = decode(raw)
        errors = list(Draft202012Validator(catalog_schema(), format_checker=FormatChecker()).iter_errors(data))
        if errors:
            raise LabError("schema_invalid", "local source catalog: " + errors[0].message)
        required = {"catalogVersion", "catalogRevision", "approvalId", "licenseApprovalId", "approvalRecord", "entries", "importedScenarioHashes"}
        if set(data) != required or data["catalogVersion"] != "local-source-catalog-1":
            raise LabError("schema_invalid", "unsupported local source catalog")
        if not all(isinstance(data[key], str) and data[key].strip() for key in ("approvalId", "licenseApprovalId")):
            raise LabError("schema_invalid", "catalog requires explicit approval and license approval records")
        approval = data["approvalRecord"]
        if not isinstance(approval, dict) or set(approval) != {"relativeName", "sha256"}:
            raise LabError("schema_invalid", "catalog requires a hashed local approval original")
        approval_path = registered_file(path.parent, approval["relativeName"])
        if hashlib.sha256(approval_path.read_bytes()).hexdigest() != approval["sha256"]:
            raise LabError("artifact_corrupt", "approval original hash mismatch")
        record = decode(approval_path.read_bytes())
        if set(record) != {"approvalId", "licenseApprovalId", "catalogRevision", "entriesSha256", "approvedBy", "scope"}:
            raise LabError("schema_invalid", "approval original fields differ")
        if any(record[k] != data[k] for k in ("approvalId", "licenseApprovalId", "catalogRevision")) or not record["approvedBy"] or not record["scope"]:
            raise LabError("auth_forbidden", "approval identity or scope missing/mismatched")
        if record["entriesSha256"] != hashlib.sha256(canonical(data["entries"])).hexdigest():
            raise LabError("artifact_corrupt", "approved entries differ from approval original")
        seen = set()
        for entry in data["entries"]:
            fields = {"source", "rawName", "field", "unit", "range", "value", "method", "evidenceId",
                      "licenseApprovalId", "provenance", "applicableIdentity", "modelMode", "powertrain"}
            if set(entry) != fields or not all(entry[k] for k in ("method", "evidenceId", "licenseApprovalId")):
                raise LabError("schema_invalid", "catalog entry lacks method/evidence/license approval")
            name = entry["rawName"]
            original = registered_file(path.parent, name)
            source = entry["source"]
            if hashlib.sha256(original.read_bytes()).hexdigest() != source["rawSha256"]:
                raise LabError("artifact_corrupt", f"catalog original hash mismatch: {name}")
            identity = (source["sourceId"], entry["field"], entry["provenance"])
            if identity in seen or entry["provenance"] not in {"estimated", "official_spec", "measured", "calibrated"}:
                raise LabError("schema_invalid", "duplicate or unsupported catalog provenance")
            if entry["licenseApprovalId"] != data["licenseApprovalId"]:
                raise LabError("auth_forbidden", "entry license approval differs from administrator record")
            bounds = entry["range"]
            if bounds[0] > entry["value"] or entry["value"] > bounds[1] or entry["unit"] != PARAMETERS[entry["field"]][0]:
                raise LabError("domain_invalid", "catalog field/unit/value/range mismatch")
            seen.add(identity)
        return cls(path.parent, canonical(data), expected_sha256)

    def verify(self, data: JsonObject, *, snapshot: bool, input_hash: str | None = None) -> None:
        from .contracts import canonical, decode
        catalog = decode(self.canonical)
        supplied_sources = {s["sourceId"]: s for s in data["sourceBasis"]}
        parameters = data["parameterSnapshot" if snapshot else "parameters"]
        digest = input_hash or hashlib.sha256(canonical(data)).hexdigest()
        for field, parameter in parameters.items():
            if parameter["provenance"] == "assumed":
                continue
            entries = [e for e in catalog["entries"] if e["field"] == field and e["provenance"] == parameter["provenance"]
                       and e["source"]["sourceId"] in parameter["sourceBasis"]]
            if len(entries) != 1:
                raise LabError("schema_invalid", f"unapproved source/field: {field}")
            entry = entries[0]
            if supplied_sources.get(entry["source"]["sourceId"]) != entry["source"]:
                raise LabError("schema_invalid", "source metadata differs from approved original")
            if any(data[k] != entry[k] for k in ("applicableIdentity", "modelMode", "powertrain")) or parameter["unit"] != entry["unit"]:
                raise LabError("schema_invalid", "catalog unit or identity mismatch")
            bounds = parameter["range"]
            if bounds is None or not entry["range"][0] <= bounds[0] <= bounds[1] <= entry["range"][1]:
                raise LabError("domain_invalid", "parameter range exceeds local approval")
            if parameter["provenance"] != "estimated":
                if digest not in catalog["importedScenarioHashes"] or parameter["value"] != entry["value"]:
                    raise LabError("auth_forbidden", "official/measured/calibrated requires exact locally approved import")


def registered_file(root: Path, name: str) -> Path:
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*", name):
        raise LabError("path_forbidden", "catalog file must be a registered basename")
    original = root / name
    if original.is_symlink() or not original.is_file() or original.resolve().parent != root.resolve():
        raise LabError("path_forbidden", "catalog original escaped its protected directory")
    return original


def approved_catalog(store: "Store") -> SourceCatalog | None:
    from .contracts import decode
    with store.connect() as db:
        row = db.execute("SELECT bodyJson FROM events WHERE type='source_catalog_approved' ORDER BY seq DESC LIMIT 1").fetchone()
    if row is None:
        return None
    receipt = decode(row[0])
    return SourceCatalog.load(store.path.parent / "sources" / "catalog.json", receipt["sha256"])


def approve_catalog(store: "Store", source_path: Path, expected_sha256: str) -> JsonObject:
    from .contracts import canonical, decode
    from .windows_security import protect_directory
    catalog = SourceCatalog.load(source_path, expected_sha256)
    data = decode(catalog.canonical)
    target = store.path.parent / "sources"
    if target.exists():
        raise LabError("idempotency_conflict", "catalog is immutable; new version requires a new campaign")
    with store.connect(transaction=True) as db:
        campaign = db.execute("SELECT * FROM campaigns").fetchone()
        if campaign["status"] != "ready" or db.execute("SELECT 1 FROM jobs").fetchone():
            raise LabError("paused", "approve sources before submitting any job")
        db.execute("UPDATE campaigns SET status='paused',reason='source_catalog_installing' WHERE campaignId=?", (campaign["campaignId"],))
    protect_directory(target)
    for name in {e["rawName"] for e in data["entries"]} | {data["approvalRecord"]["relativeName"]}:
        file = target / name
        if not file.exists():
            with file.open("xb") as stream:
                stream.write((source_path.parent / name).read_bytes())
    with (target / "catalog.json").open("xb") as stream:
        stream.write(source_path.read_bytes())
    receipt = {"sha256": expected_sha256, "catalogVersion": data["catalogVersion"], "approvalId": data["approvalId"],
               "licenseApprovalId": data["licenseApprovalId"], "catalogRevision": data["catalogRevision"],
               "approvalOriginalSha256": data["approvalRecord"]["sha256"]}
    with store.connect(transaction=True) as db:
        store._event(db, campaign["campaignId"], "source_catalog_approved", receipt)
        db.execute("UPDATE campaigns SET status='ready',reason=NULL WHERE campaignId=?", (campaign["campaignId"],))
    return receipt
