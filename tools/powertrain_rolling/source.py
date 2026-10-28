"""Fixed EPA source literals only. Never execute MATLAB, macros, or source code."""
import hashlib
import io
import json
import math
from pathlib import Path, PurePosixPath
import re
import xml.etree.ElementTree as ET
import zipfile

MAP_SHA = "da1e4e8b75b93755b3cf2c8ddbac2c38d6e63d51ee887685c98f46cf487b710c"
TEST_SHA = "52f65436e65b59493eda45a4693a8a457897c367d3cba36fc0cd1efe5cb60cbd"
MEMBER = "7- engine_2016_Honda_L15B7_1L5_Tier2.m"
MEMBER_SHA = "547b3d3ff56b8271481b985a0a6a70fc59e75638ceb60deff25b6a6bd62a1d80"
MAP_XLSX = "6- 2016 Honda 1.5L L15B7 Engine Tier 2 Fuel - Fuel Map Data.xlsx"
TEST_XLSX = "4- 2016 Honda 1.5L L15B7 Engine Tier 2 Fuel - Test Data.xlsx"
REPORT = "3a- 2016 Honda 1.5L L15B7 Engine Tier 2 Fuel - Test Report.docx"
IDENTITY = "generic-rwd-epa-honda-l15b7-tier2-rate-v1"
NUM = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive(path, size, sha):
    if Path(path).stat().st_size != size:
        raise ValueError("SourceIdentityMismatch: " + str(path))
    data = Path(path).read_bytes()
    if len(data) != size or digest(data) != sha:
        raise ValueError("SourceIdentityMismatch: " + str(path))
    result = zipfile.ZipFile(io.BytesIO(data))
    names = result.namelist()
    if len(names) != len(set(names)) or len(names) > 128:
        raise ValueError("duplicate/excessive ZIP members")
    for name in names:
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
            raise ValueError("unsafe ZIP member")
    if sum(m.file_size for m in result.infolist()) > 64 * 1024 * 1024 or result.testzip():
        raise ValueError("ZIP size/CRC failure")
    return result


def literal(text, key):
    matches = list(re.finditer(re.escape(key) + r"\s*=\s*\[([^\]]*)\]\s*;", text))
    if len(matches) != 1:
        raise ValueError("one literal array required: " + key)
    match = matches[0]
    rows = []
    for row in match.group(1).strip().split(";"):
        tokens = row.split()
        if not tokens or any(NUM.fullmatch(t) is None for t in tokens):
            raise ValueError("nonliteral numeric array: " + key)
        rows.append(tokens)
    values = [[float(t) for t in row] for row in rows]
    if any(not math.isfinite(v) for row in values for v in row):
        raise ValueError("nonfinite literal")
    return {"key": key, "line": text[:match.start()].count("\n") + 1,
            "raw_tokens": rows, "values": values}


