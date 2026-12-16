# Claims package

> This protocol belongs to the two-machine trial. [RD72](https://github.com/leopold1989/indigit-cat/issues/111) uses manual assignments and a single claim comment on each child issue. Its handoff does not use the scripts or leases below.

Same-repo atomic claims for indigit-cat Symphony and Mac Cursor CLI.

| Path | Role |
|---|---|
| [PROTOCOL.md](PROTOCOL.md) | Lock, state machine, failure classes, lease, budgets |
| [claim.schema.json](claim.schema.json) | Claim JSON schema (`indigit.symphony.claim/v1`) |
| [mac/claim_client.py](mac/claim_client.py) | Mac CLI client (Contents API CAS + Issue receipts) |
| [mac/accept_scratch.py](mac/accept_scratch.py) | Scratch acceptance against `symphony-claims` |

## Quick use

```bash
export INDIGIT_CLAIM_TOKEN  # or Keychain indigit-cat-symphony-claims
export INDIGIT_TRACKER_TOKEN  # Issue comments/labels only

python3 tools/symphony/claims/mac/claim_client.py ensure-branch
python3 tools/symphony/claims/mac/claim_client.py claim \
  --issue 57 --dispatch-id SYM-CLAIM-GH57-G2 --route run:mac-cursor --bootstrap
```

Claims token must stay out of the Codex child environment. See `../run.sh`.

## Scratch acceptance

```bash
python3 tools/symphony/claims/mac/accept_scratch.py --evidence-dir /tmp/symphony-claim-scratch
```

Creates disposable claim files and a scratch Issue; does not touch #55/#56/#57 production receipts beyond what the caller already owns.
