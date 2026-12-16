"""Walk the public source path printed on SUBMISSION.md.

Runs the export command and relative links from that page. Judge fields must
not appear on the card JSON. Missing references and synthetic locators are
checked with invented examples. This file does not copy card prose, precise
public results, or private paths into assertions.
"""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "tools" / "qa" / "rd72" / "SUBMISSION.md"
_HREF = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_COMMAND = "python -B -m tools.qa.rd72_question_check export-cards"
_JUDGE_KEYS = frozenset({
    "polarity",
    "required_facts",
    "answer_mode",
    "forbidden_inferences",
    "fact_id",
    "labels",
    "note",
    "golden",
    "contrast_id",
    "subset",
    "topic",
    "value",
})
_CARD_KEYS = frozenset({"id", "question", "evidence_refs", "notice"})
_REF_KEYS = frozenset({"ref_id", "kind", "commit", "path", "locator"})


def _relative_repo_path(path: str) -> bool:
    if not path or path.startswith(("/", "\\")) or ":" in path:
        return False
    return ".." not in path.replace("\\", "/").split("/")


def source_stop(
    ref: dict,
    *,
    blob_exit: int | None = None,
    receipt_read: bool = False,
    original_prints_literal: bool = False,
    vocabulary_published: bool = True,
) -> dict:
    """Stop rules from the submission page. Never returns a filled value."""
    locator = ref.get("locator") if isinstance(ref.get("locator"), str) else ""
    commit = ref.get("commit") if isinstance(ref.get("commit"), str) else ""
    path = ref.get("path") if isinstance(ref.get("path"), str) else ""

    def finish(layer: str, keep_blank: bool) -> dict:
        return {"layer": layer, "keep_blank": keep_blank, "value": None, "use_worktree": False}

    if locator.startswith("synthetic://"):
        return finish("synthetic_gap", True)
    if len(commit) == 40 and _relative_repo_path(path):
        if blob_exit != 0:
            return finish("versioned_file", True)
        if not original_prints_literal:
            return finish("format_known_original_unavailable", True)
        if not vocabulary_published:
            return finish("vocabulary_unpublished", True)
        return finish("versioned_file", False)
    if locator.startswith(("https://", "http://")):
        if not receipt_read:
            return finish("public_receipt", True)
        if not original_prints_literal:
            return finish("format_known_original_unavailable", True)
        if not vocabulary_published:
            return finish("vocabulary_unpublished", True)
        return finish("public_receipt", False)
    return finish("card_without_address", True)


def _walk_keys(obj: object, found: set[str]) -> None:
    if isinstance(obj, dict):
        found.update(str(key) for key in obj)
        for value in obj.values():
            _walk_keys(value, found)
    elif isinstance(obj, list):
        for value in obj:
            _walk_keys(value, found)


class PublicSourcePathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.page = PAGE.read_text(encoding="utf-8")

    def test_page_command_and_relative_links(self) -> None:
        self.assertIn(_COMMAND, self.page)
        self.assertIn("git cat-file blob <commit>:<path>", self.page)
        for phrase in (
            "公开卡",
            "版本化文件",
            "公开回执",
            "合成缺项",
            "空白槽位",
            "格式已知但原件不可得",
            "词汇未公布",
            "不算已核实",
            "262144",
            "512 KiB",
            "固定题集摘要",
            "研究身份也不是",
            "绝对路径",
            "O_CREAT|O_EXCL",
        ):
            self.assertIn(phrase, self.page)
        self.assertNotIn("questions.jsonl", self.page)
        self.assertNotIn("/data1", self.page)
        linked: list[Path] = []
        for href in _HREF.findall(self.page):
            if "://" in href or href.startswith(("#", "/", "\\")):
                continue
            path_part, _, fragment = href.partition("#")
            target = (PAGE.parent / path_part).resolve()
            self.assertTrue(target.is_file(), href)
            self.assertTrue(target.is_relative_to(ROOT.resolve()), href)
            if fragment:
                self.assertIn(f'id="{fragment}"', target.read_text(encoding="utf-8"))
            linked.append(target)
        names = {path.name for path in linked}
        self.assertIn("ANSWER_TERMS.md", names)
        self.assertIn("BLANK_SHEET.md", names)
        self.assertIn("QUESTION_CHECK.md", names)
        blank = next(path for path in linked if path.name == "BLANK_SHEET.md")
        self.assertRegex(blank.read_text(encoding="utf-8"), r"全部 \*\*\d+\*\* 题")

    def test_export_from_page_has_no_judge_fields(self) -> None:
        self.assertIn(_COMMAND, self.page)
        result = subprocess.run(
            _COMMAND.split(),
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b"")
        text = result.stdout.decode("utf-8")
        self.assertNotIn("Traceback", text)
        self.assertNotIn(str(ROOT), text)
        payload = json.loads(text)
        self.assertEqual(set(payload), {"ok", "cards", "count"})
        self.assertIs(payload["ok"], True)
        cards = payload["cards"]
        self.assertEqual(payload["count"], len(cards))
        blank = (PAGE.parent / "BLANK_SHEET.md").read_text(encoding="utf-8")
        published = re.search(r"全部 \*\*(\d+)\*\* 题", blank)
        self.assertIsNotNone(published)
        self.assertEqual(payload["count"], int(published.group(1)))
        keys: set[str] = set()
        _walk_keys(payload, keys)
        self.assertTrue(_JUDGE_KEYS.isdisjoint(keys))
        for card in cards:
            self.assertTrue(set(card) <= _CARD_KEYS)
            for ref in card["evidence_refs"]:
                self.assertTrue(set(ref) <= _REF_KEYS)
                if "path" in ref:
                    self.assertTrue(_relative_repo_path(ref["path"]))
                if "commit" in ref:
                    self.assertEqual(len(ref["commit"]), 40)
                locator = ref.get("locator")
                if locator is not None:
                    self.assertTrue(
                        locator.startswith(("https://", "http://", "synthetic://"))
                    )

    def test_invented_missing_ref_and_synthetic_source(self) -> None:
        pebble_commit = "0123456789abcdef0123456789abcdef01234567"
        missing = source_stop({"ref_id": "PEBBLE-BARE", "kind": "pebble"})
        synthetic = source_stop({
            "ref_id": "PEBBLE-GAP",
            "kind": "pebble",
            "locator": "synthetic://pebble/gap",
            "path": "pebble/gap",
            "commit": pebble_commit,
        })
        unread = source_stop(
            {"ref_id": "PEBBLE-URL", "locator": "https://example.invalid/pebble"},
            receipt_read=False,
        )
        failed_blob = source_stop(
            {"ref_id": "PEBBLE-BLOB", "commit": pebble_commit, "path": "pebble/notes.txt"},
            blob_exit=128,
            receipt_read=True,
        )
        pattern = source_stop(
            {"ref_id": "PEBBLE-URL", "locator": "http://example.invalid/pebble"},
            receipt_read=True,
            original_prints_literal=False,
            vocabulary_published=True,
        )
        unpublished = source_stop(
            {"ref_id": "PEBBLE-WORD", "commit": pebble_commit, "path": "pebble/notes.txt"},
            blob_exit=0,
            original_prints_literal=True,
            vocabulary_published=False,
        )
        absolute = source_stop(
            {
                "ref_id": "PEBBLE-ABS",
                "commit": pebble_commit,
                "path": "/tmp/pebble-private.csv",
            },
            blob_exit=0,
            original_prints_literal=True,
        )
        parent = source_stop(
            {"ref_id": "PEBBLE-DOT", "commit": pebble_commit, "path": "pebble/../notes.txt"},
            blob_exit=0,
        )
        held = source_stop(
            {"ref_id": "PEBBLE-HELD", "commit": pebble_commit, "path": "pebble/notes.txt"},
            blob_exit=0,
            original_prints_literal=True,
            vocabulary_published=True,
        )
        cases = {
            "missing": missing,
            "synthetic": synthetic,
            "unread": unread,
            "failed_blob": failed_blob,
            "pattern": pattern,
            "unpublished": unpublished,
            "absolute": absolute,
            "parent": parent,
        }
        self.assertEqual(missing["layer"], "card_without_address")
        self.assertEqual(synthetic["layer"], "synthetic_gap")
        self.assertEqual(unread["layer"], "public_receipt")
        self.assertEqual(failed_blob["layer"], "versioned_file")
        self.assertEqual(pattern["layer"], "format_known_original_unavailable")
        self.assertEqual(unpublished["layer"], "vocabulary_unpublished")
        self.assertEqual(absolute["layer"], "card_without_address")
        self.assertEqual(parent["layer"], "card_without_address")
        for name, got in cases.items():
            self.assertTrue(got["keep_blank"], name)
            self.assertIsNone(got["value"], name)
            self.assertFalse(got["use_worktree"], name)
        blob = json.dumps(cases, ensure_ascii=False)
        self.assertNotIn("pebble-private", blob)
        self.assertNotIn("synthetic://pebble/gap", blob)
        self.assertIsNone(held["value"])
        self.assertFalse(held["keep_blank"])
        self.assertFalse(held["use_worktree"])
        self.assertNotIn("pebble-literal", json.dumps(held))


if __name__ == "__main__":
    unittest.main()
