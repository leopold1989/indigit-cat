"""Bounded offline input admission for REQ-031; no scientific validation.

Only the versioned registry beside this module supplies trusted identities.
No data is executed, fetched, or converted into a vehicle load here.
"""

import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit


METADATA_LIMIT = 64 * 1024
REGISTRY_LIMIT = 64 * 1024
CSV_LIMIT = 1024 * 1024
LINE_LIMIT = 16 * 1024
ROW_LIMIT = 10_000
COLUMN_LIMIT = 64
IDENTITY_FIELDS = (
    "dataset", "revision", "case_id", "normalization", "coefficients_sha256",
    "reference_sha256", "license_id", "source_url",
)
METADATA_FIELDS = frozenset(IDENTITY_FIELDS) | {
    "schema", "configuration_id", "provenance", "source_frame_description",
    "source_frame_reference",
}
DATASETS = {
    "ahmedml": ("estimated", "CC-BY-SA-4.0", {"constant-area", "variable-area"}),
    "drivaerml": ("estimated", "CC-BY-SA-4.0", {"variable-reference", "constant-reference"}),
    "lboro": ("measured", "CC-BY-NC-4.0", {"published-force-and-coefficients"}),
}
# The corresponding adapters own the semantics of these three source fields.
SEMANTIC_TEXT_COLUMNS = frozenset({"PIV Plane", "forcesCoR", "forcesCoRRef"})


class ExtractionError(ValueError):
    """Invalid or inadmissible input; never a scientific acceptance result."""


def read_bounded(path: Path, limit: int) -> bytes:
    """Read at most limit + 1 bytes, refusing an oversized input."""
    if type(limit) is not int or limit < 0:
        raise ExtractionError("input limit must be a nonnegative integer")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ExtractionError("input exceeds byte limit")
    return raw


