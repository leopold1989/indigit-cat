import json
import time

from .batch_state import request_hash
from .errors import LabError


def bind_case(execution, case, origin) -> None:
    body = {'runId': execution.lease.run_id, 'caseId': case['caseId'], 'inputHash': request_hash(case), **origin}
    with execution.store.connect(transaction=True) as db:
        execution.store._fence(db, execution.lease, time.time())
        prior = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='case_generation_origin'", (case['caseId'],)).fetchone()
        if prior:
            if json.loads(prior[0]) != body:
                raise LabError('idempotency_conflict', 'case generation origin changed')
        else:
            execution.store._event(db, case['caseId'], 'case_generation_origin', body)


def origin_for(store, case_id: str):
    with store.connect() as db:
        row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='case_generation_origin'", (case_id,)).fetchone()
    return json.loads(row[0]) if row else None
