import time
import json
from dataclasses import dataclass

from .errors import LabError
from .json_types import JsonObject
from .store import Lease, Store


@dataclass(frozen=True, slots=True)
class ProbeJournal:
    store: Store
    lease: Lease
    probe_id: str

    def begin(self, context: JsonObject) -> None:
        with self.store.connect(transaction=True) as db:
            self.store._fence(db, self.lease, time.time())
            self.store._runnable(self.store._campaign(db, context['campaignId']))
            if db.execute("SELECT 1 FROM events WHERE entityId=? AND type='native_wire_probe_intent'", (self.probe_id,)).fetchone():
                raise LabError('idempotency_conflict', 'wire probe intent already exists')
            self.store._event(db, self.probe_id, 'native_wire_probe_intent', context)

    def check(self) -> None:
        with self.store.connect(transaction=True) as db:
            self.store._fence(db, self.lease, time.time())
            row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='native_wire_probe_intent'", (self.probe_id,)).fetchone()
            if row is None:
                raise LabError('isolation_failed', 'persisted non-generation probe intent missing')
            self.store._runnable(self.store._campaign(db, json.loads(row[0])['campaignId']))

    def consume(self, request_hash: str) -> None:
        raise LabError('isolation_failed', 'non-generation journal can never consume an upstream slot')

    def attempt(self, category: str) -> None:
        with self.store.connect(transaction=True) as db:
            self.store._fence(db, self.lease, time.time())
            self.store._event(db, self.probe_id, 'native_wire_probe_attempt', {'category': category, 'generationAllowed': False})
