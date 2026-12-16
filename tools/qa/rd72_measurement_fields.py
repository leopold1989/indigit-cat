"""Field vocabulary and allowed units for RD72 measurement intake (stdlib only)."""

from __future__ import annotations

import re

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
# calibration and holdout are mutually exclusive single-record choices (no combined enum).
INTENDED_USE = frozenset({"engineering_review", "calibration", "holdout", "archive_only"})
# Ambiguous legacy token — never silently mapped.
LEGACY_INTENDED_USE = frozenset({"calibration_holdout"})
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

PILOT_SPEED_KMH = "60"
PILOT_GAP_NOTES = (
    "Pilot #111 still lacks matching tire identity, load, pressure, temperature, "
    "and 60 km/h flat-road conditions; no record may auto-approve write-in."
)

# F = A + B v + C v²: A force, B force/speed, C force/speed².
# Finite self-consistent families only; no cross-family conversion or Crr derivation.
# Keys are IV speed units; values are exact A/B/C unit tokens.
_ABC_FAMILIES = {
    "m/s": ("N", "N/(m/s)", "N/(m/s)^2"),
    "km/h": ("N", "N/(km/h)", "N/(km/h)^2"),
    "mph": ("N", "N/(mph)", "N/(mph)^2"),
}
_ABC_COEFF = re.compile(r"(?i)\b([ABC])\s*:\s*(\S+)")
# Trailing \b rejects prefix confusion (e.g. m/suffix must not count as m/s).
_ABC_SPEED_IV = re.compile(
    r"(?i)(?:speed\s*(?:unit|自变量)?|速度\s*(?:单位|自变量)?|自变量)\s*[:=]?\s*(km/h|m/s|mph)\b"
)
_PRIVATE_TEXT = re.compile(
    r"(?i)([A-Z]:\\|\\\\|/(?:home|Users|tmp|var|data|private|root)/|~/)"
)


def abc_detail_documents_units(detail: str | None) -> bool:
    """True when detail names one consistent A/B/C force family matching the speed IV unit."""
    if not detail:
        return False
    matches = list(_ABC_COEFF.finditer(detail))
    # Exactly one declaration each for A, B, C — duplicates/unknown extras reject.
    if len(matches) != 3:
        return False
    found: dict[str, str] = {}
    for match in matches:
        label = match.group(1).upper()
        token = match.group(2).strip(" ,;")
        if label in found or not token:
            return False
        found[label] = token
    if set(found) != {"A", "B", "C"}:
        return False
    # Exactly one speed-IV declaration; never keep only the first of several.
    speed_matches = list(_ABC_SPEED_IV.finditer(detail))
    if len(speed_matches) != 1:
        return False
    speed_iv = speed_matches[0].group(1)
    family = None
    for key, expected in _ABC_FAMILIES.items():
        if key.lower() == speed_iv.lower():
            family = expected
            break
    if family is None:
        return False
    expected_a, expected_b, expected_c = family
    # Tokens are case-sensitive: N/(m/s) ≠ N/(M/S).
    return (
        found["A"] == expected_a
        and found["B"] == expected_b
        and found["C"] == expected_c
    )

def looks_private_identifier(text: str | None) -> bool:
    if not text:
        return False
    if _PRIVATE_TEXT.search(text):
        return True
    if text.startswith("/") or "\\" in text:
        return True
    return False
