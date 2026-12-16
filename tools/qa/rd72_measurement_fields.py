"""Field vocabulary and allowed units for RD72 measurement intake (stdlib only)."""

from __future__ import annotations

SCHEMA = "rd72-measurement-intake-1"
MAX_RECORD_BYTES = 65_536
MAX_STRING = 512
MAX_NOTES = 2_048

ROOT_KEYS = (
    "schema",
    "record_id",
    "source_locator",
    "source_category",
    "test_type",
    "tire_identity",
    "tire_specification",
    "vertical_force_per_tire",
    "vertical_force_unit",
    "inflation_pressure",
    "inflation_pressure_unit",
    "inflation_control",
    "ambient_temperature_C",
    "thermal_steady_state",
    "test_speed",
    "test_speed_unit",
    "surface_or_drum",
    "surface_description",
    "observed_quantity",
    "observed_unit",
    "observed_detail",
    "correction_applied",
    "correction_method",
    "uncertainty_note",
    "intended_use",
    "notes",
)

SOURCE_CATEGORIES = frozenset({
    "tire_bench",
    "road_measurement",
    "vehicle_coastdown_poly",
    "other_documented",
})
TEST_TYPES = frozenset({
    "steady_force",
    "steady_torque",
    "deceleration",
    "power",
    "coastdown_poly_ABC",
    "other",
})
SURFACE_KINDS = frozenset({"drum", "flat_road", "other", "unknown"})
INFLATION_CONTROL = frozenset({"capped", "regulated", "unknown", "not_applicable"})
INTENDED_USE = frozenset({"engineering_review", "calibration_holdout", "archive_only"})
THERMAL_STATES = frozenset({"steady", "not_steady", "unknown"})

VERTICAL_FORCE_UNITS = frozenset({"N", "kN", "kgf"})
PRESSURE_UNITS = frozenset({"kPa", "bar", "psi"})
SPEED_UNITS = frozenset({"km/h", "m/s", "mph"})
# Keep source units; do not convert. Report-type RRC often N/kN; project Crr is dimensionless.
OBSERVED_UNITS = frozenset({
    "N/kN",
    "1",
    "N",
    "Nm",
    "W",
    "m/s^2",
    "N_const",
    "N_per_(m/s)",
    "N_per_(m/s)^2",
    "ABC_tuple",
})

REQUIRED_ALWAYS = frozenset({
    "schema",
    "record_id",
    "source_category",
    "test_type",
    "intended_use",
})

# Fields that must be non-null before a record can be "complete_for_review".
COMPLETE_FIELDS = frozenset({
    "record_id",
    "source_locator",
    "source_category",
    "test_type",
    "tire_identity",
    "tire_specification",
    "vertical_force_per_tire",
    "vertical_force_unit",
    "inflation_pressure",
    "inflation_pressure_unit",
    "inflation_control",
    "ambient_temperature_C",
    "thermal_steady_state",
    "test_speed",
    "test_speed_unit",
    "surface_or_drum",
    "surface_description",
    "observed_quantity",
    "observed_unit",
    "correction_applied",
    "uncertainty_note",
    "intended_use",
})

PILOT_SPEED_KMH = 60.0
PILOT_GAP_NOTES = (
    "Pilot #111 still lacks matching tire identity, load, pressure, temperature, "
    "and 60 km/h flat-road conditions; no record may auto-approve write-in."
)
