from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from .contracts import JsonObject, canonical
from .errors import LabError
from .store import Lease, Store, uid, utc


def dispatch_call(store: Store, campaign_id: str, lease: Lease, batch_no: int, role: str, stage: str, prompt_hash: str, intent_id: str, *, now: float | None = None) -> str:
    if lease.resource != "batch" or role not in {"A", "B", "host"} or batch_no < 1 or not re.fullmatch("[0-9a-f]{64}", prompt_hash):
        raise LabError("config_invalid", "invalid call intent; batch lease required")
    with store.connect(transaction=True) as db:
        stamp = time.time() if now is None else now
        store._fence(db, lease, stamp)
        prior = db.execute("SELECT * FROM model_calls WHERE intentId=? OR (campaignId=? AND batchNo=? AND role=? AND stage=? AND promptHash=?)",
                           (intent_id, campaign_id, batch_no, role, stage, prompt_hash)).fetchone()
        if prior:
            if prior["state"] in {"dispatched", "unknown"}:
                raise LabError("billing_unknown", "existing dispatch cannot be resent, including changed prompts")
            if prior["promptHash"] != prompt_hash:
                raise LabError("idempotency_conflict", "intent prompt changed")
            return prior["callId"]
        campaign = store._campaign(db, campaign_id)
        store._runnable(campaign)
        policy = json.loads(campaign["configJson"])["budgetPolicy"]
        call_id = uid()
        db.execute("INSERT INTO model_calls(callId,campaignId,batchNo,role,stage,promptHash,intentId,ownerId,fence,state,dispatchAt) VALUES(?,?,?,?,?,?,?,?,?,'dispatched',?)",
                   (call_id, campaign_id, batch_no, role, stage, prompt_hash, intent_id, lease.owner_id, lease.fence, utc()))
        units = {"policyMode": policy["mode"], "policyHash": hashlib.sha256(canonical(policy)).hexdigest(),
                 "usage": None, "currency": None}
        db.execute("INSERT INTO budget_ledger(entryId,callId,kind,unitsJson,unknownReason,createdAt) VALUES(?,?,'reservation',?,?,?)",
                   (uid(), call_id, canonical(units), "usage/price not yet observed", utc()))
        store._event(db, call_id, "dispatch_intent", {"promptHash": prompt_hash, "intentId": intent_id})
        return call_id

def settle_call(store: Store, call_id: str, lease: Lease, receipt_hash: str, usage: JsonObject | None, unknown_reason: str | None, *, completion_directory: Path | None = None, now: float | None = None) -> bool:
    if not re.fullmatch("[0-9a-f]{64}", receipt_hash) or (usage is None and not unknown_reason):
        raise LabError("config_invalid", "receipt hash and explicit unknown reason required")
    if usage is not None and (not usage or not set(usage) <= {"inputTokens", "outputTokens", "totalTokens", "cachedInputTokens"}
            or any(type(value) is not int or value < 0 for value in usage.values())):
        raise LabError("config_invalid", "usage must contain observed nonnegative integer token counts; no empty usage")
    units = {"usage": usage, "currency": None, "currencyUnknownReason": "provider price not observed"}
    with store.connect(transaction=True) as db:
        stamp = time.time() if now is None else now
        store._fence(db, lease, stamp)
        call = db.execute("SELECT * FROM model_calls WHERE callId=?", (call_id,)).fetchone()
        if not call or lease.resource != "batch" or call["ownerId"] != lease.owner_id or call["fence"] != lease.fence:
            raise LabError("stale_fence", "call no longer owned")
        if completion_directory is not None:
            from .model_completion import complete_evidence
            evidence_hash = complete_evidence(completion_directory,
                json.loads(call["processIdentity"]) if call["processIdentity"] else None, receipt_hash)
            units["completionEvidenceHash"] = evidence_hash
            units["responseState"] = "observed_complete"
        raw = canonical(units)
        prior = db.execute("SELECT * FROM budget_ledger WHERE callId=? AND kind='settlement'", (call_id,)).fetchone()
        if prior:
            if prior["receiptHash"] != receipt_hash or prior["unitsJson"] != raw or prior["unknownReason"] != unknown_reason:
                raise LabError("idempotency_conflict", "settlement differs")
            return False
        if call["state"] != "dispatched":
            raise LabError("billing_unknown", "unknown call requires explicit local reconciliation")
        state = "unknown" if usage is None and completion_directory is None else "settled"
        db.execute("INSERT INTO budget_ledger(entryId,callId,kind,unitsJson,unknownReason,receiptHash,createdAt) VALUES(?,?,'settlement',?,?,?,?)",
                   (uid(), call_id, raw, unknown_reason, receipt_hash, utc()))
        db.execute("UPDATE model_calls SET state=?,usageHash=?,responseHash=? WHERE callId=?",
                   (state, hashlib.sha256(raw).hexdigest(), receipt_hash, call_id))
        if state == "unknown":
            db.execute("UPDATE campaigns SET status='paused',reason='billing_unknown' WHERE campaignId=?", (call["campaignId"],))
        store._event(db, call_id, state, {"receiptHash": receipt_hash})
        return True
