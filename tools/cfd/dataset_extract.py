"""Bounded offline input admission for REQ-031; no scientific validation.

Only the versioned registry beside this module supplies trusted identities.
No data is executed, fetched, or converted into a vehicle load here.
"""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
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
COEFFICIENT_HEADERS = {
    "ahmedml": ("cd", "cl"),
    "drivaerml": ("Cd", "Cl", "Clf", "Clr", "Cs"),
    "lboro": (
        "PIV Plane", "Freestream Velocity (m/s)", "Air Temperature (K)",
        "Ambient Pressure (Pa)", "Air Density (kg/m^3)", "Yaw Angles (degrees)",
        "Drag Force (N)", "Lift Force (N)", "Side Force (N)",
        "Pitching Moment (Nm)", "Yawing Moment (Nm)", "Rolling Moment (Nm)",
        "Frontal Area (m^2)", "Wheelbase Length (m)", "Drag Coefficient",
        "Lift Coefficient", "Side Force Coefficient", "Pitch Coefficient",
        "Yaw Coefficient", "Roll Coefficient",
    ),
}
REFERENCE_HEADERS = ("lRef", "aRef", "forcesCoR", "lRefRef", "aRefRef", "forcesCoRRef")
VECTOR_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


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


def _binding_identity(value: dict[str, object]) -> tuple:
    """Compare validated hashes by value without modifying source declarations."""
    return tuple(value[field].lower() if field in ("coefficients_sha256", "reference_sha256")
                 and value[field] is not None else value[field] for field in IDENTITY_FIELDS)


def verify_source_binding(metadata: dict[str, object], coefficients: bytes,
                          reference: bytes | None, registry: dict[str, object]) -> None:
    """Bind the exact consumed bytes and all eight registered identity fields."""
    _validate_metadata(metadata, metadata.get("dataset"))
    _validate_registry(registry)
    if hashlib.sha256(coefficients).hexdigest() != metadata["coefficients_sha256"].lower():
        raise ExtractionError("coefficients_sha256 does not match consumed bytes")
    if metadata["dataset"] == "drivaerml":
        if reference is None or hashlib.sha256(reference).hexdigest() != metadata["reference_sha256"].lower():
            raise ExtractionError("reference_sha256 does not match consumed bytes")
    elif reference is not None:
        raise ExtractionError("reference is forbidden for this dataset")
    identity = _binding_identity(metadata)
    if not any(_binding_identity(source) == identity for source in registry["sources"]):
        raise ExtractionError("source identity does not match pinned registry")


def _one_row(raw: bytes, headers: tuple[str, ...], label: str) -> dict[str, str]:
    rows = read_csv_rows(raw, headers)
    if len(rows) != 1:
        raise ExtractionError(f"{label} requires exactly one data row")
    return rows[0]


def _reference_vector(cell: str, field: str) -> list[float]:
    text = cell.strip()
    if not text.startswith("(") or not text.endswith(")"):
        raise ExtractionError(f"reference row 1 field {field} requires (x y z)")
    parts = text[1:-1].split()
    if len(parts) != 3 or any(VECTOR_NUMBER.fullmatch(part) is None for part in parts):
        raise ExtractionError(f"reference row 1 field {field} requires three numeric components")
    vector = [float(part) for part in parts]
    if not all(math.isfinite(value) for value in vector):
        raise ExtractionError(f"reference row 1 field {field} requires finite components")
    return vector


def parse_reference(raw: bytes) -> dict[str, object]:
    """Retain both DrivAerML reference groups without normalization or CG conversion."""
    row = _one_row(raw, REFERENCE_HEADERS, "reference CSV")
    result = {}
    for field, cell in row.items():
        if field in ("forcesCoR", "forcesCoRRef"):
            result[field] = _reference_vector(cell, field)
        else:
            value = float(cell)  # read_csv_rows already rejected non-finite numbers.
            if value <= 0:
                raise ExtractionError(f"reference row 1 field {field} must be positive")
            result[field] = value
    return result


def _missing_fields(dataset: str, source: dict[str, object]) -> list[dict[str, str]]:
    """Stable semantic paths describe unavailable or unverified facts, never defaults."""
    missing = {
        "center_of_gravity": "Project CG in the source frame is missing; no moment translation is permitted.",
        "conditions.full_configuration": "Complete, verified geometry and operating conditions are missing.",
        "conditions.ride_height": "Verified ride height for a vehicle condition grid is missing.",
        "conditions.pitch": "Verified pitch for a vehicle condition grid is missing.",
        "conditions.roll": "Verified roll for a vehicle condition grid is missing.",
        "source_load_directions": "Source load signs and axes have not been verified against the body convention.",
        "source_reference_point.body_transform": "The source reference point to body/CG transform is unverified.",
        "reference_quantities.verified_definition": "Reference quantities and normalization semantics remain unverified.",
        "statistics.averaging_interval": "The consumed CSV does not provide a verified load averaging interval.",
        "statistics.standard_error": "The consumed CSV does not provide load standard errors.",
    }
    for field in ("configuration_id", "source_frame_description", "source_frame_reference"):
        if source[field] is None:
            missing[f"source.{field}"] = "Missing source declaration; no value has been inferred."
    if source["configuration_id"] is not None:
        missing["source.configuration_id_verified"] = "The configuration identifier is a user declaration, not verified identity."
    if dataset != "lboro":
        for component in ("roll_moment", "pitch_moment", "yaw_moment"):
            missing[f"direct_loads.{component}"] = "No direct moment column is present; lift coefficients cannot restore it."
        for field in ("freestream_velocity", "air_density", "yaw"):
            missing[f"conditions.{field}"] = "This coefficient CSV does not supply the complete operating condition."
        missing["normalization.force_scale"] = "No verified dimensional force scale is available; coefficients remain unchanged."
    if dataset == "ahmedml":
        missing["direct_loads.side_force"] = "Neither a side-force coefficient nor a direct side force is present."
        missing["reference_values"] = "No reference CSV is accepted for AhmedML; reference area/length are missing."
    return [{"field": field, "reason": missing[field]} for field in sorted(missing)]


