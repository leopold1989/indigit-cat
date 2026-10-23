import re

from .errors import ErrorCode, StudyError
from .native_contracts import DP54, EXTENDED_DEFAULTS
from .schema import StudyCase, StudyPlan

BASE_HEADERS = (
    ("mass_kg", "mass-kg"), ("wheel_radius_m", "wheel-radius-m"), ("drag_area_m2", "drag-area-m2"),
    ("rolling_coefficient", "rolling-coefficient"), ("friction_coefficient", "friction-coefficient"),
    ("initial_speed_m_s", "initial-speed"), ("duration_s", "duration"), ("throttle", "throttle"),
    ("brake", "brake"), ("wind_m_s", "wind"),
)
EXTENDED_HEADERS = (
    ("payload_kg", "payload"), ("roof_drag_area_m2", "roof-drag-area-m2"), ("ambient_K", "ambient-k"),
    ("road_K", "road-temperature-k"), ("altitude_m", "altitude"), ("tire_pressure_Pa", "tire-pressure-pa"),
    ("accessory_W", "accessory"), ("initial_engine_K", "initial-engine-temperature-k"),
    ("initial_tire_K", "initial-tire-temperature-k"), ("tire_capacity_J_K", "tire-heat-capacity-j-k"),
    ("engine_capacity_J_K", "engine-heat-capacity-j-k"), ("tire_optimal_K", "tire-optimal-temperature-k"),
    ("engine_derate_K", "engine-derate-temperature-k"), ("axle_inertia_kg_m2", "wheel-inertia-kg-m2"),
    ("axle_stiffness_N", "tire-stiffness-n"), ("slip_regularization_m_s", "slip-regularization-m-s"),
    ("turbo_rise_s", "turbo-rise-s"), ("turbo_fall_s", "turbo-fall-s"),
    ("shift_duration_s", "shift-duration-s"), ("final_drive", "final-drive-ratio"), ("steer_rad", "steer-rad"),
    ("crosswind_m_s", "crosswind"), ("crosswind_drag_area_m2", "crosswind-drag-area-m2"),
    ("front_track_m", "front-track-m"), ("rear_track_m", "rear-track-m"), ("cg_height_m", "cg-height-m"),
    ("front_roll_stiffness_fraction", "front-roll-stiffness-fraction"),
)


def validate_headers(headers: list[str], plan: StudyPlan, case: StudyCase) -> None:
    from .records import numeric_cell

    values: dict[str, str] = {}
    for line in headers:
        for key, value in re.findall(r"(?:# |; )([A-Za-z0-9_]+)=([^;]*)", line):
            if key in values and values[key] != value:
                raise StudyError(ErrorCode.DUPLICATE, "csv.header." + key, "duplicate header field")
            values[key] = value
    options = dict(case.options)
    numeric = {key: options[option] for key, option in BASE_HEADERS}
    extended = plan.model == "extended"
    numeric["legacy_density_unused" if extended else "air_density_kg_m3"] = options["air-density-kg-m3"]
    numeric["public_step_s" if extended else "step_s"] = options["step-s"]
    numeric["solver_threads"] = 1
    if options["road-grade"] != 0:
        numeric["road_grade"] = options["road-grade"]
    if extended:
        defaults = dict(EXTENDED_DEFAULTS)
        numeric.update({key: defaults[option] for key, option in EXTENDED_HEADERS})
        numeric["front_drive_torque_fraction"] = 0 if plan.powertrain == "electric" else 0.35
        numeric["road"] = 0
        ratios = "/".join(format(defaults[f"gear-ratio-{index}"], ".17g") for index in range(1, 9)) + "/"
        if values.get("ratios") != ratios:
            raise StudyError(ErrorCode.INPUT, "csv.header.ratios", "native gear ratios differ")
    for key, expected in numeric.items():
        if numeric_cell(values.get(key, ""), "csv.header." + key) != expected:
            raise StudyError(ErrorCode.INPUT, "csv.header." + key, "CSV configuration differs from manifest/plan")
    if values.get("powertrain") != plan.powertrain or values.get("seed") != "none":
        raise StudyError(ErrorCode.INPUT, "csv.header", "powertrain/seed differs")
    frame = "road_tangent_and_normal" if options["road-grade"] != 0 else "world"
    if values.get("frame") != frame or values.get("provenance") != "assumed" or values.get("validation") != "unvalidated":
        raise StudyError(ErrorCode.SCHEMA, "csv.header", "native frame/provenance/validation differs")
    method = DP54 if extended else "implicit-midpoint"
    # The extended native method contains semicolon-delimited identity components.
    prefix, suffix = ("numerical_method=", "; thermal_source=") if extended else ("integrator=", "; seed=")
    methods = [line.split(prefix, 1)[1].partition(suffix)[0] for line in headers if prefix in line]
    if methods != [method]:
        raise StudyError(ErrorCode.SCHEMA, "csv.header", "native integrator identity differs")
