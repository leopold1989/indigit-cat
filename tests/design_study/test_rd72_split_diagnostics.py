"""Real CLI checks for which batch input failed material precheck (RD72-G76)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.design_study.test_rd72_measurement_check import _base
from tools.qa.rd72_measurement_split import MAX_RECORDS

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_split"]
CHECK = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check"]
QUOTED = "observed_quantity: finite number required (bool rejected)"
UNREADABLE = "cannot_read_input"
NOT_UTF8 = "record is not valid UTF-8"
DUP_KEY = "duplicate key rejected"
UNIT_REJECTED = "vertical_force_unit: value not in allowed set"
QUOTE_TEXT = "77.125-quoted-secret"
SUCCESS_KEYS = {
    "findings",
    "next_checks",
    "ok",
    "pilot_write_approved",
    "record_count",
    "records",
    "schema",
    "scientific_validation",
    "verdict",
}


def _run(paths: list[Path]):
    args: list[str] = []
    for path in paths:
        args.extend(["--record", str(path)])
    return subprocess.run(CLI + args, cwd=ROOT, capture_output=True)


def _good(name: str, **overrides) -> dict:
    record = _base(
        intended_use="calibration",
        record_id=f"id-{name}",
        source_locator=f"locator-{name}",
        notes=f"note-{name}",
        observed_quantity=1.5,
        test_speed=40,
        tire_identity=f"tire-{name}",
    )
    record.update(overrides)
    return record


def _write(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _quoted(payload: dict) -> str:
    raw = json.dumps(payload)
    needle = '"observed_quantity": ' + json.dumps(payload["observed_quantity"])
    replacement = '"observed_quantity": ' + json.dumps(QUOTE_TEXT)
    if needle not in raw:
        raise AssertionError(needle)
    return raw.replace(needle, replacement, 1)


def _dup_key(payload: dict, secret: str) -> str:
    raw = json.dumps(payload)
    return raw[:-1] + ', "notes": ' + json.dumps(secret) + "}"


def _platform_newline() -> bytes:
    ending = os.linesep.encode("ascii")
    if ending not in (b"\n", b"\r\n"):
        raise AssertionError(f"unsupported platform newline {ending!r}")
    return ending


def _one_json_line(raw: bytes) -> dict:
    """One canonical JSON object plus exactly one platform newline.

    Does not strip, split lines, or treat CR, LF, and CRLF as the same byte.
    """
    if type(raw) is not bytes:
        raise AssertionError("JSON line must be raw bytes")
    ending = _platform_newline()
    if raw.count(b"\r") != ending.count(b"\r") or raw.count(b"\n") != ending.count(b"\n"):
        raise AssertionError("JSON line does not contain exactly one platform newline")
    if not raw.endswith(ending):
        raise AssertionError("JSON line does not end with the platform newline")
    body = raw[:-len(ending)]
    if not body or body.endswith(b" ") or body.endswith(b"\t"):
        raise AssertionError("JSON line is empty or has trailing space")
    if b"\r" in body or b"\n" in body:
        raise AssertionError("JSON line contains an extra newline")
    try:
        text = body.decode("utf-8")
        parsed = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AssertionError("JSON line is not one UTF-8 object") from exc
    if type(parsed) is not dict:
        raise AssertionError("JSON line is not an object")
    canonical = json.dumps(parsed, ensure_ascii=False, sort_keys=True)
    if text != canonical:
        raise AssertionError("JSON line is not the canonical object text")
    return parsed


def _assert_located_line(raw: bytes, error: str, index: int) -> dict:
    body = _one_json_line(raw)
    if set(body) != {"error", "ok", "pilot_write_approved", "record_index"}:
        raise AssertionError(f"located rejection keys {sorted(body)}")
    if body["error"] != error or body["ok"] is not False or body["pilot_write_approved"] is not False:
        raise AssertionError("located rejection values differ")
    value = body["record_index"]
    if isinstance(value, bool) or type(value) is not int:
        raise AssertionError(f"record_index type is {type(value).__name__}")
    if value < 1 or value != index:
        raise AssertionError(f"record_index {value!r} is not 1-based {index}")
    return body


class SplitInputLocationTests(unittest.TestCase):
    def _secrets(self, tmp: Path, *extra: str) -> tuple[str, ...]:
        return (str(tmp), "g76-secret", QUOTE_TEXT, *extra)

    def _expect_located(self, proc, error: str, code: int, index: int, secrets: tuple[str, ...]) -> None:
        self.assertEqual(proc.returncode, code, proc.stdout)
        self.assertEqual(proc.stderr, b"")
        _assert_located_line(proc.stdout, error, index)
        blob = proc.stdout + proc.stderr
        for secret in secrets:
            self.assertNotIn(secret.encode("utf-8"), blob)

    def test_quoted_number_at_first_middle_and_last(self):
        for index in (1, 2, 3):
            with self.subTest(index=index):
                with tempfile.TemporaryDirectory(prefix="g76-secret-") as tmp:
                    tmp_path = Path(tmp)
                    paths: list[Path] = []
                    good_digest = None
                    for slot in (1, 2, 3):
                        path = tmp_path / f"g76-secret-slot-{slot}.json"
                        payload = _good(
                            f"slot-{slot}",
                            intended_use="holdout" if slot == 2 else "calibration",
                        )
                        if slot == index:
                            path.write_text(_quoted(payload), encoding="utf-8")
                        else:
                            _write(path, payload)
                            if good_digest is None:
                                good_digest = hashlib.sha256(path.read_bytes()).hexdigest()
                        paths.append(path)
                    proc = _run(paths)
                    self._expect_located(proc, QUOTED, 1, index, self._secrets(tmp_path))
                    self.assertNotIn(good_digest.encode("ascii"), proc.stdout)
                    again = _run(paths)
                    self.assertEqual(again.stdout, proc.stdout)
                    self.assertEqual(again.returncode, proc.returncode)

    def test_duplicate_paths_missing_utf8_and_duplicate_key(self):
        with tempfile.TemporaryDirectory(prefix="g76-secret-") as tmp:
            tmp_path = Path(tmp)
            quoted = tmp_path / "g76-secret-quoted.json"
            quoted.write_text(_quoted(_good("quoted")), encoding="utf-8")
            repeated = _run([quoted, quoted])
            self._expect_located(repeated, QUOTED, 1, 1, self._secrets(tmp_path))

            missing = tmp_path / "g76-secret-missing.json"
            absent = _run([missing, missing])
            self._expect_located(absent, UNREADABLE, 2, 1, self._secrets(tmp_path, missing.name))

            valid = _write(tmp_path / "g76-secret-valid.json", _good("valid", intended_use="holdout"))
            middle_missing = _run([
                valid,
                tmp_path / "g76-secret-gap.json",
                _write(tmp_path / "g76-secret-tail.json", _good("tail")),
            ])
            self._expect_located(middle_missing, UNREADABLE, 2, 2, self._secrets(tmp_path))

            utf8 = tmp_path / "g76-secret-utf8.json"
            utf8.write_bytes("prefix-g76-secret".encode("utf-8") + b"\xff\xfe")
            bad_utf8 = _run([valid, utf8, quoted])
            self._expect_located(bad_utf8, NOT_UTF8, 1, 2, self._secrets(tmp_path))

            dup = tmp_path / "g76-secret-dup.json"
            dup.write_text(_dup_key(_good("dup"), "g76-secret-dup-note"), encoding="utf-8")
            bad_key = _run([valid, dup])
            self._expect_located(bad_key, DUP_KEY, 1, 2, self._secrets(tmp_path, "g76-secret-dup-note"))

            same = _write(tmp_path / "g76-secret-same.json", _good("same"))
            before = same.read_bytes()
            screened = _run([same, same])
            self.assertEqual(same.read_bytes(), before)
            self.assertEqual(screened.returncode, 1)
            self.assertEqual(screened.stderr, b"")
            body = json.loads(screened.stdout.decode("utf-8"))
            self.assertNotIn("record_index", body)
            self.assertEqual(set(body), SUCCESS_KEYS)
            self.assertIn("identical_raw_bytes", {item["code"] for item in body["findings"]})
            self.assertEqual(body["records"][0]["index"], 1)
            self.assertEqual(body["records"][1]["index"], 2)
            self.assertNotIn(b"g76-secret", screened.stdout + screened.stderr)

    def test_multiple_faults_stick_to_the_first(self):
        with tempfile.TemporaryDirectory(prefix="g76-secret-") as tmp:
            tmp_path = Path(tmp)
            first = tmp_path / "g76-secret-first.json"
            first.write_text(_quoted(_good("first")), encoding="utf-8")
            second = tmp_path / "g76-secret-second.json"
            second.write_bytes(b"\xff")
            third = tmp_path / "g76-secret-third.json"
            third.write_text(_dup_key(_good("third"), "g76-secret-third-note"), encoding="utf-8")
            fourth = tmp_path / "g76-secret-fourth.json"
            proc = _run([first, second, third, fourth])
            self._expect_located(proc, QUOTED, 1, 1, self._secrets(tmp_path, "g76-secret-third-note"))

            valid = _write(tmp_path / "g76-secret-ok.json", _good("ok"))
            later = _run([valid, second, first, fourth])
            self._expect_located(later, NOT_UTF8, 1, 2, self._secrets(tmp_path))

            unread_later = _run([fourth, first])
            self._expect_located(unread_later, UNREADABLE, 2, 1, self._secrets(tmp_path))

    def test_line_assertion_rejects_wrong_newlines_and_types(self):
        error = "observed_unit: value not in allowed set"
        payload = {
            "error": error,
            "ok": False,
            "pilot_write_approved": False,
            "record_index": 2,
        }
        line = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ending = _platform_newline()
        self.assertEqual(_assert_located_line(line + ending, error, 2)["record_index"], 2)
        other = b"\n" if ending == b"\r\n" else b"\r\n"
        rejected_lines = (
            line + other,
            line + b"\r",
            line + b"\n\n",
            line + b"\r\n\r\n",
            line + b" " + ending,
            line + ending + b" ",
            line + ending + b"{}",
            line + ending + line + ending,
            b"\r" + line + ending,
            line + b"\n\r",
        )
        for number, raw in enumerate(rejected_lines, start=1):
            if raw == line + ending:
                continue
            with self.subTest(newline=number):
                with self.assertRaises(AssertionError):
                    _assert_located_line(raw, error, 2)
        no_index = json.dumps(
            {"error": error, "ok": False, "pilot_write_approved": False},
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8") + ending
        with self.assertRaises(AssertionError):
            _assert_located_line(no_index, error, 2)

        def reject_index(index_value: object, expect: int) -> None:
            body = dict(payload)
            body["record_index"] = index_value
            raw = json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8") + ending
            with self.assertRaises(AssertionError):
                _assert_located_line(raw, error, expect)

        reject_index(True, 1)
        reject_index(False, 0)
        reject_index("2", 2)
        reject_index(2.0, 2)
        reject_index(0, 0)

    def test_command_level_errors_have_no_index(self):
        bare = subprocess.run(CLI, cwd=ROOT, capture_output=True)
        self.assertEqual(bare.returncode, 2)
        self.assertEqual(bare.stdout, b"")
        self.assertNotIn(b"record_index", bare.stderr)
        self.assertIn(b"--record", bare.stderr)

        with tempfile.TemporaryDirectory(prefix="g76-secret-") as tmp:
            tmp_path = Path(tmp)
            one = tmp_path / "g76-secret-only.json"
            _write(one, _good("only"))
            too_few = _run([one])
            self.assertEqual(too_few.returncode, 1)
            self.assertEqual(too_few.stderr, b"")
            few = json.loads(too_few.stdout.decode("utf-8"))
            self.assertEqual(set(few), {"error", "ok", "pilot_write_approved"})
            self.assertEqual(few["error"], "need_at_least_two_records")
            self.assertIs(few["ok"], False)
            self.assertIs(few["pilot_write_approved"], False)
            self.assertNotIn(b"g76-secret", too_few.stdout + too_few.stderr)
            self.assertNotIn(hashlib.sha256(one.read_bytes()).hexdigest().encode("ascii"), too_few.stdout)

            many_paths = []
            for slot in range(MAX_RECORDS + 1):
                many_paths.append(tmp_path / f"g76-secret-extra-{slot}.json")
            too_many = _run(many_paths)
            self.assertEqual(too_many.returncode, 1)
            self.assertEqual(too_many.stderr, b"")
            many = json.loads(too_many.stdout.decode("utf-8"))
            self.assertEqual(set(many), {"error", "ok", "pilot_write_approved"})
            self.assertEqual(many["error"], "too_many_records")
            self.assertNotIn(b"record_index", too_many.stdout)
            self.assertNotIn(b"g76-secret", too_many.stdout + too_many.stderr)
            self.assertNotIn(b"cannot_read_input", too_many.stdout)

            unknown = subprocess.run(
                CLI + ["--record", str(one), "--record", str(many_paths[0]), "--nope"],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(unknown.returncode, 2)
            self.assertEqual(unknown.stdout, b"")
            self.assertNotIn(b"record_index", unknown.stderr)
            self.assertIn(b"unrecognized arguments: --nope", unknown.stderr)
            self.assertNotIn(b"g76-secret", unknown.stdout + unknown.stderr)

    def test_success_screen_has_no_failure_index(self):
        with tempfile.TemporaryDirectory(prefix="g76-secret-") as tmp:
            tmp_path = Path(tmp)
            left = _write(tmp_path / "g76-secret-left.json", _good(
                "left", intended_use="calibration", observed_quantity=1.0, test_speed=10, tire_identity="T1",
            ))
            right = _write(tmp_path / "g76-secret-right.json", _good(
                "right", intended_use="holdout", observed_quantity=2.0, test_speed=80, tire_identity="T2",
            ))
            before = {left: left.read_bytes(), right: right.read_bytes()}
            proc = _run([left, right])
            self.assertEqual(left.read_bytes(), before[left])
            self.assertEqual(right.read_bytes(), before[right])
            self.assertEqual(proc.returncode, 3, proc.stdout)
            self.assertEqual(proc.stderr, b"")
            body = json.loads(proc.stdout.decode("utf-8"))
            self.assertEqual(set(body), SUCCESS_KEYS)
            self.assertNotIn("record_index", body)
            self.assertIs(body["ok"], True)
            self.assertIs(body["pilot_write_approved"], False)
            self.assertEqual(body["scientific_validation"], "unvalidated")
            self.assertEqual(body["schema"], "rd72-measurement-split-1")
            self.assertEqual(body["verdict"], "insufficient_to_claim_independence")
            self.assertEqual([item["index"] for item in body["records"]], [1, 2])
            self.assertNotIn(b"g76-secret", proc.stdout + proc.stderr)
            self.assertNotIn(b"note-left", proc.stdout)
            self.assertNotIn(b"locator-right", proc.stdout)

    def test_doc_records_index_rule_and_retired_parser_wording(self):
        doc = (ROOT / "tools" / "qa" / "rd72" / "MEASUREMENT_SPLIT.md").read_text(encoding="utf-8")
        self.assertIn("record_index", doc)
        self.assertIn("当时不接受", doc)
        self.assertNotIn("这两类的 CLI 联调记 **NOT_RUN**", doc)
        self.assertIn("unsupported_unit_comparison", doc)
        self.assertIn("没有新增 `lbf`/`N` 或 `psi`/`kPa` 换算", doc)


class FlatBeltCliBoundaryTests(unittest.TestCase):
    """Measured split CLI boundary after flat_belt and lbf became legal inputs."""

    def _belt(self, **overrides) -> dict:
        record = _base(
            intended_use="calibration",
            record_id="belt-a",
            source_locator="belt-src-a",
            surface_or_drum="flat_belt",
            vertical_force_unit="lbf",
            vertical_force_per_tire=4000,
            observed_quantity=8.5,
            observed_unit="N",
            tire_identity="DOT-SAME",
            tire_specification="205/55R16 synth",
            source_category="tire_bench",
            notes="belt-note-secret",
        )
        record.update(overrides)
        return record

    def _pair(self, tmp: Path, name: str, left: dict, right: dict):
        a = _write(tmp / f"{name}-a.json", left)
        b = _write(tmp / f"{name}-b.json", right)
        before = {a: a.read_bytes(), b: b.read_bytes()}
        proc = _run([a, b])
        self.assertEqual(a.read_bytes(), before[a])
        self.assertEqual(b.read_bytes(), before[b])
        self.assertEqual(proc.stderr, b"")
        body = json.loads(proc.stdout.decode("utf-8"))
        codes = {item["code"] for item in body.get("findings", [])}
        return proc, body, codes

    def test_flat_belt_and_lbf_match_only_within_the_same_unit(self):
        with tempfile.TemporaryDirectory(prefix="g76-belt-") as tmp:
            tmp_path = Path(tmp)
            left = self._belt()
            right = self._belt(intended_use="holdout", record_id="belt-b", source_locator="belt-src-b")
            single = subprocess.run(CHECK + ["--input", str(_write(tmp_path / "one.json", left))], cwd=ROOT, capture_output=True)
            self.assertEqual(single.returncode, 3)
            self.assertEqual(single.stderr, b"")
            report = json.loads(single.stdout.decode("utf-8"))["report"]
            self.assertEqual(report["verdict"], "condition_gaps_for_review")
            self.assertIs(report["pilot_write_approved"], False)

            same, body, codes = self._pair(tmp_path, "same", left, right)
            self.assertEqual(same.returncode, 1, same.stdout)
            self.assertNotIn("record_index", body)
            self.assertIn("highly_similar_observation_cross_use", codes)
            self.assertIn("single_record_pending_review", codes)
            self.assertIs(body["pilot_write_approved"], False)
            self.assertEqual(body["scientific_validation"], "unvalidated")
            self.assertNotIn(b"belt-note-secret", same.stdout)
            self.assertNotIn(b"belt-src-a", same.stdout)

            _drum, _body, drum_codes = self._pair(
                tmp_path, "drum", left, self._belt(
                    intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                    surface_or_drum="drum",
                ),
            )
            self.assertNotIn("highly_similar_observation_cross_use", drum_codes)
            road_left = self._belt(source_category="road_measurement")
            road_right = self._belt(
                intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                source_category="road_measurement", surface_or_drum="flat_road",
            )
            _road, _body, road_codes = self._pair(tmp_path, "road", road_left, road_right)
            self.assertNotIn("highly_similar_observation_cross_use", road_codes)

            _force, _body, force_codes = self._pair(
                tmp_path, "newton", left, self._belt(
                    intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                    vertical_force_unit="N",
                ),
            )
            self.assertNotIn("highly_similar_observation_cross_use", force_codes)
            self.assertIn("unsupported_unit_comparison", force_codes)

            observed_l = self._belt(observed_quantity=4000, observed_unit="lbf")
            observed_r = self._belt(
                intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                observed_quantity=4000, observed_unit="lbf",
            )
            observed, _body, observed_codes = self._pair(tmp_path, "obs", observed_l, observed_r)
            self.assertEqual(observed.returncode, 1)
            self.assertIn("highly_similar_observation_cross_use", observed_codes)
            _nkn, _body, nkn_codes = self._pair(
                tmp_path, "nkn", observed_l, self._belt(
                    intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                    observed_quantity=11, observed_unit="N/kN",
                ),
            )
            self.assertNotIn("highly_similar_observation_cross_use", nkn_codes)
            self.assertIn("unsupported_unit_comparison", nkn_codes)
            _one, _body, one_codes = self._pair(
                tmp_path, "dimless", observed_l, self._belt(
                    intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                    observed_quantity=0.011, observed_unit="1",
                ),
            )
            self.assertNotIn("highly_similar_observation_cross_use", one_codes)
            self.assertIn("unsupported_unit_comparison", one_codes)

            _psi, psi_body, psi_codes = self._pair(
                tmp_path, "psi", left, self._belt(
                    intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                    inflation_pressure=30, inflation_pressure_unit="psi",
                ),
            )
            self.assertNotEqual(_psi.returncode, 0)
            self.assertNotIn("highly_similar_observation_cross_use", psi_codes)
            self.assertIn("unsupported_unit_comparison", psi_codes)
            self.assertIs(psi_body["pilot_write_approved"], False)

            for token in ("lb", "lbm"):
                rejected = _run([
                    _write(tmp_path / f"{token}-a.json", left),
                    _write(tmp_path / f"{token}-b.json", self._belt(
                        intended_use="holdout", record_id="belt-b", source_locator="belt-src-b",
                        vertical_force_unit=token,
                    )),
                ])
                self.assertEqual(rejected.returncode, 1, token)
                self.assertEqual(rejected.stderr, b"", token)
                body = json.loads(rejected.stdout.decode("utf-8"))
                self.assertEqual(body["error"], UNIT_REJECTED, token)
                self.assertIs(type(body["record_index"]), int, token)
                self.assertNotIsInstance(body["record_index"], bool, token)
                self.assertGreaterEqual(body["record_index"], 1, token)
                self.assertEqual(body["record_index"], 2, token)
                self.assertIs(body["ok"], False, token)
                self.assertIs(body["pilot_write_approved"], False, token)
                self.assertNotIn(token.encode("ascii"), rejected.stdout + rejected.stderr, token)
                self.assertNotIn(b"belt-note-secret", rejected.stdout, token)


if __name__ == "__main__":
    unittest.main()
