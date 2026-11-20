#!/usr/bin/env python3
"""Mac Symphony / Cursor atomic claim client (same-repo symphony-claims)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

REPO = "leopold1989/indigit-cat"
CLAIMS_BRANCH = "symphony-claims"
SCHEMA = "indigit.symphony.claim/v1"
API = "https://api.github.com"
LEASE_TTL_S = 2700
HEARTBEAT_S = 300
MAX_MISSED_HEARTBEATS = 3
MAX_ATTEMPTS = 3
BACKOFF_S = (60, 300)
MAX_CAS_LOCK = 2
MAX_RECEIPT_RETRIES = 3
TERMINAL = frozenset(
    {
        "DONE",
        "BLOCKED",
        "FAIL",
        "STALE",
        "LOST",
        "EXHAUSTED",
        "CANCELLED",
    }
)
NO_AUTO_RETRY = frozenset(
    {
        "DETERMINISTIC_EXECUTOR_BLOCK",
        "VALIDATION_FAIL",
        "STALE",
        "CANCELLED",
        "LOST",
    }
)


class ClaimError(Exception):
    def __init__(self, message: str, failure_class: str = "VALIDATION_FAIL", http: int | None = None):
        super().__init__(message)
        self.failure_class = failure_class
        self.http = http


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_iso(dt: Optional[datetime] = None) -> str:
    return (dt or utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    return datetime.fromisoformat(s)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def mask_secrets(text: str) -> str:
    return re.sub(r"(github_pat_|gh[pous]_)[A-Za-z0-9_]+", r"\1***", text)


def read_keychain(service: str) -> Optional[str]:
    user = subprocess.check_output(["/usr/bin/id", "-un"], text=True).strip()
    try:
        out = subprocess.check_output(
            ["/usr/bin/security", "find-generic-password", "-a", user, "-s", service, "-w"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return out.strip() or None
    except subprocess.CalledProcessError:
        return None


def claims_token() -> str:
    tok = os.environ.get("INDIGIT_CLAIM_TOKEN") or read_keychain("indigit-cat-symphony-claims")
    if not tok:
        raise ClaimError(
            "missing indigit-cat-symphony-claims token",
            "DETERMINISTIC_EXECUTOR_BLOCK",
        )
    return tok


def tracker_token() -> str:
    tok = (
        os.environ.get("INDIGIT_TRACKER_TOKEN")
        or os.environ.get("GH_TOKEN")
        or os.environ.get("GITHUB_TOKEN")
        or read_keychain("indigit-cat-symphony-github")
    )
    if not tok:
        raise ClaimError("missing tracker token", "DETERMINISTIC_EXECUTOR_BLOCK")
    return tok


def api_request(
    method: str,
    path: str,
    token: str,
    body: Any = None,
    params: Optional[dict[str, str]] = None,
) -> tuple[int, Any]:
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "indigit-symphony-claim-client",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            code = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read()
        code = e.code
    if not raw:
        return code, None
    try:
        return code, json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        return code, {"raw": raw.decode("utf-8", errors="replace")}


def claim_path(issue: int, dispatch_id: str) -> str:
    return f"claims/GH-{issue}-{dispatch_id}.json"


def worker_info(executor: str = "mac-cursor-cli") -> dict[str, str]:
    host = platform.node().split(".")[0]
    try:
        host = subprocess.check_output(
            ["scutil", "--get", "LocalHostName"], text=True, stderr=subprocess.DEVNULL
        ).strip() or host
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    version = "unknown"
    for cmd in (["agent", "--version"], ["cursor", "--version"]):
        try:
            version = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL).strip().splitlines()[0]
            break
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
    return {
        "host": host,
        "os": f"{platform.system()} {platform.release()}",
        "executor": executor,
        "version": version,
        "session_id": os.environ.get("CURSOR_CONVERSATION_ID")
        or os.environ.get("INDIGIT_SESSION_ID")
        or "unknown",
        "model": os.environ.get("CURSOR_MODEL") or os.environ.get("INDIGIT_MODEL") or "unknown",
        "effort": os.environ.get("CURSOR_EFFORT") or os.environ.get("INDIGIT_EFFORT") or "unknown",
    }


def new_lease(now: Optional[datetime] = None) -> dict[str, Any]:
    now = now or utc_now()
    return {
        "started_at": utc_iso(now),
        "expires_at": utc_iso(now + timedelta(seconds=LEASE_TTL_S)),
        "ttl_seconds": LEASE_TTL_S,
        "heartbeat_interval_seconds": HEARTBEAT_S,
        "last_heartbeat_at": utc_iso(now),
        "missed_heartbeats": 0,
    }


def receipt_marker(issue: int, dispatch_id: str, attempt: int, max_attempts: int = MAX_ATTEMPTS) -> str:
    return f"[symphony-claim-mac-cursor GH-{issue} {dispatch_id} attempt={attempt}/{max_attempts}]"


def get_ref(token: str, ref: str) -> tuple[int, Any]:
    return api_request("GET", f"/repos/{REPO}/git/ref/heads/{ref}", token)


def get_main_sha(token: str) -> str:
    code, data = get_ref(token, "main")
    if code != 200:
        raise ClaimError(f"main ref HTTP {code}", "TRANSIENT_INFRA", code)
    return data["object"]["sha"]


def ensure_claims_branch(token: str) -> dict[str, Any]:
    code, data = get_ref(token, CLAIMS_BRANCH)
    if code == 200:
        return {"created": False, "sha": data["object"]["sha"], "ref": data}
    if code != 404:
        raise ClaimError(f"symphony-claims ref HTTP {code}", "TRANSIENT_INFRA", code)

    readme = (
        "# symphony-claims\n\n"
        "Orphan branch for indigit-cat Symphony atomic claims.\n"
        "Do not merge into main. Claims live under claims/.\n"
    )
    code, blob = api_request(
        "POST",
        f"/repos/{REPO}/git/blobs",
        token,
        {"content": readme, "encoding": "utf-8"},
    )
    if code not in (200, 201):
        raise ClaimError(f"blob create HTTP {code}", "TRANSIENT_INFRA", code)
    code, tree = api_request(
        "POST",
        f"/repos/{REPO}/git/trees",
        token,
        {
            "tree": [
                {
                    "path": "README.md",
                    "mode": "100644",
                    "type": "blob",
                    "sha": blob["sha"],
                }
            ]
        },
    )
    if code not in (200, 201):
        raise ClaimError(f"tree create HTTP {code}", "TRANSIENT_INFRA", code)
    code, commit = api_request(
        "POST",
        f"/repos/{REPO}/git/commits",
        token,
        {
            "message": "chore(claims): bootstrap orphan symphony-claims branch",
            "tree": tree["sha"],
            "parents": [],
        },
    )
    if code not in (200, 201):
        raise ClaimError(f"commit create HTTP {code}", "TRANSIENT_INFRA", code)
    if commit.get("parents"):
        raise ClaimError("orphan commit unexpectedly has parents", "VALIDATION_FAIL")
    code, ref = api_request(
        "POST",
        f"/repos/{REPO}/git/refs",
        token,
        {"ref": f"refs/heads/{CLAIMS_BRANCH}", "sha": commit["sha"]},
    )
    if code in (409, 422):
        # raced: re-read
        code2, data2 = get_ref(token, CLAIMS_BRANCH)
        if code2 == 200:
            return {"created": False, "sha": data2["object"]["sha"], "ref": data2, "race": True}
        raise ClaimError(f"ref create conflict HTTP {code}", "CLAIM_CONFLICT", code)
    if code not in (200, 201):
        raise ClaimError(f"ref create HTTP {code}", "TRANSIENT_INFRA", code)
    return {"created": True, "sha": commit["sha"], "ref": ref}


def get_claim(token: str, issue: int, dispatch_id: str) -> tuple[Optional[dict], Optional[str]]:
    path = claim_path(issue, dispatch_id)
    code, data = api_request(
        "GET",
        f"/repos/{REPO}/contents/{path}",
        token,
        params={"ref": CLAIMS_BRANCH},
    )
    if code == 404:
        return None, None
    if code != 200:
        raise ClaimError(f"get claim HTTP {code}", "TRANSIENT_INFRA", code)
    content = base64.b64decode(data["content"]).decode("utf-8")
    return json.loads(content), data["sha"]


def put_claim(
    token: str,
    issue: int,
    dispatch_id: str,
    claim: dict[str, Any],
    sha: Optional[str],
    message: str,
) -> tuple[int, Any]:
    path = claim_path(issue, dispatch_id)
    payload: dict[str, Any] = {
        "message": message,
        "content": base64.b64encode(
            (json.dumps(claim, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        ).decode("ascii"),
        "branch": CLAIMS_BRANCH,
    }
    if sha is not None:
        payload["sha"] = sha
    return api_request("PUT", f"/repos/{REPO}/contents/{path}", token, payload)


def create_claim_cas(token: str, claim: dict[str, Any]) -> tuple[dict[str, Any], str, int]:
    code, data = put_claim(
        token,
        claim["issue"],
        claim["dispatch_id"],
        claim,
        None,
        f"claim: create GH-{claim['issue']} {claim['dispatch_id']}",
    )
    if code in (409, 422):
        raise ClaimError(f"CLAIM_CONFLICT HTTP {code}", "CLAIM_CONFLICT", code)
    if code not in (200, 201):
        raise ClaimError(f"create claim HTTP {code}: {data}", "TRANSIENT_INFRA", code)
    return claim, data["content"]["sha"], code


def update_claim_cas(
    token: str,
    claim: dict[str, Any],
    sha: str,
    message: str,
    max_retries: int = MAX_CAS_LOCK,
) -> tuple[dict[str, Any], str]:
    cur = claim
    cur_sha = sha
    last_err: Optional[ClaimError] = None
    for _ in range(max_retries + 1):
        code, data = put_claim(
            token, cur["issue"], cur["dispatch_id"], cur, cur_sha, message
        )
        if code in (200, 201):
            return cur, data["content"]["sha"]
        if code in (409, 422):
            latest, latest_sha = get_claim(token, cur["issue"], cur["dispatch_id"])
            if latest is None or latest_sha is None:
                raise ClaimError("claim vanished during CAS", "TRANSIENT_INFRA", code)
            # caller may merge; default: abort if different holder on active lease
            last_err = ClaimError(f"CAS conflict HTTP {code}", "CLAIM_CONFLICT", code)
            cur_sha = latest_sha
            # keep attempting only if we still own it
            if latest.get("claim_id") != cur.get("claim_id"):
                raise last_err
            cur = {**latest, **{k: v for k, v in cur.items() if k != "lease" or True}}
            # prefer our intended fields over stale
            for k, v in claim.items():
                if k != "claim_id":
                    cur[k] = v
            continue
        raise ClaimError(f"update claim HTTP {code}", "TRANSIENT_INFRA", code)
    assert last_err is not None
    raise last_err


def get_issue(token: str, issue: int) -> dict[str, Any]:
    code, data = api_request("GET", f"/repos/{REPO}/issues/{issue}", token)
    if code != 200:
        raise ClaimError(f"get issue HTTP {code}", "TRANSIENT_INFRA", code)
    return data


def unique_run_route(labels: list[str]) -> Optional[str]:
    routes = [x for x in labels if x.startswith("run:")]
    if len(routes) != 1:
        return None
    return routes[0]


def parse_dispatch_id(body: str) -> Optional[str]:
    for pattern in (
        r"(?im)^[ \t]*dispatch_id[ \t]*[:=][ \t]*([A-Za-z0-9._-]+)[ \t]*$",
        r"(?im)^[ \t]*`dispatch_id=([A-Za-z0-9._-]+)`[ \t]*$",
    ):
        m = re.search(pattern, body or "")
        if m:
            return m.group(1)
    return None


def parse_candidate_sha(body: str) -> Optional[str]:
    m = re.search(
        r"(?im)^[ \t]*(?:candidate(?:_sha)?|Input SHA|PR head)[ \t]*:[ \t]*`?([0-9a-f]{40})`?",
        body or "",
    )
    return m.group(1) if m else None


def issue_from_cwd(cwd: Optional[str] = None) -> int:
    name = os.path.basename(os.path.abspath(cwd or os.getcwd()))
    m = re.match(r"^GH-(\d+)", name)
    if not m:
        # Symphony may sanitize; try GH_57 style
        m = re.match(r"^GH[_-](\d+)", name)
    if not m:
        raise ClaimError(f"cannot parse issue from cwd basename {name!r}", "VALIDATION_FAIL")
    return int(m.group(1))


def build_claim(
    *,
    issue: int,
    dispatch_id: str,
    route: str,
    main_sha: str,
    candidate_sha: Optional[str],
    body_hash: str,
    attempt: int = 1,
    bootstrap: bool = False,
    executor: str = "mac-cursor-cli",
) -> dict[str, Any]:
    now = utc_now()
    return {
        "schema": SCHEMA,
        "dispatch_id": dispatch_id,
        "issue": issue,
        "issue_body_sha256": body_hash,
        "route": route,
        "main_sha": main_sha,
        "candidate_sha": candidate_sha,
        "claim_id": f"GH-{issue}-{dispatch_id}-{utc_iso(now)}-{os.getpid()}",
        "worker": worker_info(executor),
        "state": "CLAIMED",
        "attempt": attempt,
        "max_attempts": MAX_ATTEMPTS,
        "failure_class": None,
        "auto_retry": False,
        "lease": new_lease(now),
        "next_retry_at": None,
        "receipt_marker": receipt_marker(issue, dispatch_id, attempt),
        "receipt_comment_id": None,
        "side_effects": "none",
        "last_error": None,
        "updated_at": utc_iso(now),
        **({"bootstrap": True} if bootstrap else {}),
    }


def classify_stale(
    claim: dict[str, Any],
    issue: dict[str, Any],
    main_sha: str,
    candidate_sha: Optional[str],
    bootstrap: bool = False,
) -> Optional[str]:
    labels = [x["name"] for x in issue.get("labels", [])]
    route = unique_run_route(labels)
    if route is None:
        return "unique run: label missing or ambiguous"
    if route != claim.get("route"):
        return f"route changed {claim.get('route')} -> {route}"
    if main_sha != claim.get("main_sha"):
        return f"main_sha changed {claim.get('main_sha')} -> {main_sha}"
    if candidate_sha != claim.get("candidate_sha"):
        return f"candidate_sha changed {claim.get('candidate_sha')} -> {candidate_sha}"
    if not bootstrap and claim.get("issue_body_sha256") != "bootstrap=true":
        body_hash = sha256_text(issue.get("body") or "")
        if body_hash != claim.get("issue_body_sha256"):
            return "issue body hash changed"
    return None


def lease_expired(claim: dict[str, Any], now: Optional[datetime] = None) -> bool:
    now = now or utc_now()
    return parse_iso(claim["lease"]["expires_at"]) <= now


def missed_heartbeat_lost(claim: dict[str, Any], now: Optional[datetime] = None) -> bool:
    now = now or utc_now()
    last = parse_iso(claim["lease"]["last_heartbeat_at"])
    missed = int((now - last).total_seconds() // HEARTBEAT_S)
    return missed >= MAX_MISSED_HEARTBEATS


def can_auto_retry(failure_class: str, attempt: int, max_attempts: int = MAX_ATTEMPTS) -> bool:
    if failure_class in NO_AUTO_RETRY:
        return False
    if failure_class == "RECEIPT_WRITE_FAIL":
        return True  # receipt-only; does not bump attempt
    if failure_class != "TRANSIENT_INFRA":
        return False
    return attempt < max_attempts


def backoff_seconds(attempt: int) -> int:
    # attempt is the failed attempt number (1 -> 60s, 2 -> 300s)
    idx = min(max(attempt - 1, 0), len(BACKOFF_S) - 1)
    return BACKOFF_S[idx]


def remove_dispatch_ready(tracker: str, issue: int) -> int:
    code, _ = api_request(
        "DELETE",
        f"/repos/{REPO}/issues/{issue}/labels/{urllib.parse.quote('dispatch:ready')}",
        tracker,
    )
    return code


def post_or_update_receipt(
    tracker: str,
    issue: int,
    marker: str,
    body: str,
    comment_id: Optional[int],
) -> tuple[int, int]:
    """Return (http_code, comment_id). Retries up to MAX_RECEIPT_RETRIES."""
    last_code = 0
    for i in range(MAX_RECEIPT_RETRIES):
        if comment_id:
            code, data = api_request(
                "PATCH",
                f"/repos/{REPO}/issues/comments/{comment_id}",
                tracker,
                {"body": body},
            )
            if code == 200:
                return code, comment_id
            last_code = code
        else:
            # find existing marker
            code, comments = api_request(
                "GET",
                f"/repos/{REPO}/issues/{issue}/comments",
                tracker,
                params={"per_page": "100"},
            )
            if code == 200 and isinstance(comments, list):
                for c in comments:
                    if (c.get("body") or "").startswith(marker):
                        comment_id = c["id"]
                        code2, _ = api_request(
                            "PATCH",
                            f"/repos/{REPO}/issues/comments/{comment_id}",
                            tracker,
                            {"body": body},
                        )
                        if code2 == 200:
                            return code2, comment_id
                        last_code = code2
                        break
                else:
                    code2, data = api_request(
                        "POST",
                        f"/repos/{REPO}/issues/{issue}/comments",
                        tracker,
                        {"body": body},
                    )
                    if code2 in (200, 201):
                        return code2, data["id"]
                    last_code = code2
            else:
                last_code = code
        time.sleep(0.5 * (i + 1))
    raise ClaimError(f"receipt write failed HTTP {last_code}", "RECEIPT_WRITE_FAIL", last_code)


def cmd_ensure_branch(_: argparse.Namespace) -> int:
    token = claims_token()
    info = ensure_claims_branch(token)
    print(json.dumps({"ok": True, **{k: info[k] for k in info if k != "ref"}}, indent=2))
    return 0


def cmd_claim(args: argparse.Namespace) -> int:
    ctok = claims_token()
    ttok = tracker_token()
    ensure_claims_branch(ctok)
    issue = get_issue(ttok, args.issue)
    labels = [x["name"] for x in issue.get("labels", [])]
    route = args.route or unique_run_route(labels)
    if not route:
        raise ClaimError("unique run: route required", "VALIDATION_FAIL")
    dispatch_id = args.dispatch_id or parse_dispatch_id(issue.get("body") or "")
    if not dispatch_id:
        raise ClaimError("dispatch_id missing", "VALIDATION_FAIL")
    main_sha = args.main_sha or get_main_sha(ctok)
    candidate_sha = args.candidate_sha
    if candidate_sha is None:
        candidate_sha = parse_candidate_sha(issue.get("body") or "")
    bootstrap = bool(args.bootstrap)
    body_hash = "bootstrap=true" if bootstrap else sha256_text(issue.get("body") or "")

    existing, existing_sha = get_claim(ctok, args.issue, dispatch_id)
    if existing is not None:
        if existing.get("state") in TERMINAL:
            raise ClaimError(
                f"claim already terminal state={existing.get('state')}",
                "CLAIM_CONFLICT",
            )
        if not lease_expired(existing) and existing.get("state") not in ("READY",):
            # active claim by someone else?
            if existing.get("worker", {}).get("host") != worker_info(args.executor)["host"]:
                raise ClaimError("active claim held by another worker", "CLAIM_CONFLICT")
            print(json.dumps({"ok": True, "reused": True, "claim": existing, "sha": existing_sha}, indent=2))
            return 0
        # takeover path when lease expired and side_effects=none
        if lease_expired(existing) or missed_heartbeat_lost(existing):
            if existing.get("side_effects", "none") != "none":
                existing["state"] = "LOST"
                existing["failure_class"] = "LOST"
                existing["needs_owner_review"] = True
                existing["auto_retry"] = False
                existing["updated_at"] = utc_iso()
                update_claim_cas(ctok, existing, existing_sha or "", "claim: mark LOST unknown side effects")
                raise ClaimError("lease lost with unknown side effects", "LOST")
            # CAS takeover
            claim = build_claim(
                issue=args.issue,
                dispatch_id=dispatch_id,
                route=route,
                main_sha=main_sha,
                candidate_sha=candidate_sha,
                body_hash=body_hash,
                attempt=int(existing.get("attempt") or 1),
                bootstrap=bootstrap,
                executor=args.executor,
            )
            claim["side_effects"] = "lease_takeover"
            claim["state"] = "CLAIMED"
            _, new_sha = update_claim_cas(
                ctok, claim, existing_sha or "", f"claim: takeover GH-{args.issue} {dispatch_id}"
            )
            print(json.dumps({"ok": True, "takeover": True, "claim": claim, "sha": new_sha}, indent=2))
            return 0
        raise ClaimError("claim file already exists", "CLAIM_CONFLICT")

    claim = build_claim(
        issue=args.issue,
        dispatch_id=dispatch_id,
        route=route,
        main_sha=main_sha,
        candidate_sha=candidate_sha,
        body_hash=body_hash,
        attempt=args.attempt,
        bootstrap=bootstrap,
        executor=args.executor,
    )
    _, blob_sha, http = create_claim_cas(ctok, claim)
    print(
        json.dumps(
            {"ok": True, "created": True, "http": http, "claim": claim, "sha": blob_sha},
            indent=2,
        )
    )
    return 0


def cmd_heartbeat(args: argparse.Namespace) -> int:
    ctok = claims_token()
    claim, sha = get_claim(ctok, args.issue, args.dispatch_id)
    if claim is None or sha is None:
        raise ClaimError("claim not found", "VALIDATION_FAIL")
    if claim.get("claim_id") != args.claim_id and args.claim_id:
        raise ClaimError("claim_id mismatch", "VALIDATION_FAIL")
    now = utc_now()
    claim["lease"]["last_heartbeat_at"] = utc_iso(now)
    claim["lease"]["expires_at"] = utc_iso(now + timedelta(seconds=LEASE_TTL_S))
    claim["lease"]["missed_heartbeats"] = 0
    claim["updated_at"] = utc_iso(now)
    _, new_sha = update_claim_cas(ctok, claim, sha, f"claim: heartbeat GH-{args.issue}")
    print(json.dumps({"ok": True, "sha": new_sha, "lease": claim["lease"]}, indent=2))
    return 0


def cmd_transition(args: argparse.Namespace) -> int:
    ctok = claims_token()
    claim, sha = get_claim(ctok, args.issue, args.dispatch_id)
    if claim is None or sha is None:
        raise ClaimError("claim not found", "VALIDATION_FAIL")
    claim["state"] = args.state
    if args.failure_class:
        claim["failure_class"] = args.failure_class
    if args.side_effects is not None:
        claim["side_effects"] = args.side_effects
    if args.last_error is not None:
        claim["last_error"] = args.last_error
    if args.attempt is not None:
        claim["attempt"] = args.attempt
        claim["receipt_marker"] = receipt_marker(
            args.issue, args.dispatch_id, args.attempt, claim.get("max_attempts", MAX_ATTEMPTS)
        )
    if args.auto_retry is not None:
        claim["auto_retry"] = args.auto_retry
    if args.next_retry_at is not None:
        claim["next_retry_at"] = args.next_retry_at
    if args.needs_owner_review:
        claim["needs_owner_review"] = True
    claim["updated_at"] = utc_iso()
    _, new_sha = update_claim_cas(
        ctok, claim, sha, f"claim: state {args.state} GH-{args.issue} {args.dispatch_id}"
    )
    print(json.dumps({"ok": True, "sha": new_sha, "claim": claim}, indent=2))
    return 0


def cmd_record_failure(args: argparse.Namespace) -> int:
    ctok = claims_token()
    ttok = tracker_token() if args.remove_ready else None
    claim, sha = get_claim(ctok, args.issue, args.dispatch_id)
    if claim is None or sha is None:
        raise ClaimError("claim not found", "VALIDATION_FAIL")
    fc = args.failure_class
    attempt = int(claim.get("attempt") or 1)
    max_attempts = int(claim.get("max_attempts") or MAX_ATTEMPTS)
    claim["failure_class"] = fc
    claim["last_error"] = args.last_error
    claim["updated_at"] = utc_iso()

    if fc == "RECEIPT_WRITE_FAIL":
        claim["state"] = "RECEIPT_PENDING"
        claim["auto_retry"] = True
        claim["next_retry_at"] = None
    elif fc == "STALE":
        claim["state"] = "STALE"
        claim["auto_retry"] = False
        claim["next_retry_at"] = None
    elif fc in ("DETERMINISTIC_EXECUTOR_BLOCK", "CANCELLED"):
        claim["state"] = "BLOCKED" if fc == "DETERMINISTIC_EXECUTOR_BLOCK" else "CANCELLED"
        claim["auto_retry"] = False
        claim["needs_owner_review"] = True
        claim["next_retry_at"] = None
    elif fc == "VALIDATION_FAIL":
        claim["state"] = "FAIL"
        claim["auto_retry"] = False
        claim["next_retry_at"] = None
    elif fc == "LOST":
        claim["state"] = "LOST"
        claim["auto_retry"] = False
        claim["needs_owner_review"] = True
        claim["next_retry_at"] = None
    elif fc == "TRANSIENT_INFRA":
        if can_auto_retry(fc, attempt, max_attempts):
            delay = backoff_seconds(attempt)
            claim["state"] = "RETRY_WAIT"
            claim["auto_retry"] = True
            claim["next_retry_at"] = utc_iso(utc_now() + timedelta(seconds=delay))
        else:
            claim["state"] = "EXHAUSTED"
            claim["auto_retry"] = False
            claim["next_retry_at"] = None
    else:
        claim["state"] = "FAIL"
        claim["auto_retry"] = False

    _, new_sha = update_claim_cas(
        ctok, claim, sha, f"claim: failure {fc} -> {claim['state']}"
    )
    removed = None
    if args.remove_ready and claim["state"] in TERMINAL and ttok:
        removed = remove_dispatch_ready(ttok, args.issue)
    print(
        json.dumps(
            {
                "ok": True,
                "sha": new_sha,
                "state": claim["state"],
                "auto_retry": claim["auto_retry"],
                "next_retry_at": claim["next_retry_at"],
                "dispatch_ready_delete_http": removed,
                "claim": claim,
            },
            indent=2,
        )
    )
    return 0


def cmd_begin_retry(args: argparse.Namespace) -> int:
    ctok = claims_token()
    claim, sha = get_claim(ctok, args.issue, args.dispatch_id)
    if claim is None or sha is None:
        raise ClaimError("claim not found", "VALIDATION_FAIL")
    if claim.get("state") != "RETRY_WAIT":
        raise ClaimError(f"state is {claim.get('state')}, not RETRY_WAIT", "VALIDATION_FAIL")
    nxt = claim.get("next_retry_at")
    if nxt and parse_iso(nxt) > utc_now() and not args.force:
        raise ClaimError(f"backoff not elapsed; next_retry_at={nxt}", "VALIDATION_FAIL")
    attempt = int(claim.get("attempt") or 1) + 1
    if attempt > int(claim.get("max_attempts") or MAX_ATTEMPTS):
        claim["state"] = "EXHAUSTED"
        claim["auto_retry"] = False
        claim["updated_at"] = utc_iso()
        update_claim_cas(ctok, claim, sha, "claim: exhausted")
        raise ClaimError("attempts exhausted", "VALIDATION_FAIL")
    claim["attempt"] = attempt
    claim["state"] = "RUNNING"
    claim["failure_class"] = None
    claim["last_error"] = None
    claim["auto_retry"] = False
    claim["next_retry_at"] = None
    claim["receipt_marker"] = receipt_marker(
        args.issue, args.dispatch_id, attempt, claim.get("max_attempts", MAX_ATTEMPTS)
    )
    claim["lease"] = new_lease()
    claim["updated_at"] = utc_iso()
    _, new_sha = update_claim_cas(ctok, claim, sha, f"claim: begin retry attempt={attempt}")
    print(json.dumps({"ok": True, "sha": new_sha, "claim": claim}, indent=2))
    return 0


def cmd_check_stale(args: argparse.Namespace) -> int:
    ctok = claims_token()
    ttok = tracker_token()
    claim, sha = get_claim(ctok, args.issue, args.dispatch_id)
    if claim is None or sha is None:
        raise ClaimError("claim not found", "VALIDATION_FAIL")
    issue = get_issue(ttok, args.issue)
    main_sha = get_main_sha(ctok)
    candidate = args.candidate_sha
    if candidate is None:
        candidate = claim.get("candidate_sha")
    reason = classify_stale(claim, issue, main_sha, candidate, bootstrap=bool(args.bootstrap))
    if reason:
        claim["state"] = "STALE"
        claim["failure_class"] = "STALE"
        claim["auto_retry"] = False
        claim["last_error"] = reason
        claim["updated_at"] = utc_iso()
        _, new_sha = update_claim_cas(ctok, claim, sha, "claim: STALE")
        print(json.dumps({"ok": True, "stale": True, "reason": reason, "sha": new_sha}, indent=2))
        return 2
    print(json.dumps({"ok": True, "stale": False}, indent=2))
    return 0


def cmd_before_run(args: argparse.Namespace) -> int:
    """Symphony before_run: claim or validate; non-holder fails (no Codex)."""
    ctok = claims_token()
    ttok = tracker_token()
    issue_num = args.issue or issue_from_cwd()
    ensure_claims_branch(ctok)
    issue = get_issue(ttok, issue_num)
    labels = [x["name"] for x in issue.get("labels", [])]
    if issue.get("state") != "open":
        raise ClaimError("issue not open", "VALIDATION_FAIL")
    route = unique_run_route(labels)
    if route != "run:mac":
        raise ClaimError(f"route {route!r} is not run:mac", "VALIDATION_FAIL")
    if "symphony:pilot" not in labels or "dispatch:ready" not in labels:
        raise ClaimError("missing symphony:pilot or dispatch:ready", "VALIDATION_FAIL")
    dispatch_id = args.dispatch_id or parse_dispatch_id(issue.get("body") or "") or os.environ.get(
        "INDIGIT_DISPATCH_ID"
    )
    if not dispatch_id:
        raise ClaimError("dispatch_id not found in issue body / env", "VALIDATION_FAIL")

    # Retry wait gate
    existing, sha = get_claim(ctok, issue_num, dispatch_id)
    if existing and existing.get("state") == "RETRY_WAIT":
        nxt = existing.get("next_retry_at")
        if nxt and parse_iso(nxt) > utc_now():
            raise ClaimError(f"RETRY_WAIT until {nxt}", "VALIDATION_FAIL")
        # begin retry
        ns = argparse.Namespace(issue=issue_num, dispatch_id=dispatch_id, force=False)
        return cmd_begin_retry(ns)
    if existing and existing.get("state") in TERMINAL:
        raise ClaimError(f"claim terminal {existing.get('state')}", "VALIDATION_FAIL")
    if existing and existing.get("state") in ("CLAIMED", "RUNNING", "RECEIPT_PENDING"):
        if lease_expired(existing) or missed_heartbeat_lost(existing):
            if existing.get("side_effects", "none") != "none":
                raise ClaimError("LOST with unknown side effects", "LOST")
        else:
            # same host may continue
            me = worker_info("mac-symphony")["host"]
            if existing.get("worker", {}).get("host") != me:
                raise ClaimError("not claim holder", "CLAIM_CONFLICT")
            existing["state"] = "RUNNING"
            existing["updated_at"] = utc_iso()
            existing["lease"]["last_heartbeat_at"] = utc_iso()
            update_claim_cas(ctok, existing, sha or "", "claim: before_run resume RUNNING")
            print(json.dumps({"ok": True, "resumed": True, "claim_id": existing["claim_id"]}, indent=2))
            return 0

    main_sha = get_main_sha(ctok)
    candidate = parse_candidate_sha(issue.get("body") or "")
    body_hash = sha256_text(issue.get("body") or "")
    if existing is None:
        claim = build_claim(
            issue=issue_num,
            dispatch_id=dispatch_id,
            route=route,
            main_sha=main_sha,
            candidate_sha=candidate,
            body_hash=body_hash,
            executor="mac-symphony",
        )
        claim["state"] = "RUNNING"
        try:
            _, blob_sha, http = create_claim_cas(ctok, claim)
        except ClaimError as e:
            if e.failure_class == "CLAIM_CONFLICT":
                print(mask_secrets(str(e)), file=sys.stderr)
                return 1
            raise
        print(json.dumps({"ok": True, "created": True, "http": http, "sha": blob_sha}, indent=2))
        return 0

    # stale check against existing
    reason = classify_stale(existing, issue, main_sha, candidate)
    if reason:
        existing["state"] = "STALE"
        existing["failure_class"] = "STALE"
        existing["last_error"] = reason
        existing["updated_at"] = utc_iso()
        update_claim_cas(ctok, existing, sha or "", "claim: STALE before_run")
        raise ClaimError(reason, "STALE")

    existing["state"] = "RUNNING"
    existing["updated_at"] = utc_iso()
    update_claim_cas(ctok, existing, sha or "", "claim: before_run RUNNING")
    print(json.dumps({"ok": True, "claim_id": existing["claim_id"]}, indent=2))
    return 0


def cmd_after_run(args: argparse.Namespace) -> int:
    """Symphony after_run: remove dispatch:ready only when terminal."""
    ctok = claims_token()
    ttok = tracker_token()
    issue_num = args.issue or issue_from_cwd()
    issue = get_issue(ttok, issue_num)
    dispatch_id = args.dispatch_id or parse_dispatch_id(issue.get("body") or "") or os.environ.get(
        "INDIGIT_DISPATCH_ID"
    )
    if not dispatch_id:
        print(json.dumps({"ok": True, "skipped": "no dispatch_id"}))
        return 0
    claim, sha = get_claim(ctok, issue_num, dispatch_id)
    if claim is None:
        print(json.dumps({"ok": True, "skipped": "no claim"}))
        return 0
    if claim.get("state") not in TERMINAL:
        # agent exited but claim not terminal — leave dispatch:ready for claim-driven retry
        if claim.get("state") == "RETRY_WAIT" and claim.get("auto_retry"):
            print(json.dumps({"ok": True, "kept_dispatch_ready": True, "state": claim["state"]}))
            return 0
        # mark RECEIPT_PENDING if still RUNNING
        if claim.get("state") == "RUNNING":
            claim["state"] = "RECEIPT_PENDING"
            claim["updated_at"] = utc_iso()
            update_claim_cas(ctok, claim, sha or "", "claim: after_run RECEIPT_PENDING")
        print(json.dumps({"ok": True, "state": claim.get("state"), "removed_ready": False}))
        return 0
    code = remove_dispatch_ready(ttok, issue_num)
    print(json.dumps({"ok": True, "state": claim["state"], "dispatch_ready_delete_http": code}))
    return 0


def cmd_receipt(args: argparse.Namespace) -> int:
    ctok = claims_token()
    ttok = tracker_token()
    claim, sha = get_claim(ctok, args.issue, args.dispatch_id)
    if claim is None or sha is None:
        raise ClaimError("claim not found", "VALIDATION_FAIL")
    marker = claim.get("receipt_marker") or receipt_marker(
        args.issue, args.dispatch_id, claim.get("attempt", 1)
    )
    body = args.body_file and open(args.body_file, encoding="utf-8").read() or args.body
    if not body:
        raise ClaimError("receipt body required", "VALIDATION_FAIL")
    if not body.startswith(marker):
        body = marker + "\n\n" + body
    try:
        http, comment_id = post_or_update_receipt(
            ttok, args.issue, marker, body, claim.get("receipt_comment_id")
        )
    except ClaimError as e:
        claim["state"] = "RECEIPT_PENDING"
        claim["failure_class"] = "RECEIPT_WRITE_FAIL"
        claim["auto_retry"] = True
        claim["last_error"] = str(e)
        claim["updated_at"] = utc_iso()
        update_claim_cas(ctok, claim, sha, "claim: RECEIPT_WRITE_FAIL")
        raise
    claim["receipt_comment_id"] = comment_id
    if args.final:
        claim["state"] = "DONE"
        claim["failure_class"] = args.failure_class
        claim["auto_retry"] = False
        claim["side_effects"] = args.side_effects or claim.get("side_effects") or "none"
    else:
        claim["state"] = claim.get("state") if claim.get("state") != "RECEIPT_PENDING" else "RUNNING"
    claim["updated_at"] = utc_iso()
    _, new_sha = update_claim_cas(ctok, claim, sha, "claim: receipt recorded")
    if args.final and args.remove_ready:
        remove_dispatch_ready(ttok, args.issue)
    print(
        json.dumps(
            {"ok": True, "http": http, "comment_id": comment_id, "sha": new_sha, "state": claim["state"]},
            indent=2,
        )
    )
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    ctok = claims_token()
    claim, sha = get_claim(ctok, args.issue, args.dispatch_id)
    print(json.dumps({"claim": claim, "sha": sha}, indent=2))
    return 0 if claim is not None else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="indigit Symphony claim client")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ensure-branch")
    s.set_defaults(func=cmd_ensure_branch)

    s = sub.add_parser("claim")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.add_argument("--route")
    s.add_argument("--main-sha")
    s.add_argument("--candidate-sha")
    s.add_argument("--attempt", type=int, default=1)
    s.add_argument("--bootstrap", action="store_true")
    s.add_argument("--executor", default="mac-cursor-cli")
    s.set_defaults(func=cmd_claim)

    s = sub.add_parser("heartbeat")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.add_argument("--claim-id", default="")
    s.set_defaults(func=cmd_heartbeat)

    s = sub.add_parser("transition")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.add_argument("--state", required=True)
    s.add_argument("--failure-class")
    s.add_argument("--side-effects")
    s.add_argument("--last-error")
    s.add_argument("--attempt", type=int)
    s.add_argument("--auto-retry", type=lambda x: x.lower() == "true", default=None)
    s.add_argument("--next-retry-at")
    s.add_argument("--needs-owner-review", action="store_true")
    s.set_defaults(func=cmd_transition)

    s = sub.add_parser("record-failure")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.add_argument("--failure-class", required=True)
    s.add_argument("--last-error", default="")
    s.add_argument("--remove-ready", action="store_true")
    s.set_defaults(func=cmd_record_failure)

    s = sub.add_parser("begin-retry")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_begin_retry)

    s = sub.add_parser("check-stale")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.add_argument("--candidate-sha")
    s.add_argument("--bootstrap", action="store_true")
    s.set_defaults(func=cmd_check_stale)

    s = sub.add_parser("before-run")
    s.add_argument("--issue", type=int)
    s.add_argument("--dispatch-id")
    s.set_defaults(func=cmd_before_run)

    s = sub.add_parser("after-run")
    s.add_argument("--issue", type=int)
    s.add_argument("--dispatch-id")
    s.set_defaults(func=cmd_after_run)

    s = sub.add_parser("receipt")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.add_argument("--body")
    s.add_argument("--body-file")
    s.add_argument("--final", action="store_true")
    s.add_argument("--remove-ready", action="store_true")
    s.add_argument("--failure-class", default=None)
    s.add_argument("--side-effects")
    s.set_defaults(func=cmd_receipt)

    s = sub.add_parser("get")
    s.add_argument("--issue", type=int, required=True)
    s.add_argument("--dispatch-id", required=True)
    s.set_defaults(func=cmd_get)

    return p


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ClaimError as e:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": mask_secrets(str(e)),
                    "failure_class": e.failure_class,
                    "http": e.http,
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
