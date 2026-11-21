# Symphony atomic claims protocol (same-repo D8)

## Scope

Atomic claim locks and lifecycle state for indigit-cat Symphony / Mac Cursor
dispatch live in repository `leopold1989/indigit-cat` on the orphan branch
`symphony-claims`. Claim files must never land on `main` and must never be
merged into `main`.

Labels (`dispatch:ready`, `run:*`, `symphony:pilot`) express authorization,
routing, and human-visible status only. Mutual exclusion and attempt budgets
are owned by claim files on `symphony-claims`.

## Branch bootstrap

If `refs/heads/symphony-claims` is missing, create it with the Git Data API:

1. Create a blob (for example a branch README).
2. Create a tree that contains only that blob.
3. Create a commit with **empty `parents`** (orphan; never use `main` as parent).
4. Create `refs/heads/symphony-claims` pointing at that commit.

If the ref already exists, inspect it; do not force-overwrite.

## Claim path and CAS

- Path: `claims/GH-<issue>-<dispatch_id>.json`
- Create: Contents API `PUT` with `branch=symphony-claims` and **no `sha`**.
  HTTP 201 = winner. HTTP 422 / 409 = `CLAIM_CONFLICT` (loser exits).
- Update: Contents API `PUT` with the current blob `sha` (optimistic CAS).
  On conflict, re-read and retry up to 2 CAS attempts for lock races; receipt
  writes may retry up to 3 times. CAS retries do not consume execution attempts.

## Credentials

| Use | Token source | Permission |
|---|---|---|
| Claim file R/W on `symphony-claims` | Keychain / env `INDIGIT_CLAIM_TOKEN` (`indigit-cat-symphony-claims`) | Contents R/W + Metadata R on `indigit-cat` |
| Issue comments / labels | `INDIGIT_TRACKER_TOKEN` / `GH_TOKEN` (`indigit-cat-symphony-github`) | Issues R/W |

Claims token must not be exported into the Codex / Cursor child environment.
Never write tokens into the repo, Issue bodies, or logs.

The native Windows #58 client uses the authenticated host `gh` session for
both API roles. Its launcher clears token environment aliases and points the
child at an empty GitHub CLI config directory. It does not pass the host
authorization into the Codex prompt or logs.

## Claim JSON fields

Required fields (schema `indigit.symphony.claim/v1`):

- `schema`, `dispatch_id`, `issue`, `issue_body_sha256`, `route`
- `main_sha`, `candidate_sha`, `claim_id`
- `worker` `{host, os, executor, version, session_id, model, effort}`
- `state`, `attempt`, `max_attempts`
- `failure_class`, `auto_retry`
- `lease` `{started_at, expires_at, ttl_seconds, heartbeat_interval_seconds, last_heartbeat_at, missed_heartbeats}`
- `next_retry_at`, `receipt_marker`, `receipt_comment_id`
- `side_effects`, `last_error`, `updated_at`

`issue_body_sha256` is SHA-256 of the Issue body UTF-8 bytes, except when the
Issue itself authorizes `bootstrap=true` for that `dispatch_id` (self-body
hash is then recorded as the literal string `bootstrap=true`).

## State machine

```
READY -> CLAIMED -> RUNNING -> RECEIPT_PENDING -> DONE
                 \-> RETRY_WAIT -> CLAIMED/RUNNING
                 \-> BLOCKED | FAIL | STALE | LOST | EXHAUSTED | CANCELLED
```

Terminal states keep the claim file as an audit record. A new generation
requires an owner-incremented `dispatch_id`.

## Failure classes

| Class | Auto-retry? | Notes |
|---|---|---|
| `TRANSIENT_INFRA` | yes (within budget) | backoff 60s then 300s |
| `RECEIPT_WRITE_FAIL` | receipt only | do not re-run the task |
| `DETERMINISTIC_EXECUTOR_BLOCK` | no | terminal `BLOCKED` |
| `VALIDATION_FAIL` | no | terminal `FAIL` |
| `STALE` | no | body / route / main / candidate SHA drift |
| `CANCELLED` | no | owner cancelled |
| `LOST` | no | missed heartbeats or unknown side effects → `NEEDS_OWNER_REVIEW` |

Any unknown side effects must set `side_effects` accordingly and surface
`NEEDS_OWNER_REVIEW`.

## Budgets (D9)

- Per `dispatch_id`: max 3 executions, 2 automatic retries, backoff 60s / 300s.
- Same candidate SHA across generations: cumulative cap 5 (owner-enforced ledger).
- Lock CAS races: max 2 retries (no execution cost).
- Receipt writes: max 3 retries (no execution cost).

## Lease (D10)

- TTL 45 minutes; heartbeat every 5 minutes.
- 3 consecutive missed heartbeats → `LOST`.
- If lease expired and `side_effects=none`, another worker may CAS-takeover.
- If side effects are unknown, mark `LOST` and wait for owner.

## STALE detection

Mark `STALE` (no auto-retry, do not reuse prior evidence) when any of these
change relative to the claim snapshot:

- Issue body hash (unless bootstrap exception)
- Unique `run:` route label
- `main_sha` or `candidate_sha`

## Receipts

- Fixed first line: `receipt_marker` (stable for the generation / attempt series).
- Idempotent: repair / retry of receipt updates the same marker comment or posts
  once if missing; never a second execution receipt.
- Final receipt reports per-acceptance PASS/FAIL/SKIP, evidence paths, commands
  and exit codes, `failure_class`, `auto_retry`, `side_effects`, full SHAs.

## Symphony Mac hooks

- YAML: `timeout_ms`, `after_create`, `before_run`, and `after_run` must all be
  nested under `hooks:` (two-space indent). An unindented `after_create`
  triggers Symphony `workflow_parse_error` / `Invalid block scalar indentation`.
  Validate with `python3 tools/symphony/claims/mac/check_workflow_hooks.py`.
- `before_run`: acquire or validate claim; non-holder exits non-zero so Codex
  never starts. Keep `dispatch:ready` while running.
- `after_run`: when claim is terminal and the agent has exited, remove
  `dispatch:ready`. Retry budget is owned by the claim file; `max_turns: 1`.
- Do not retarget `codex.command` away from Codex app-server; keep
  `turn_sandbox_policy.type: readOnly` and the approved `networkAccess` value.

## Routing

| Labels | Who runs |
|---|---|
| `symphony:pilot` + `dispatch:ready` + `run:mac` | Mac Symphony (Codex app-server via `codex.command`) |
| `dispatch:ready` + `run:mac-cursor` | Mac Cursor CLI human session (claim first) |
| `symphony:pilot` + `dispatch:ready` + `run:win-native` | Windows native pilot (#58 owns deeper Windows work) |

Never retarget `codex.command` to Cursor.
