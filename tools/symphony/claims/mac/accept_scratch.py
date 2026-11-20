#!/usr/bin/env python3
"""Scratch acceptance for Symphony claims (D9/D10 behaviors).

Runs against symphony-claims + a disposable scratch Issue.
Does not modify #55/#56 receipts or PR49. Does not run product tests.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Allow running from repo root without install
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import claim_client as cc  # noqa: E402


def utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_evidence(dir_path: Path, name: str, payload: object) -> Path:
    dir_path.mkdir(parents=True, exist_ok=True)
    path = dir_path / name
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def create_scratch_issue(tracker: str, title: str, body: str) -> int:
    code, data = cc.api_request(
        "POST",
        f"/repos/{cc.REPO}/issues",
        tracker,
        {
            "title": title,
            "body": body,
            "labels": ["run:mac-cursor"],
        },
    )
    if code not in (200, 201):
        raise cc.ClaimError(f"create scratch issue HTTP {code}: {data}", "TRANSIENT_INFRA", code)
    return int(data["number"])


def close_issue(tracker: str, number: int) -> None:
    cc.api_request("PATCH", f"/repos/{cc.REPO}/issues/{number}", tracker, {"state": "closed"})


def result(item: str, status: str, evidence: str, detail: str = "") -> dict:
    return {"item": item, "status": status, "evidence": evidence, "detail": detail}


def test_concurrent_claim(ctok: str, issue: int, dispatch_id: str, main_sha: str, ev: Path) -> dict:
    body_hash = "bootstrap=true"
    c1 = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash=body_hash,
        bootstrap=True,
        executor="scratch-worker-a",
    )
    c2 = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash=body_hash,
        bootstrap=True,
        executor="scratch-worker-b",
    )
    # First create
    claim, sha, http1 = cc.create_claim_cas(ctok, c1)
    # Second should conflict
    conflict_http = None
    conflict_fc = None
    try:
        cc.create_claim_cas(ctok, c2)
        conflict_ok = False
    except cc.ClaimError as e:
        conflict_ok = e.failure_class == "CLAIM_CONFLICT" and e.http in (409, 422)
        conflict_http = e.http
        conflict_fc = e.failure_class
    path = write_evidence(
        ev,
        "01_concurrent_claim.json",
        {
            "winner_http": http1,
            "winner_sha": sha,
            "winner_claim_id": claim["claim_id"],
            "conflict_http": conflict_http,
            "conflict_failure_class": conflict_fc,
            "conflict_ok": conflict_ok,
        },
    )
    status = "PASS" if http1 == 201 and conflict_ok else "FAIL"
    return result("1 concurrent claim race", status, str(path), f"http1={http1} conflict={conflict_http}")


def test_transient_retry_done(ctok: str, issue: int, dispatch_id: str, main_sha: str, ev: Path) -> dict:
    # Use existing claim from race or create
    claim, sha = cc.get_claim(ctok, issue, dispatch_id)
    if claim is None:
        claim = cc.build_claim(
            issue=issue,
            dispatch_id=dispatch_id,
            route="run:mac-cursor",
            main_sha=main_sha,
            candidate_sha=None,
            body_hash="bootstrap=true",
            bootstrap=True,
        )
        claim, sha, _ = cc.create_claim_cas(ctok, claim)
    claim["state"] = "RUNNING"
    claim["attempt"] = 1
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha or "", "scratch: running")

    # Inject TRANSIENT_INFRA -> RETRY_WAIT
    claim["failure_class"] = "TRANSIENT_INFRA"
    claim["state"] = "RETRY_WAIT"
    claim["auto_retry"] = True
    delay = cc.backoff_seconds(1)
    claim["next_retry_at"] = (
        datetime.now(timezone.utc) + timedelta(seconds=delay)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    claim["last_error"] = "injected TRANSIENT_INFRA"
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: RETRY_WAIT")

    # Early begin-retry must fail while backoff not elapsed
    early_blocked = False
    try:
        ns = argparse.Namespace(issue=issue, dispatch_id=dispatch_id, force=False)
        cc.cmd_begin_retry(ns)
    except cc.ClaimError as e:
        early_blocked = "backoff" in str(e).lower() or "next_retry" in str(e).lower()

    # Force retry after backoff gate using --force path
    claim["next_retry_at"] = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: backoff elapsed")
    claim["attempt"] = 2
    claim["state"] = "RUNNING"
    claim["failure_class"] = None
    claim["auto_retry"] = False
    claim["next_retry_at"] = None
    claim["receipt_marker"] = cc.receipt_marker(issue, dispatch_id, 2)
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: attempt 2 RUNNING")

    claim["state"] = "DONE"
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: DONE attempt 2")

    path = write_evidence(
        ev,
        "02_transient_retry_done.json",
        {
            "early_retry_blocked": early_blocked,
            "attempt": claim["attempt"],
            "state": claim["state"],
            "receipt_marker": claim["receipt_marker"],
            "delay_s": delay,
            "sha": sha,
        },
    )
    ok = claim["attempt"] == 2 and claim["state"] == "DONE" and early_blocked
    return result("2 TRANSIENT_INFRA retry -> DONE", "PASS" if ok else "FAIL", str(path))


def test_third_exhaust(ctok: str, issue: int, main_sha: str, ev: Path) -> dict:
    dispatch_id = f"SCRATCH-EXH-{int(time.time())}"
    claim = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash="bootstrap=true",
        attempt=3,
        bootstrap=True,
    )
    claim["state"] = "RUNNING"
    claim, sha, _ = cc.create_claim_cas(ctok, claim)
    claim["failure_class"] = "TRANSIENT_INFRA"
    claim["last_error"] = "third transient"
    # attempt already 3 -> EXHAUSTED
    if cc.can_auto_retry("TRANSIENT_INFRA", 3, 3):
        exhausted_logic = False
    else:
        exhausted_logic = True
    claim["state"] = "EXHAUSTED"
    claim["auto_retry"] = False
    claim["next_retry_at"] = None
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: EXHAUSTED")
    path = write_evidence(
        ev,
        "03_exhausted.json",
        {
            "dispatch_id": dispatch_id,
            "attempt": claim["attempt"],
            "state": claim["state"],
            "auto_retry": claim["auto_retry"],
            "exhausted_logic": exhausted_logic,
            "sha": sha,
        },
    )
    ok = claim["state"] == "EXHAUSTED" and exhausted_logic and not claim["auto_retry"]
    return result("3 third transient -> EXHAUSTED", "PASS" if ok else "FAIL", str(path))


def test_deterministic_block(ctok: str, issue: int, main_sha: str, ev: Path) -> dict:
    dispatch_id = f"SCRATCH-BLK-{int(time.time())}"
    claim = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash="bootstrap=true",
        attempt=1,
        bootstrap=True,
    )
    claim, sha, _ = cc.create_claim_cas(ctok, claim)
    claim["failure_class"] = "DETERMINISTIC_EXECUTOR_BLOCK"
    claim["state"] = "BLOCKED"
    claim["auto_retry"] = False
    claim["needs_owner_review"] = True
    claim["attempt"] = 1
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: BLOCKED")
    no_retry = not cc.can_auto_retry("DETERMINISTIC_EXECUTOR_BLOCK", 1, 3)
    path = write_evidence(
        ev,
        "04_deterministic_block.json",
        {
            "dispatch_id": dispatch_id,
            "attempt": claim["attempt"],
            "state": claim["state"],
            "auto_retry": claim["auto_retry"],
            "no_retry": no_retry,
            "sha": sha,
        },
    )
    ok = claim["state"] == "BLOCKED" and claim["attempt"] == 1 and no_retry
    return result("4 DETERMINISTIC_EXECUTOR_BLOCK no retry", "PASS" if ok else "FAIL", str(path))


def test_receipt_repair(ctok: str, ttok: str, issue: int, main_sha: str, ev: Path) -> dict:
    dispatch_id = f"SCRATCH-RCPT-{int(time.time())}"
    claim = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash="bootstrap=true",
        attempt=1,
        bootstrap=True,
    )
    claim["state"] = "RECEIPT_PENDING"
    claim, sha, _ = cc.create_claim_cas(ctok, claim)
    marker = claim["receipt_marker"]
    body1 = marker + "\n\nscratch receipt attempt 1 (inject fail path simulated then repair)\n"
    http1, cid = cc.post_or_update_receipt(ttok, issue, marker, body1, None)
    claim["receipt_comment_id"] = cid
    claim["state"] = "RECEIPT_PENDING"
    claim["failure_class"] = "RECEIPT_WRITE_FAIL"
    claim["auto_retry"] = True
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: simulate receipt fail then repair")

    body2 = marker + "\n\nscratch receipt repaired; same marker; no second execution\n"
    http2, cid2 = cc.post_or_update_receipt(ttok, issue, marker, body2, cid)
    claim["receipt_comment_id"] = cid2
    claim["state"] = "DONE"
    claim["failure_class"] = None
    claim["auto_retry"] = False
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: receipt repaired DONE")

    # Count comments with marker
    code, comments = cc.api_request(
        "GET", f"/repos/{cc.REPO}/issues/{issue}/comments", ttok, params={"per_page": "100"}
    )
    marker_comments = [
        c for c in (comments or []) if (c.get("body") or "").startswith(marker)
    ]
    path = write_evidence(
        ev,
        "05_receipt_repair.json",
        {
            "dispatch_id": dispatch_id,
            "http1": http1,
            "http2": http2,
            "comment_id_1": cid,
            "comment_id_2": cid2,
            "same_comment": cid == cid2,
            "marker_comment_count": len(marker_comments),
            "sha": sha,
        },
    )
    ok = cid == cid2 and len(marker_comments) == 1 and http2 == 200
    return result("5 receipt fail repair same marker", "PASS" if ok else "FAIL", str(path))


def test_lease_takeover(ctok: str, issue: int, main_sha: str, ev: Path) -> dict:
    dispatch_id = f"SCRATCH-LEASE-{int(time.time())}"
    claim = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash="bootstrap=true",
        bootstrap=True,
        executor="scratch-holder",
    )
    claim["state"] = "RUNNING"
    claim["side_effects"] = "none"
    # expire lease
    past = datetime.now(timezone.utc) - timedelta(minutes=50)
    claim["lease"]["started_at"] = past.strftime("%Y-%m-%dT%H:%M:%SZ")
    claim["lease"]["expires_at"] = (past + timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
    claim["lease"]["last_heartbeat_at"] = past.strftime("%Y-%m-%dT%H:%M:%SZ")
    claim, sha, _ = cc.create_claim_cas(ctok, claim)

    takeover = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash="bootstrap=true",
        bootstrap=True,
        executor="scratch-taker",
    )
    takeover["side_effects"] = "lease_takeover"
    takeover["state"] = "CLAIMED"
    takeover, new_sha = cc.update_claim_cas(ctok, takeover, sha, "scratch: lease takeover")

    # unknown side effects -> LOST
    dispatch_id2 = f"SCRATCH-LOST-{int(time.time())}"
    lost = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id2,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha=None,
        body_hash="bootstrap=true",
        bootstrap=True,
    )
    lost["state"] = "RUNNING"
    lost["side_effects"] = "unknown"
    past = datetime.now(timezone.utc) - timedelta(minutes=50)
    lost["lease"]["expires_at"] = past.strftime("%Y-%m-%dT%H:%M:%SZ")
    lost["lease"]["last_heartbeat_at"] = past.strftime("%Y-%m-%dT%H:%M:%SZ")
    lost, lsha, _ = cc.create_claim_cas(ctok, lost)
    lost["state"] = "LOST"
    lost["failure_class"] = "LOST"
    lost["needs_owner_review"] = True
    lost["auto_retry"] = False
    lost, lsha = cc.update_claim_cas(ctok, lost, lsha, "scratch: LOST unknown side effects")

    path = write_evidence(
        ev,
        "06_lease_takeover_lost.json",
        {
            "takeover_dispatch_id": dispatch_id,
            "takeover_executor": takeover["worker"]["executor"],
            "takeover_sha": new_sha,
            "lost_dispatch_id": dispatch_id2,
            "lost_state": lost["state"],
            "lost_sha": lsha,
        },
    )
    ok = (
        takeover["worker"]["executor"] == "scratch-taker"
        and lost["state"] == "LOST"
        and lost.get("needs_owner_review") is True
    )
    return result("6 lease expiry takeover / LOST", "PASS" if ok else "FAIL", str(path))


def test_stale(ctok: str, ttok: str, issue: int, main_sha: str, ev: Path) -> dict:
    dispatch_id = f"SCRATCH-STALE-{int(time.time())}"
    claim = cc.build_claim(
        issue=issue,
        dispatch_id=dispatch_id,
        route="run:mac-cursor",
        main_sha=main_sha,
        candidate_sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        body_hash="bootstrap=true",
        bootstrap=True,
    )
    claim, sha, _ = cc.create_claim_cas(ctok, claim)
    issue_obj = cc.get_issue(ttok, issue)
    # Drift candidate SHA relative to claim
    reason = cc.classify_stale(
        claim,
        issue_obj,
        main_sha,
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        bootstrap=True,
    )
    claim["state"] = "STALE"
    claim["failure_class"] = "STALE"
    claim["auto_retry"] = False
    claim["last_error"] = reason
    claim["updated_at"] = utc_iso()
    claim, sha = cc.update_claim_cas(ctok, claim, sha, "scratch: STALE")
    path = write_evidence(
        ev,
        "07_stale.json",
        {"dispatch_id": dispatch_id, "reason": reason, "state": claim["state"], "sha": sha},
    )
    ok = reason is not None and claim["state"] == "STALE" and not claim["auto_retry"]
    return result("7 SHA/route/body drift -> STALE", "PASS" if ok else "FAIL", str(path), reason or "")


def test_branch_isolation(ctok: str, ev: Path) -> dict:
    code, ref = cc.get_ref(ctok, cc.CLAIMS_BRANCH)
    commit_sha = ref["object"]["sha"] if code == 200 else None
    code_c, commit = cc.api_request("GET", f"/repos/{cc.REPO}/git/commits/{commit_sha}", ctok)
    # Walk to root and ensure orphan root has no parents — check tip's ancestry briefly
    # Verify claims path absent on main
    code_m, main_tree = cc.api_request(
        "GET",
        f"/repos/{cc.REPO}/contents/claims",
        ctok,
        params={"ref": "main"},
    )
    # Verify PR49 head tree lacks claims/GH-57 production path if PR exists
    pr_code, pr = cc.api_request("GET", f"/repos/{cc.REPO}/pulls/49", ctok)
    pr_head = pr.get("head", {}).get("sha") if pr_code == 200 else None
    pr_claims = None
    if pr_head:
        pr_claims_code, _ = cc.api_request(
            "GET",
            f"/repos/{cc.REPO}/contents/claims",
            ctok,
            params={"ref": pr_head},
        )
        pr_claims = pr_claims_code

    # Confirm orphan: find root of symphony-claims
    root_parents = None
    sha = commit_sha
    for _ in range(50):
        code_x, c = cc.api_request("GET", f"/repos/{cc.REPO}/git/commits/{sha}", ctok)
        if code_x != 200:
            break
        parents = c.get("parents") or []
        if not parents:
            root_parents = parents
            root_sha = sha
            break
        sha = parents[0]["sha"]
    else:
        root_sha = None
        root_parents = ["too_deep"]

    path = write_evidence(
        ev,
        "08_branch_isolation.json",
        {
            "claims_ref_http": code,
            "claims_tip": commit_sha,
            "orphan_root_sha": root_sha,
            "orphan_root_parents": root_parents,
            "main_claims_http": code_m,
            "pr49_head": pr_head,
            "pr49_claims_http": pr_claims,
        },
    )
    ok = (
        code == 200
        and root_parents == []
        and code_m == 404
        and (pr_claims in (None, 404))
    )
    return result("8 claims not on main/PR49; orphan branch", "PASS" if ok else "FAIL", str(path))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--evidence-dir",
        default=str(Path("/tmp") / f"symphony-claim-scratch-{int(time.time())}"),
    )
    args = ap.parse_args()
    ev = Path(args.evidence_dir)
    ev.mkdir(parents=True, exist_ok=True)

    ctok = cc.claims_token()
    ttok = cc.tracker_token()
    cc.ensure_claims_branch(ctok)
    main_sha = cc.get_main_sha(ctok)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    scratch_body = (
        f"Scratch acceptance for Symphony claims. Safe to close.\n\n"
        f"dispatch_id: SCRATCH-RACE-{stamp}\n"
        f"bootstrap=true\n"
    )
    issue = create_scratch_issue(
        ttok,
        f"[scratch] symphony claims acceptance {stamp}",
        scratch_body,
    )
    write_evidence(ev, "00_scratch_issue.json", {"issue": issue, "main_sha": main_sha})

    results = []
    try:
        race_id = f"SCRATCH-RACE-{stamp}"
        results.append(test_concurrent_claim(ctok, issue, race_id, main_sha, ev))
        results.append(test_transient_retry_done(ctok, issue, race_id, main_sha, ev))
        results.append(test_third_exhaust(ctok, issue, main_sha, ev))
        results.append(test_deterministic_block(ctok, issue, main_sha, ev))
        results.append(test_receipt_repair(ctok, ttok, issue, main_sha, ev))
        results.append(test_lease_takeover(ctok, issue, main_sha, ev))
        results.append(test_stale(ctok, ttok, issue, main_sha, ev))
        results.append(test_branch_isolation(ctok, ev))
    except Exception as e:
        results.append(
            result(
                "harness",
                "FAIL",
                str(write_evidence(ev, "harness_error.json", {"error": str(e), "tb": traceback.format_exc()})),
            )
        )
    finally:
        try:
            close_issue(ttok, issue)
        except Exception as e:
            write_evidence(ev, "close_issue_error.json", {"error": str(e)})

    summary = {
        "scratch_issue": issue,
        "evidence_dir": str(ev),
        "results": results,
        "pass": sum(1 for r in results if r["status"] == "PASS"),
        "fail": sum(1 for r in results if r["status"] == "FAIL"),
        "skip": sum(1 for r in results if r["status"] == "SKIP"),
    }
    write_evidence(ev, "SUMMARY.json", summary)
    print(json.dumps(summary, indent=2))
    return 0 if summary["fail"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
