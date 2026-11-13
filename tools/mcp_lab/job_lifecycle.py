from .errors import LabError
from .store import Store


def resume_interrupted(store: Store, job_id: str) -> bool:
    with store.connect(transaction=True) as db:
        job = db.execute("SELECT * FROM jobs WHERE jobId=?", (job_id,)).fetchone()
        if not job:
            raise LabError("config_invalid", "job not found")
        if job["state"] != "interrupted" or job["cancelRequested"]:
            resumed = db.execute(
                "SELECT 1 FROM events WHERE entityId=? AND type='explicit_resume' LIMIT 1",
                (job_id,),
            ).fetchone()
            if resumed:
                return True
            raise LabError("config_invalid", "only uncancelled interrupted jobs may resume")
        store._runnable(store._campaign(db, job["campaignId"]))
        db.execute(
            "UPDATE jobs SET state='queued',activeAttemptId=NULL WHERE jobId=?",
            (job_id,),
        )
        store._event(db, job_id, "explicit_resume", {})
        return False
