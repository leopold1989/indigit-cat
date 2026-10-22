import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from .contracts import completion_steps, decode
from .errors import LabError
from .files import sha256
from .json_types import JsonObject

STRING_COLUMNS = frozenset("run_status fuel_availability fuel_branch fuel_mode fuel_reason coverage diagnostic_code scientific_validation fixed_gear_label mechanical_direction torque_authority fuel_source_ids port_provenance port_source_reference port_units".split())
EMPTY_COLUMNS = frozenset("gear shift_phase boost_fraction engine_K engine_heat_W engine_cooling_W engine_torque_factor gear_index minimum_internal_step_s chemical_energy_J exhaust_energy_J engine_thermal_energy_J".split())
ELECTRIC_EMPTY = frozenset("gear shift_phase boost_fraction engine_K engine_heat_W engine_cooling_W engine_torque_factor".split())


@dataclass(frozen=True, slots=True)
class Recording:
    path: Path
    manifest: JsonObject
    rows: tuple[JsonObject, ...]
    options: JsonObject
    dynamic_config: JsonObject | None


def normalize_key(key: str) -> str:
    aliases = {"road_distance_m": "position_x_m", "position_m": "position_x_m", "speed_m_s": "speed_x_m_s",
               "speed_t_m_s": "speed_x_m_s", "acceleration_m_s2": "acceleration_x_m_s2",
               "acceleration_t_m_s2": "acceleration_x_m_s2", "gravity_world_z_N": "gravity_z_N",
               "relative_air_t_m_s": "relative_air_m_s"}
    return aliases.get(key, key.replace("_t_N", "_x_N").replace("_n_N", "_z_N"))


def read_recording(path: Path, scenario: JsonObject) -> Recording:
    manifest_path = path.with_name(path.name + ".manifest.json")
    manifest = decode(manifest_path.read_bytes())
    mode = scenario["modelMode"]
    if manifest["manifest_schema"] not in {"vehicle-experiment-manifest-1", "vehicle-experiment-manifest-3"}:
        raise LabError("artifact_corrupt", "unsupported native manifest")
    if manifest["model"] != mode or manifest["execution_status"] != "completed" or not manifest["replayable"]:
        raise LabError("recording_failed", "native manifest is partial or mismatched")
    if manifest["scientific_validation"] != "unvalidated" or manifest["csv_file"] != path.name:
        raise LabError("artifact_corrupt", "native manifest identity differs")
    if manifest["csv_bytes"] != path.stat().st_size or manifest["csv_sha256"] != sha256(path):
        raise LabError("artifact_corrupt", "CSV byte/hash mismatch")
    params = {k: p["value"] for k, p in scenario["parameters"].items()}
    grade = params.get("roadGrade", 0) != 0
    contracts = decode(Path(__file__).with_name("csv-layouts.json").read_bytes())
    identity = contracts["identities"][mode + ("-grade" if grade else "")]
    if manifest.get("model_version") != identity["model_version"]:
        raise LabError("version_unsupported", f"UnsupportedModelVersion: model={mode} received={manifest.get('model_version')} supported={identity['model_version']}")
    for field, supported in identity.items():
        if manifest.get(field) != supported:
            raise LabError("artifact_corrupt", f"MixedIdentityContract: {field} received={manifest.get(field)} supported={supported}")
    expected = contracts["layouts"][mode]
    if grade:
        replace = {"position_x_m": "road_distance_m", "speed_x_m_s": "speed_t_m_s", "acceleration_x_m_s2": "acceleration_t_m_s2",
                   "relative_air_m_s": "relative_air_t_m_s", "gravity_z_N": "gravity_world_z_N"}
        expected = [replace.get(k, k.replace("_x_N", "_t_N").replace("_z_N", "_n_N")) for k in expected]
        expected += (["grade", "road_angle_rad", "world_x_m", "world_z_m", "gravity_t_N", "potential_J", "domain_reaction_N"]
                     if mode == "legacy" else ["grade", "road_angle_rad", "world_z_m", "gravity_t_N", "potential_J"])
    rows = []
    with path.open(encoding="utf-8", newline="") as stream:
        preamble = stream.readline().rstrip("\r\n")
        if mode == "dynamic":
            if not preamble.startswith("# descriptor="):
                raise LabError("artifact_corrupt", "MixedIdentityContract: missing dynamic descriptor")
            descriptor = decode(preamble.removeprefix("# descriptor=").encode("utf-8"))
            for field in identity:
                if field != "manifest_schema" and descriptor.get(field) != manifest.get(field):
                    raise LabError("artifact_corrupt", f"MixedIdentityContract: descriptor {field}")
        elif preamble != f"# schema={identity['csv_schema']}; model={identity['model_version']}; validation=unvalidated":
            raise LabError("artifact_corrupt", "MixedIdentityContract: CSV schema/model preamble")
        reader = csv.DictReader(line for line in stream if not line.startswith("#"))
        if reader.fieldnames != expected:
            raise LabError("artifact_corrupt", "CSV schema header differs from frozen native layout")
        for raw in reader:
            row = {}
            for key, value in raw.items():
                if key is None or value is None:
                    raise LabError("artifact_corrupt", "CSV row has wrong field count")
                if mode == "extended" and key in ELECTRIC_EMPTY:
                    if (scenario["powertrain"] == "electric") != (value == ""):
                        raise LabError("artifact_corrupt", "engine field availability differs from frozen powertrain")
                if mode == "dynamic" and key in {"chemical_energy_J", "exhaust_energy_J", "engine_thermal_energy_J"} and value != "":
                    raise LabError("artifact_corrupt", "mechanical-only template cannot report missing chemical/engine energy as zero")
                if key in STRING_COLUMNS:
                    row[normalize_key(key)] = value
                elif value == "" and key in EMPTY_COLUMNS:
                    row[normalize_key(key)] = None
                else:
                    try:
                        number = float(value)
                    except ValueError as error:
                        raise LabError("artifact_corrupt", f"invalid required numeric field: {key}") from error
                    if not math.isfinite(number):
                        raise LabError("artifact_corrupt", f"nonfinite field: {key}")
                    row[normalize_key(key)] = number
            rows.append(row)
    duration, step = params["durationS"], params["stepS"]
    count = completion_steps(duration, step)
    if len(rows) != count + 1 or not rows or rows[0]["time_s"] != 0:
        raise LabError("recording_failed", "CSV public sample count/t0 mismatch")
    rounding_bound = 8 * count * sys.float_info.epsilon * max(1, duration)
    for index, row in enumerate(rows):
        if abs(row["time_s"] - min(index * step, duration)) > rounding_bound or (index and row["time_s"] <= rows[index - 1]["time_s"]):
            raise LabError("recording_failed", "CSV time axis differs from public grid")
    options = dict(manifest["options"])
    config = None
    if mode == "dynamic":
        config_path = path.parent / "input.json"
        if manifest["recording_status"] != "complete" or manifest["csv_rows"] != len(rows):
            raise LabError("recording_failed", "dynamic recording incomplete")
        if Path(manifest["dynamic_config_path"]).resolve() != config_path.resolve() or manifest["dynamic_config_raw_sha256"] != sha256(config_path):
            raise LabError("artifact_corrupt", "dynamic immutable input identity differs")
        config = decode(config_path.read_bytes())
    return Recording(path, manifest, tuple(rows), options, config)