def xlsx_rows(data, sheet):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        if book.getinfo(sheet).file_size > 8 * 1024 * 1024:
            raise ValueError("sheet too large")
        strings = []
        if "xl/sharedStrings.xml" in book.namelist():
            strings = ["".join(n.itertext()) for n in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        result = []
        for row in ET.fromstring(book.read(sheet)).findall("m:sheetData/m:row", NS):
            cells = {}
            for c in row:
                value = c.find("m:v", NS)
                if value is not None:
                    cells[c.attrib["r"]] = strings[int(value.text)] if c.attrib.get("t") == "s" else value.text
            result.append((int(row.attrib["r"]), cells))
        return result


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def hull(points):
    points = sorted(set(points))
    if len(points) < 3:
        raise ValueError("steady-state support missing")
    lower, upper = [], []
    for dest, source in ((lower, points), (upper, reversed(points))):
        for point in source:
            while len(dest) > 1 and cross(dest[-2], dest[-1], point) <= 0:
                dest.pop()
            dest.append(point)
    return lower[:-1] + upper[:-1]


def inside(polygon, point):
    return all(cross(polygon[i], polygon[(i + 1) % len(polygon)], point) >= 0 for i in range(len(polygon)))


def interpolate(axis, values, x):
    if not math.isfinite(x) or x < axis[0] or x > axis[-1]:
        raise ValueError("source curve out of domain")
    for i in range(len(axis) - 1):
        if x <= axis[i + 1]:
            q = (x - axis[i]) / (axis[i + 1] - axis[i])
            return values[i] * (1 - q) + values[i + 1] * q
    raise ValueError("source curve interval missing")


def load_sources(map_zip, test_zip):
    with archive(map_zip, 1013515, MAP_SHA) as maps, archive(test_zip, 24874306, TEST_SHA) as tests:
        raw = maps.read(MEMBER)
        if digest(raw) != MEMBER_SHA:
            raise ValueError("source member identity mismatch")
        text = raw.decode("utf-8-sig")
        keys = ("fuel_map_speed_radps", "fuel_map_torque_Nm", "fuel_map_gps", "full_throttle_speed_radps",
                "full_throttle_torque_Nm", "closed_throttle_speed_radps", "closed_throttle_torque_Nm",
                "idle_speed_radps.table")
        tables = {key: literal(text, "engine." + key) for key in keys}
        speed = [v[0] for v in tables["fuel_map_speed_radps"]["values"]]
        torque = [v[0] for v in tables["fuel_map_torque_Nm"]["values"]]
        rates = tables["fuel_map_gps"]["values"]
        if len(speed) != 22 or len(torque) != 31 or len(rates) != 31 or any(len(r) != 22 for r in rates):
            raise ValueError("source dimensions changed")
        for axis in (speed, torque):
            if any(b <= a for a, b in zip(axis, axis[1:])):
                raise ValueError("source axis is not strictly increasing")
        if rates[10][9] != .8850695764830635 or rates[4][2] != .12549293981919707:
            raise ValueError("independent source node mismatch")
        node_checks = []
        for row, cells in xlsx_rows(maps.read(MAP_XLSX), "xl/worksheets/sheet1.xml"):
            if row < 7 or not all(c + str(row) in cells for c in ("A", "B", "C", "D")):
                continue
            rpm, t, q, bsfc = [float(cells[c + str(row)]) for c in ("A", "B", "C", "D")]
            w = rpm * math.pi / 30
            s = min(range(len(speed)), key=lambda k: abs(speed[k] - w))
            j = torque.index(t)
            if abs(speed[s] - w) > 1e-10 or rates[j][s] != q:
                raise ValueError("XLSX/matrix mismatch at row " + str(row))
            if abs(q / (speed[s] * t) * 3.6e6 - bsfc) / max(1., abs(bsfc)) > 1e-10:
                raise ValueError("XLSX BSFC/power mismatch")
            node_checks.append({"xlsx_row": row, "matrix_1_based": [j + 1, s + 1]})
        if len(node_checks) != 381:
            raise ValueError("unexpected positive-power XLSX coverage")
        points = []
        for row, cells in xlsx_rows(tests.read(TEST_XLSX), "xl/worksheets/sheet2.xml"):
            if row >= 6 and all(c + str(row) in cells for c in ("A", "B", "H")):
                rpm, t, q = [float(cells[c + str(row)]) for c in ("A", "B", "H")]
                if rpm > 0 and t > 0 and q > 0:
                    points.append((rpm * math.pi / 30, t))
        polygon = hull(points)
        with zipfile.ZipFile(io.BytesIO(tests.read(REPORT))) as report:
            paragraphs = ["".join(p.itertext()) for p in ET.fromstring(report.read("word/document.xml")).iter()
                          if p.tag.endswith("}p")]
        accessory = [{"paragraph_1_based": i + 1, "text": t} for i, t in enumerate(paragraphs)
                     if "stock belt" in t or "field coils" in t]
        if len(accessory) != 2:
            raise ValueError("accessory station evidence changed")
        transcript = {"schema": "req041-source-transcript-1", "source_family": "EPA-L15B7-Tier2-2018-05",
                      "map_sha256": MAP_SHA, "test_sha256": TEST_SHA, "member": MEMBER,
                      "member_sha256": MEMBER_SHA, "tables": tables, "xlsx_node_checks": node_checks,
                      "steady_state_positive_points": points, "steady_state_convex_hull": polygon,
                      "station_evidence": accessory, "station_member": REPORT,
                      "dates": {"package_url": "2019-02-04", "internal_map": "2018-05-16", "citation_version": "2018-05", "overview_docx": "2018-04"},
                      "source_provenance": "estimated", "scientific_validation": "unvalidated",
                      "holdout": None, "redistribution": "not_admitted; local research and citation only",
                      "citation": "2016 Honda 1.5L L15B7 Engine Tier 2 Fuel - ALPHA Map Package. Version 2018-05. US EPA NVFEL NCAT, 2018.",
                      "members": {n: digest(maps.read(n)) for n in (MEMBER, MAP_XLSX)},
                      "test_members": {n: digest(tests.read(n)) for n in (TEST_XLSX, REPORT)}}
        return transcript


def configuration(transcript, fixture, step):
    """All chassis inputs inherited from one explicit assumed fixture, then declared below."""
    d = json.loads(Path(fixture).read_text(encoding="utf-8"))

    def identities(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key == "applicableIdentity":
                    obj[key] = IDENTITY
                elif key == "sourceReference":
                    obj[key] = "REQ-041 explicit assumed rolling platform; inherited DES-004 fixture; " + value
                else:
                    identities(value)
    identities(d)
    tables = transcript["tables"]
    vec = lambda key: [r[0] for r in tables[key]["values"]]
    speed, torque = vec("fuel_map_speed_radps"), vec("fuel_map_torque_Nm")
    si = [i for i, v in enumerate(speed) if 1500 * math.pi / 30 <= v <= 3000 * math.pi / 30]
    ti = [i for i, v in enumerate(torque) if 40 <= v <= 100]
    ws, ts = [speed[i] for i in si], [torque[i] for i in ti]
    rates = tables["fuel_map_gps"]["values"]
    wot_w, wot_t = vec("full_throttle_speed_radps"), vec("full_throttle_torque_Nm")
    min_w, min_t = vec("closed_throttle_speed_radps"), vec("closed_throttle_torque_Nm")
    for w in ws:
        for t in ts:
            if not inside(transcript["steady_state_convex_hull"], (w, t)):
                raise ValueError("selected interpolation support outside steady-state hull")
            if not interpolate(min_w, min_t, w) < t < interpolate(wot_w, wot_t, w):
                raise ValueError("selected support outside mechanical envelope")
    source = dict(d["fuelModel"]["bsfc"]["source"])
    source.update(provenance="estimated", sourceReference=f"{MEMBER} sha256={MEMBER_SHA}; engine.fuel_map_gps g/s *0.001, transposed once; warm positive subset; FEAD included, unexcited alternator; local research only",
                  modelVersion="epa-direct-rate-positive-subset-v1", originalUnits="rad/s;N*m;K;kg/s", siUnits="rad/s;N*m;K;kg/s",
                  extractionDate="2026-10-24", licenseStatus="EPA published for models/analyses/publications; cite Version 2018-05; redistribution not admitted",
                  uncertainty="estimated combined map; 350 K is assumed bookkeeping condition, not measured temperature calibration; independent holdout missing", dataIdentity=MAP_SHA + ":positive-direct-rate-v1")
    d["schema"], d["configurationId"] = "vehicle-dynamic-fuel-config-2", "req041-warm-rolling-direct-rate-v1"
    base = d["chassis"]["base"]
    base.update(dragAreaM2=.65, rollingCoefficient=.012, durationS=2., stepS=step, throttle=.28)
    d["chassis"]["cgHeightM"] = .5
    start = speed[9] / 6
    d["initial"].update(speedMps=start * base["wheelRadiusM"], frontOmegaRadS=start, rearOmegaRadS=start, engineMapTemperatureK=350.)
    mechanical_axis = sorted(set(ws + [w for w in wot_w if ws[0] <= w <= ws[-1]]))
    d["mechanicalMap"].update(speedAxisRadS=mechanical_axis, controlAxis=[.25, .35],
                              torqueNm=[u * interpolate(wot_w, wot_t, w) for w in mechanical_axis for u in (.25, .35)], temperatureK=[350, 350])
    d["mechanicalMap"]["source"].update(sourceReference=f"REQ-041 assumed fraction-of-WOT control u in [.25,.35]; {MEMBER} full_throttle arrays sha256={MEMBER_SHA}; not measured throttle response",
                                        modelVersion="assumed-wot-fraction-v1", dataIdentity=MAP_SHA + ":assumed-wot-fraction-v1",
                                        extractionDate=source["extractionDate"], licenseStatus=source["licenseStatus"],
                                        uncertainty="assumed fraction-of-WOT control and 350 K bookkeeping label; EPA envelope is not a measured throttle map")
    m = d["fuelModel"]
    m.pop("bsfc")
    m["directRate"] = dict(speedAxisRadS=ws, torqueAxisNm=ts, fuelRateKgS=[rates[j][i] * .001 for i in si for j in ti],
                           temperatureK=[350, 350], station="EngineBrakeOutputBeforeExternalAccessories", source=source)
    m["idleSpeedRadS"]["value"] = vec("idle_speed_radps.table")[0]
    m["idleSpeedRadS"]["source"].update(provenance="estimated", sourceReference=f"{MEMBER} sha256={MEMBER_SHA}; idle_speed_radps.table; threshold only, no idle mode",
                                      dataIdentity=MAP_SHA + ":idle-threshold", modelVersion="EPA-L15B7-Tier2-2018-05",
                                      extractionDate=source["extractionDate"], licenseStatus=source["licenseStatus"],
                                      uncertainty="published threshold only; no idle fuel or start/coupling validation")
    d["accessory"]["powerW"] = 0
    d["accessory"]["source"].update(sourceReference="REQ-041 explicit additional external accessory=0 W; source test already includes stock FEAD and no electrical alternator output; not zero total engine accessory losses")
    for key, value in (("driveEfficiency", .9), ("backdriveEfficiency", .85)):
        d["transmission"][key]["value"] = value
    d["inventory"]["fuelKg"] = .05
    d["numerics"].update(speedMps=[9, 14], frontOmegaRadS=[27, 46], rearOmegaRadS=[27, 46], captureStageAudit=False)
    for w in mechanical_axis:
        for u in (.25, .35):
            if not ts[0] <= u * interpolate(wot_w, wot_t, w) <= ts[-1]:
                raise ValueError("assumed control envelope exits admitted fuel domain")
    return d


def write_json(path, obj):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