def extract(dataset: str, coefficients: Path, metadata: Path,
            reference: Path | None = None) -> dict[str, object]:
    """Build an unvalidated sample in memory from the exact pinned input bytes.

    Only explicit local paths are read. No output, network, normalization,
    coordinate transform, moment reconstruction, or map construction occurs.
    """
    if not isinstance(dataset, str) or dataset not in DATASETS:
        raise ExtractionError("dataset is unsupported")
    if (dataset == "drivaerml") != (reference is not None):
        raise ExtractionError("reference is required only for drivaerml and forbidden otherwise")
    metadata_raw = read_bounded(metadata, METADATA_LIMIT)
    source = load_source_metadata(metadata_raw, dataset)
    coefficients_raw = read_bounded(coefficients, CSV_LIMIT)
    reference_raw = read_bounded(reference, CSV_LIMIT) if reference is not None else None
    registry, registry_hash = load_registry()
    verify_source_binding(source, coefficients_raw, reference_raw, registry)
    headers = COEFFICIENT_HEADERS[dataset]
    if dataset == "lboro":
        rows = read_csv_rows(coefficients_raw, headers)
    else:
        rows = [_one_row(coefficients_raw, headers, f"{dataset} coefficient CSV")]
    observations = [
        {"row_id": index, "values": {field: cell if field == "PIV Plane" else float(cell)
                                     for field, cell in row.items()}}
        for index, row in enumerate(rows)
    ]
    return {
        "schema": "cfd-sample-1",
        "source": source,
        "input_hashes": {
            "coefficients": hashlib.sha256(coefficients_raw).hexdigest(),
            "reference": hashlib.sha256(reference_raw).hexdigest() if reference_raw is not None else None,
            "metadata": hashlib.sha256(metadata_raw).hexdigest(),
            "registry": registry_hash,
        },
        "metadata_assurance": {"identity": "pinned_registry_match", "semantic_fields": "declared_unverified"},
        "observations": observations,
        "reference_values": parse_reference(reference_raw) if reference_raw is not None else None,
        "missing": _missing_fields(dataset, source),
        "canonical_body_wrench": None,
        "map_eligible": False,
        "map_blockers": ["conversion_not_implemented", "not_a_same_geometry_condition_grid"],
        "scientificState": "unvalidated",
    }


def _write_exclusive(path: Path, raw: bytes) -> None:
    with path.open("xb") as stream:
        if stream.write(raw) != len(raw):
            raise OSError(f"short write of {path.name}")


def write_package_exclusive(package: dict[str, object], output_dir: Path) -> None:
    """Seal only a newly owned directory; failed artifacts remain for diagnosis.

    COMPLETE becomes visible only after both files have closed and their bytes
    have been checked. This is a software seal, not scientific acceptance or a
    power-loss durability guarantee.
    """
    try:
        raw = (json.dumps(package, ensure_ascii=False, sort_keys=True, indent=2,
                          allow_nan=False) + "\n").encode("utf-8")
    except UnicodeEncodeError as error:
        raise ExtractionError("source declarations must be encodable as UTF-8") from error
    output_dir.mkdir()  # Atomic exclusive ownership; never touch a preexisting path.
    try:
        temporary = output_dir / "sample.json.tmp"
        sample = output_dir / "sample.json"
        _write_exclusive(temporary, raw)
        temporary.rename(sample)
        consumed = sample.read_bytes()
        if consumed != raw:
            raise OSError("sample.json readback does not match serialized bytes")
        marker = hashlib.sha256(consumed).hexdigest().encode("ascii") + b"\n"
        temporary_marker = output_dir / "COMPLETE.tmp"
        _write_exclusive(temporary_marker, marker)
        if temporary_marker.read_bytes() != marker:
            raise OSError("COMPLETE readback does not match sample.json hash")
        temporary_marker.rename(output_dir / "COMPLETE")
    except OSError as error:
        # Only our new directory is in scope. A diagnostic failure must not
        # replace the original I/O error or create any completion marker.
        try:
            (output_dir / "FAILED.txt").write_text(str(error) + "\n", encoding="utf-8", newline="\n")
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract a pinned local CFD/wind-tunnel sample; no scientific validation.",
        allow_abbrev=False,
    )
    parser.add_argument("--dataset", required=True, choices=tuple(DATASETS))
    parser.add_argument("--coefficients", required=True, type=Path)
    parser.add_argument("--reference", type=Path, help="required only for drivaerml; forbidden otherwise")
    parser.add_argument("--metadata", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path, help="new directory; existing paths are refused")
    arguments = parser.parse_args(argv)
    try:
        package = extract(arguments.dataset, arguments.coefficients, arguments.metadata, arguments.reference)
        write_package_exclusive(package, arguments.output_dir)
    except ExtractionError as error:
        print(f"input/configuration error: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"I/O/sealing error: {error}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
