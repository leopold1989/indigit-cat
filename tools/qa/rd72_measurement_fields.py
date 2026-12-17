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
# flat_belt: tire on a flat belt. Not a drum and not flat_road.
SURFACE_KINDS = frozenset({"drum", "flat_road", "flat_belt", "other", "unknown"})
INFLATION_CONTROL = frozenset({"capped", "regulated", "unknown", "not_applicable"})
# calibration and holdout are mutually exclusive single-record choices (no combined enum).
INTENDED_USE = frozenset({"engineering_review", "calibration", "holdout", "archive_only"})
# Ambiguous legacy token — never silently mapped.
LEGACY_INTENDED_USE = frozenset({"calibration_holdout"})
THERMAL_STATES = frozenset({"steady", "not_steady", "unknown"})

# lbf is pound-force, not pound-mass. lb/lbm are not accepted and are not mapped.
# A nominal load is not a measured vertical force; leave the measured field null.
VERTICAL_FORCE_UNITS = frozenset({"N", "kN", "kgf", "lbf"})
PRESSURE_UNITS = frozenset({"kPa", "bar", "psi"})
SPEED_UNITS = frozenset({"km/h", "m/s", "mph"})
# Keep source units; do not convert. Report-type RRC often N/kN; project Crr is dimensionless.
# lbf is recorded pound-force, not mass and not a derived Crr.
OBSERVED_UNITS = frozenset({
    "N/kN",
    "1",
    "N",
    "lbf",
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
# Capture the full IV unit token (not a known-unit subset). Count every declaration;
# m/s^2 must not count as m/s, M/S / kg / extras must not pass. CN/EN labels kept.
_ABC_SPEED_IV = re.compile(
    r"(?i)(?:speed\s*(?:unit|自变量)?|速度\s*(?:单位|自变量)?|自变量)\s*[:=]?\s*(\S+)"
)
# Windows drive with '/' only at id start (Q:/...); avoids naive s:/ hits inside https://.
_PRIVATE_TEXT = re.compile(
    r"(?i)(^[A-Z]:/|[A-Z]:\\|\\\\|/(?:home|Users|tmp|var|data|private|root)/|~/)"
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
    # Full token must equal a family key (case-sensitive): M/S and m/s^2 reject.
    speed_matches = list(_ABC_SPEED_IV.finditer(detail))
    if len(speed_matches) != 1:
        return False
    speed_iv = speed_matches[0].group(1).strip(" ,;")
    family = _ABC_FAMILIES.get(speed_iv)
    if family is None:
        return False
    expected_a, expected_b, expected_c = family
    # Tokens are case-sensitive: N/(m/s) ≠ N/(M/S).
    return (
        found["A"] == expected_a
        and found["B"] == expected_b
        and found["C"] == expected_c
    )

# Direct observed units by method. N/kN and "1" stay admissible on steady_force
# (report coefficients). No conversion factors live here.
_DIRECT_OBSERVED = {
    "steady_force": frozenset({"N", "lbf", "N/kN", "1"}),
    "steady_torque": frozenset({"Nm"}),
    "power": frozenset({"W"}),
    "deceleration": frozenset({"m/s^2"}),
    "coastdown_poly_ABC": frozenset({"ABC_tuple"}),
}
_REPORT_COEFFICIENTS = frozenset({"N/kN", "1"})
_ABC_COMPONENT_UNITS = frozenset({"N_const", "N_per_(m/s)", "N_per_(m/s)^2"})
_UNIT_ROLE = {
    "N": "force",
    "lbf": "pound-force",
    "Nm": "torque",
    "W": "power",
    "m/s^2": "deceleration",
}


def contact_condition_findings(
    surface: str | None, category: str | None,
) -> tuple[list[str], list[str], list[str]]:
    """Return (contradictions, gaps, uncertainties) for contact. No new numbers."""
    contradictions: list[str] = []
    gaps: list[str] = []
    uncertainties: list[str] = []
    if surface == "drum":
        gaps.append(
            "drum result is not automatically a flat-road target; curvature/method differences remain"
        )
    elif surface == "flat_belt":
        gaps.append(
            "flat_belt is bench belt contact, not a drum and not flat_road; "
            "method difference remains for engineer review; original force retained, no Crr conversion"
        )
        if category not in (None, "tire_bench", "other_documented"):
            gaps.append(
                "flat_belt contact is a bench report and is not evidence of "
                f"{category} on flat_road"
            )
    elif surface == "flat_road" and category == "tire_bench":
        contradictions.append("tire_bench source_category conflicts with flat_road surface_or_drum")
    elif surface == "unknown":
        uncertainties.append(
            "surface_or_drum is unknown; contact condition is not established and is not flat_road"
        )
    elif surface == "other":
        gaps.append(
            "surface_or_drum other leaves contact unclarified; "
            "not a substitute for flat_belt, drum, or flat_road"
        )
    return contradictions, gaps, uncertainties


def observed_role_findings(
    test_type: str | None, unit: str | None,
) -> tuple[list[str], list[str]]:
    """Return (contradictions, gaps) for method vs observed role. Values stay as recorded."""
    if not test_type or not unit:
        return [], []
    if unit == "ABC_tuple" and test_type != "coastdown_poly_ABC":
        return [
            "ABC_tuple type, speed independent variable, and method must agree: "
            f"test_type {test_type} is not coastdown_poly_ABC"
        ], []
    direct = _DIRECT_OBSERVED.get(test_type)
    if test_type == "coastdown_poly_ABC" or (direct is not None and unit in direct):
        return [], []
    if unit in _REPORT_COEFFICIENTS:
        return [], [
            f"test_type {test_type} keeps report-type coefficient {unit}; "
            "not rejected; engineer owns any conversion; this precheck derives no Crr"
        ]
    if unit in _ABC_COMPONENT_UNITS:
        return [], [
            f"observed_unit {unit} is a single A/B/C component, not a complete ABC_tuple; "
            f"test_type {test_type} needs manual verification; no silent mapping"
        ]
    role = _UNIT_ROLE.get(unit, "non-direct quantity")
    return [], [
        f"test_type {test_type} with observed_unit {unit} ({role}) is not a direct quantity match; "
        "pending method review; original value and unit retained, no conversion"
    ]


def looks_private_identifier(text: str | None) -> bool:
    if not text:
        return False
    if _PRIVATE_TEXT.search(text):
        return True
    if text.startswith("/") or "\\" in text:
        return True
    return False