def _decode(raw: bytes, limit: int, label: str) -> str:
    if len(raw) > limit:
        raise ExtractionError(f"{label} exceeds byte limit")
    if b"\x00" in raw:
        raise ExtractionError(f"{label} contains NUL")
    try:
        value = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ExtractionError(f"{label} is not UTF-8") from error
    if not value.strip():
        raise ExtractionError(f"{label} is empty")
    return value


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ExtractionError(f"duplicate JSON field {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ExtractionError("JSON contains a nonstandard numeric constant")


def _load_json(raw: bytes, limit: int, label: str) -> dict[str, object]:
    text = _decode(raw, limit, label)
    try:
        value = json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except ExtractionError:
        raise
    except (ValueError, RecursionError, OverflowError) as error:
        raise ExtractionError(f"{label} is invalid JSON") from error
    if not isinstance(value, dict):
        raise ExtractionError(f"{label} must be a JSON object")
    return value


def _fields(value: dict[str, object], expected, label: str) -> None:
    missing = set(expected) - value.keys()
    unknown = value.keys() - set(expected)
    if missing:
        raise ExtractionError(f"{label} missing field {sorted(missing)[0]}")
    if unknown:
        raise ExtractionError(f"{label} unknown field {sorted(unknown)[0]}")


def _nonempty(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ExtractionError(f"{field} must be a nonempty string")


def _https(value: object, field: str) -> None:
    _nonempty(value, field)
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme == "https" and bool(parsed.hostname) and not any(c.isspace() for c in value)
    except ValueError:
        valid = False
    if not valid:
        raise ExtractionError(f"{field} must be an https URL")


def _hash(value: object, field: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise ExtractionError(f"{field} must be a 64-digit hexadecimal SHA256")


def _identity(value: dict[str, object]) -> None:
    dataset = value["dataset"]
    if not isinstance(dataset, str) or dataset not in DATASETS:
        raise ExtractionError("dataset is unsupported")
    _, license_id, normalizations = DATASETS[dataset]
    for field in ("revision", "case_id"):
        _nonempty(value[field], field)
    if value["license_id"] != license_id:
        raise ExtractionError("license_id does not match dataset")
    if not isinstance(value["normalization"], str) or value["normalization"] not in normalizations:
        raise ExtractionError("normalization does not match dataset")
    _https(value["source_url"], "source_url")
    _hash(value["coefficients_sha256"], "coefficients_sha256")
    if dataset == "drivaerml":
        _hash(value["reference_sha256"], "reference_sha256")
    elif value["reference_sha256"] is not None:
        raise ExtractionError("reference_sha256 must be null for this dataset")


def _validate_metadata(value: dict[str, object], dataset: str) -> None:
    _fields(value, METADATA_FIELDS, "metadata")
    if value["schema"] != "cfd-source-1":
        raise ExtractionError("schema must be cfd-source-1")
    if not isinstance(dataset, str) or dataset not in DATASETS or value["dataset"] != dataset:
        raise ExtractionError("dataset does not match requested dataset")
    _identity(value)
    if value["provenance"] != DATASETS[dataset][0]:
        raise ExtractionError("provenance does not match dataset")
    if value["configuration_id"] is not None:
        _nonempty(value["configuration_id"], "configuration_id")
    description, reference = value["source_frame_description"], value["source_frame_reference"]
    if (description is None) != (reference is None):
        raise ExtractionError("source_frame_description and source_frame_reference must both be set or null")
    if description is not None:
        _nonempty(description, "source_frame_description")
        _https(reference, "source_frame_reference")


def load_source_metadata(raw: bytes, dataset: str) -> dict[str, object]:
    value = _load_json(raw, METADATA_LIMIT, "metadata")
    _validate_metadata(value, dataset)
    return value


def read_csv_rows(raw: bytes, expected_headers: tuple[str, ...]) -> list[dict[str, str]]:
    """Parse bounded CSV, retaining cell text for dataset-specific adapters."""
    text = _decode(raw, CSV_LIMIT, "CSV")
    if not 1 <= len(expected_headers) <= COLUMN_LIMIT:
        raise ExtractionError("CSV expected header column limit exceeded")
    rows = []
    headers = None
    # Parse each physical line alone: quoted embedded CR/LF can never span rows.
    for line_number, line in enumerate(io.StringIO(text, newline=""), 1):
        line_bytes = len(line.encode("utf-8"))
        if line_number == 1 and raw.startswith(b"\xef\xbb\xbf"):
            line_bytes += 3  # utf-8-sig removed these original first-line bytes.
        if line_bytes > LINE_LIMIT:
            raise ExtractionError(f"CSV line {line_number} exceeds byte limit")
        try:
            cells = next(csv.reader([line], strict=True))
        except (csv.Error, StopIteration) as error:
            raise ExtractionError(f"CSV line {line_number} malformed or multiline cell") from error
        if headers is None:
            headers = tuple(cell.strip() for cell in cells)
            if len(set(headers)) != len(headers):
                raise ExtractionError("CSV header has duplicate fields")
            if headers != expected_headers:
                raise ExtractionError("CSV header fields do not match expected headers")
            continue
        if len(rows) >= ROW_LIMIT:
            raise ExtractionError(f"CSV row {line_number} exceeds row limit")
        if len(cells) != len(headers):
            raise ExtractionError(f"CSV row {line_number} has incorrect column count")
        for field, cell in zip(headers, cells):
            if not cell.strip() or "\r" in cell or "\n" in cell:
                raise ExtractionError(f"CSV row {line_number} field {field} is empty or multiline")
            if field not in SEMANTIC_TEXT_COLUMNS:
                try:
                    finite = math.isfinite(float(cell))
                except ValueError:
                    finite = False
                if not finite:
                    raise ExtractionError(f"CSV row {line_number} field {field} must be finite numeric")
        rows.append(dict(zip(headers, cells)))
    if not rows:
        raise ExtractionError("CSV has no data rows")
    return rows


def _validate_registry(value: dict[str, object]) -> None:
    _fields(value, {"schema", "sources"}, "registry")
    if value["schema"] != "cfd-source-registry-1":
        raise ExtractionError("registry schema must be cfd-source-registry-1")
    sources = value["sources"]
    if not isinstance(sources, list) or len(sources) != 7:
        raise ExtractionError("registry sources must contain exactly seven entries")
    seen = set()
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise ExtractionError(f"registry sources entry {index} must be an object")
        _fields(source, IDENTITY_FIELDS, f"registry sources entry {index}")
        _identity(source)
        identity = tuple(source[field] for field in IDENTITY_FIELDS)
        if identity in seen:
            raise ExtractionError(f"registry sources entry {index} has duplicate identity")
        seen.add(identity)


def load_registry() -> tuple[dict[str, object], str]:
    raw = read_bounded(Path(__file__).with_name("dataset_registry.json"), REGISTRY_LIMIT)
    registry = _load_json(raw, REGISTRY_LIMIT, "registry")
    _validate_registry(registry)
    return registry, hashlib.sha256(raw).hexdigest()


def verify_source_binding(metadata: dict[str, object], coefficients: bytes,
                          reference: bytes | None, registry: dict[str, object]) -> None:
    """Bind the exact consumed bytes and all eight registered identity fields."""
    _validate_metadata(metadata, metadata.get("dataset"))
    _validate_registry(registry)
    if hashlib.sha256(coefficients).hexdigest() != metadata["coefficients_sha256"]:
        raise ExtractionError("coefficients_sha256 does not match consumed bytes")
    if metadata["dataset"] == "drivaerml":
        if reference is None or hashlib.sha256(reference).hexdigest() != metadata["reference_sha256"]:
            raise ExtractionError("reference_sha256 does not match consumed bytes")
    elif reference is not None:
        raise ExtractionError("reference is forbidden for this dataset")
    identity = tuple(metadata[field] for field in IDENTITY_FIELDS)
    if not any(tuple(source[field] for field in IDENTITY_FIELDS) == identity for source in registry["sources"]):
        raise ExtractionError("source identity does not match pinned registry")
