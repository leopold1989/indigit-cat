"""One persistent transport slot on the existing model-call event ledger."""
import json
import time
from contextlib import contextmanager
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from .contracts import canonical
from .errors import LabError
from .json_types import JsonObject
from .store import Lease, Store


class DispatchSlot(Protocol):
    def check(self) -> None: ...
    def consume(self, request_hash: str) -> None: ...
    def attempt(self, category: str) -> None: ...
    def rejected_capture(self, publication: JsonObject): ...


@dataclass(frozen=True, slots=True)
class GuardSlot:
    store: Store
    lease: Lease
    call_id: str

    def _check(self, db) -> None:
        self.store._fence(db, self.lease, time.time())
        call = db.execute('SELECT * FROM model_calls WHERE callId=?', (self.call_id,)).fetchone()
        if (call is None or call['ownerId'] != self.lease.owner_id or call['fence'] != self.lease.fence or
                call['state'] != 'dispatched' or call['role'] not in {'A', 'B'}):
            raise LabError('billing_unknown', 'guard call unavailable for dispatch')
        campaign = self.store._campaign(db, call['campaignId'])
        self.store._runnable(campaign)
        if db.execute("SELECT 1 FROM events WHERE entityId=? AND type='guard_cancel_requested'", (self.call_id,)).fetchone():
            raise LabError('cancelled', 'guard cancellation is durable')

    def bind(self, binding: JsonObject) -> None:
        raw = canonical(binding)
        with self.store.connect(transaction=True) as db:
            self._check(db)
            prior = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='guard_binding'", (self.call_id,)).fetchone()
            if prior is not None:
                if canonical(json.loads(prior[0])) != raw:
                    raise LabError('idempotency_conflict', 'guard binding changed')
                return
            self.store._event(db, self.call_id, 'guard_binding', binding)

    def consume(self, request_hash: str) -> None:
        with self.store.connect(transaction=True) as db:
            self._check(db)
            if not db.execute("SELECT 1 FROM events WHERE entityId=? AND type='guard_binding'", (self.call_id,)).fetchone():
                raise LabError('isolation_failed', 'sealed guard binding missing')
            if db.execute("SELECT 1 FROM events WHERE entityId=? AND type='guard_slot_consumed'", (self.call_id,)).fetchone():
                raise LabError('billing_unknown', 'persistent guard slot already consumed')
            self.store._event(db, self.call_id, 'guard_slot_consumed', {'requestHash': request_hash})

    def check(self) -> None:
        with self.store.connect(transaction=True) as db:
            self._check(db)

    @contextmanager
    def rejected_capture(self, publication: JsonObject) -> Iterator[JsonObject]:
        with self.store.connect(transaction=True) as db:
            self._check(db)
            call = db.execute('SELECT * FROM model_calls WHERE callId=?', (self.call_id,)).fetchone()
            row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='guard_binding'", (self.call_id,)).fetchone()
            consumed = db.execute("SELECT 1 FROM events WHERE entityId=? AND type='guard_slot_consumed'", (self.call_id,)).fetchone()
            if row is None or consumed is None:
                raise LabError('isolation_failed', 'rejected capture requires bound consumed slot')
            registered = json.loads(row[0])
            candidate = registered.get('candidateId')
            campaign = self.store._campaign(db, call['campaignId'])
            if candidate != campaign['candidateId']:
                raise LabError('identity_mismatch', 'rejected capture candidate differs from campaign')
            identity = {'candidateId': candidate, 'callId': self.call_id, 'intentId': call['intentId'],
                'campaignId': call['campaignId'], 'ownerId': call['ownerId'], 'fence': call['fence']}
            yield identity
            self._check(db)
            if set(publication) != {'prefixSha256', 'manifestSha256'}:
                raise LabError('recording_failed', 'rejected capture publication hashes missing')
            self.store._event(db, self.call_id, 'guard_rejected_capture', identity | publication)

    def cancel(self) -> None:
        with self.store.connect(transaction=True) as db:
            self.store._fence(db, self.lease, time.time())
            self.store._event(db, self.call_id, 'guard_cancel_requested', {'cancelled': True})

    def attempt(self, category: str) -> None:
        with self.store.connect(transaction=True) as db:
            self.store._fence(db, self.lease, time.time())
            self.store._event(db, self.call_id, 'guard_attempt', {'category': category})
