#!/usr/bin/env python3
"""Read EPA MY2024 Test Car List rows and convert ETW and road-load A/B/C to SI.

Stdlib only. Does not select a baseline row, does not write .params, and does
not invent missing CdA, tire, or curb-weight values.

Constants required by issue #50:
  1 lbf = 4.4482216152605 N
  1 mph = 0.44704 m/s
  1 lb  = 0.45359237 kg
"""

from __future__ import annotations

import hashlib
import sys
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, getcontext
from pathlib import Path

getcontext().prec = 80

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
XLSX_RELATIVE = Path("car-data/epa/test-car-list/24-testcar-2025-05.xlsx")
XLSX_SHA256 = "e3a5378fa5e6820861d705e36fd2f2046234be8d050026bcfde29f0b8e63a6f9"

LBF_TO_N = Decimal("4.4482216152605")
MPH_TO_MPS = Decimal("0.44704")
LB_TO_KG = Decimal("0.45359237")
INCH_TO_MM = Decimal("25.4")

# Unloaded size-marking geometry only. These strings were read from the
# EPA-hosted Tesla certification PDF (docid 60742), section 03.03, Model 3 RWD
# sub-configurations. They are not xlsx cells and are not a selected test tire.
NOMINAL_TIRE_MARKINGS = ("235/45R18", "235/40R19")

HEADER_EXPECTATION = {
    "A": "Model Year",
    "D": "Represented Test Veh Make",
    "E": "Represented Test Veh Model",
    "F": "Test Vehicle ID",
    "G": "Test Veh Configuration #",
    "R": "Drive System Code",
    "S": "Drive System Description",
    "V": "Equivalent Test Weight (lbs.)",
    "AA": "Test Number",
    "AB": "Test Originator",
    "AI": "Test Procedure Description",
    "BC": "Target Coef A (lbf)",
    "BD": "Target Coef B (lbf/mph)",
    "BE": "Target Coef C (lbf/mph**2)",
    "BF": "Set Coef A (lbf)",
    "BG": "Set Coef B (lbf/mph)",
    "BH": "Set Coef C (lbf/mph**2)",
}

IDENTITY_COLUMNS = (
    "A",
    "D",
    "E",
    "F",
    "G",
    "I",
    "K",
    "M",
    "R",
    "S",
    "V",
    "AA",
    "AB",
    "AI",
    "AL",
    "AT",
    "BC",
    "BD",
    "BE",
    "BF",
    "BG",
    "BH",
)


def fail(code: int, message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(code)


def column_letters(cell_ref: str) -> str:
    letters = []
    for char in cell_ref:
        if char.isalpha():
            letters.append(char)
        else:
            break
    return "".join(letters)


def load_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    values: list[str] = []
    for item in root.findall("m:si", NS):
        parts = [
            node.text or ""
            for node in item.iter(
                "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
            )
        ]
        values.append("".join(parts))
    return values


def cell_text(cell: ET.Element, shared: list[str]) -> str:
    kind = cell.get("t")
    value = cell.find("m:v", NS)
    if kind == "s":
        if value is None or value.text is None:
            return ""
        return shared[int(value.text)]
    if kind == "inlineStr":
        inline = cell.find("m:is", NS)
        if inline is None:
            return ""
        return "".join(
            node.text or ""
            for node in inline.iter(
                "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
            )
        )
    if value is None or value.text is None:
        return ""
    return value.text


def load_sheet_rows(archive: zipfile.ZipFile) -> tuple[dict[str, str], list[tuple[int, dict[str, str]]]]:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    sheets = workbook.findall("m:sheets/m:sheet", NS)
    if len(sheets) != 1 or sheets[0].get("name") != "Sheet1":
        fail(5, f"expected one sheet named Sheet1, found {[s.get('name') for s in sheets]}")
    shared = load_shared_strings(archive)
    sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    parsed: list[tuple[int, dict[str, str]]] = []
    for row in sheet.findall("m:sheetData/m:row", NS):
        number = int(row.get("r"))
        cells: dict[str, str] = {}
        for cell in row.findall("m:c", NS):
            ref = cell.get("r")
            if not ref:
                continue
            cells[column_letters(ref)] = cell_text(cell, shared)
        parsed.append((number, cells))
    if not parsed or parsed[0][0] != 1:
        fail(5, "Sheet1 has no header row 1")
    return parsed[0][1], parsed[1:]


def require_headers(header: dict[str, str]) -> None:
    for column, expected in HEADER_EXPECTATION.items():
        actual = header.get(column, "")
        if actual != expected:
            fail(5, f"header {column} is {actual!r}, expected {expected!r}")


def classify(cells: dict[str, str]) -> str | None:
    if cells.get("A") != "2024":
        return None
    make = cells.get("D", "")
    model = cells.get("E", "")
    if make == "BMW" and "330" in model:
        if model == "330i Sedan" and cells.get("S") == "2-Wheel Drive, Rear":
            return "bmw-330i-sedan-rwd"
        return "bmw-330-excluded"
    if make == "Tesla" and model.startswith("Model 3"):
        if model == "Model 3 RWD":
            return "tesla-model3-rwd-name"
        return "tesla-model3-excluded"
    return None


def decimal_token(token: str) -> Decimal:
    if token == "":
        fail(6, "missing numeric token")
    return Decimal(token)


def convert_mass_lb(token: str) -> Decimal:
    return decimal_token(token) * LB_TO_KG


def convert_abc(a_token: str, b_token: str, c_token: str) -> tuple[Decimal, Decimal, Decimal]:
    force_n = decimal_token(a_token) * LBF_TO_N
    linear = decimal_token(b_token) * LBF_TO_N / MPH_TO_MPS
    quadratic = decimal_token(c_token) * LBF_TO_N / (MPH_TO_MPS * MPH_TO_MPS)
    return force_n, linear, quadratic


def force_identity(a_token: str, b_token: str, c_token: str, speed_mph: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """Return (F_lbf, F_N from lbf, F_N from SI coefficients) at one speed."""
    a_value = decimal_token(a_token)
    b_value = decimal_token(b_token)
    c_value = decimal_token(c_token)
    force_lbf = a_value + b_value * speed_mph + c_value * speed_mph * speed_mph
    from_lbf = force_lbf * LBF_TO_N
    a_si, b_si, c_si = convert_abc(a_token, b_token, c_token)
    speed_mps = speed_mph * MPH_TO_MPS
    from_si = a_si + b_si * speed_mps + c_si * speed_mps * speed_mps
    return force_lbf, from_lbf, from_si


def nominal_radius_m(marking: str) -> Decimal:
    """Unloaded geometric radius from a W/AR R D marking. Not a rolling radius."""
    width_text, rest = marking.split("/", 1)
    aspect_text, rim_text = rest.split("R", 1)
    width_mm = Decimal(width_text)
    aspect = Decimal(aspect_text)
    rim_in = Decimal(rim_text)
    sidewall_mm = width_mm * aspect / Decimal(100)
    diameter_mm = Decimal(2) * sidewall_mm + rim_in * INCH_TO_MM
    return diameter_mm / Decimal(2) / Decimal(1000)


def print_row(number: int, cells: dict[str, str]) -> None:
    print(f"ROW {number}")
    for column in IDENTITY_COLUMNS:
        print(f"  {column}{number}={cells.get(column, '')}")


def print_coefficient_group(label: str, rows: list[int], cells: dict[str, str], kind: str) -> None:
    columns = ("BC", "BD", "BE") if kind == "target" else ("BF", "BG", "BH")
    tokens = tuple(cells[column] for column in columns)
    a_si, b_si, c_si = convert_abc(*tokens)
    force_lbf, from_lbf, from_si = force_identity(*tokens, Decimal(50))
    print(f"GROUP {label} {kind}")
    print(f"  rows={','.join(str(row) for row in rows)}")
    print(f"  cells={columns[0]}/{columns[1]}/{columns[2]}")
    print(f"  raw_lbf={tokens[0]}")
    print(f"  raw_lbf_per_mph={tokens[1]}")
    print(f"  raw_lbf_per_mph2={tokens[2]}")
    print(f"  A_N={a_si}")
    print(f"  B_N_s_per_m={b_si}")
    print(f"  C_N_s2_per_m2={c_si}")
    print(f"  check_50mph_F_lbf={force_lbf}")
    print(f"  check_50mph_F_N_from_lbf={from_lbf}")
    print(f"  check_50mph_F_N_from_SI={from_si}")
    print(f"  check_50mph_delta_N={from_lbf - from_si}")
    # Exact mechanical conversion: 1 hp = 550 lbf*ft/s and 1 mph = 5280/3600 ft/s,
    # so hp = F_lbf * v_mph / 375. This is not a separate EPA measurement.
    print(f"  derived_50mph_hp={force_lbf * Decimal(50) / Decimal(375)}")


def unique_groups(matched: list[tuple[int, dict[str, str]]]) -> list[tuple[str, list[int], dict[str, str]]]:
    grouped: dict[tuple[str, ...], tuple[str, list[int], dict[str, str]]] = {}
    for number, cells in matched:
        key = (
            cells.get("E", ""),
            cells.get("F", ""),
            cells.get("G", ""),
            cells.get("V", ""),
            cells.get("BC", ""),
            cells.get("BD", ""),
            cells.get("BE", ""),
            cells.get("BF", ""),
            cells.get("BG", ""),
            cells.get("BH", ""),
        )
        if key not in grouped:
            label = f"{cells.get('E', '')}|id={cells.get('F', '')}|cfg={cells.get('G', '')}"
            grouped[key] = (label, [], cells)
        grouped[key][1].append(number)
    return list(grouped.values())


def main(argv: list[str]) -> int:
    workbook_path = Path(argv[1]) if len(argv) > 1 else XLSX_RELATIVE
    if not workbook_path.is_file():
        fail(2, f"workbook not found: {workbook_path}")
    digest = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    print("issue-50-coastdown-si")
    print(f"workbook={workbook_path.as_posix()}")
    print(f"sha256={digest}")
    if digest != XLSX_SHA256:
        fail(2, f"SHA-256 mismatch: {digest}")
    print(f"LBF_TO_N={LBF_TO_N}")
    print(f"MPH_TO_MPS={MPH_TO_MPS}")
    print(f"LB_TO_KG={LB_TO_KG}")
    print(f"B_SCALE_N_s_per_m_per_lbf_per_mph={LBF_TO_N / MPH_TO_MPS}")
    print(f"C_SCALE_N_s2_per_m2_per_lbf_per_mph2={LBF_TO_N / (MPH_TO_MPS * MPH_TO_MPS)}")
    print("formula_mass_kg=ETW_lb*LB_TO_KG")
    print("formula_A_N=A_lbf*LBF_TO_N")
    print("formula_B=B_lbf_per_mph*LBF_TO_N/MPH_TO_MPS")
    print("formula_C=C_lbf_per_mph2*LBF_TO_N/MPH_TO_MPS^2")
    print("formula_F_N=A_N+B*v_m_s+C*v_m_s^2")

    with zipfile.ZipFile(workbook_path) as archive:
        header, data_rows = load_sheet_rows(archive)
    require_headers(header)
    print(f"sheet=Sheet1 data_rows={len(data_rows)} last_row={data_rows[-1][0]}")

    buckets: dict[str, list[tuple[int, dict[str, str]]]] = {
        "bmw-330i-sedan-rwd": [],
        "bmw-330-excluded": [],
        "tesla-model3-rwd-name": [],
        "tesla-model3-excluded": [],
    }
    for number, cells in data_rows:
        kind = classify(cells)
        if kind is not None:
            buckets[kind].append((number, cells))

    print("MATCH bmw-330i-sedan-rwd")
    for number, cells in buckets["bmw-330i-sedan-rwd"]:
        print_row(number, cells)
        print(f"  ETW_kg={convert_mass_lb(cells['V'])}")
    print("MATCH tesla-model3-rwd-name")
    for number, cells in buckets["tesla-model3-rwd-name"]:
        print_row(number, cells)
        print(f"  ETW_kg={convert_mass_lb(cells['V'])}")
        print("  drive_conflict=Drive System Code/Description is 4 / 4-Wheel Drive; not rewritten")

    print("EXCLUDED")
    for kind in ("bmw-330-excluded", "tesla-model3-excluded"):
        for number, cells in buckets[kind]:
            print(
                f"  {kind} row={number} model={cells.get('E', '')} "
                f"id={cells.get('F', '')} drive={cells.get('R', '')}/{cells.get('S', '')} "
                f"etw_lb={cells.get('V', '')}"
            )

    expected_counts = {
        "bmw-330i-sedan-rwd": 5,
        "tesla-model3-rwd-name": 2,
        "bmw-330-excluded": 18,
        "tesla-model3-excluded": 12,
    }
    for kind, expected in expected_counts.items():
        actual = len(buckets[kind])
        print(f"COUNT {kind}={actual}")
        if actual != expected:
            fail(4, f"{kind} count {actual} != {expected}")

    print("CONVERSIONS name-match rows only; no unique baseline row selected")
    for label, rows, cells in unique_groups(buckets["bmw-330i-sedan-rwd"] + buckets["tesla-model3-rwd-name"]):
        print_coefficient_group(label, rows, cells, "target")
        print_coefficient_group(label, rows, cells, "set")

    print("NOMINAL_UNLOADED_RADIUS_NOT_ROLLING")
    print("formula_r_m=((section_mm*aspect_ratio/100)+rim_in*25.4/2)/1000")
    for marking in NOMINAL_TIRE_MARKINGS:
        print(f"  marking={marking} r_m={nominal_radius_m(marking)}")
    print("STATUS ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
