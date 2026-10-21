from .artifact_access import published
from .contracts import canonical, parse
from .errors import LabError
from .files import seal
from .json_types import JsonObject
from .store_types import uid
from .files import sha256


def submit_assessment(store, job_id: str, role: str, body: JsonObject) -> JsonObject:
    document = parse(canonical(body), "assessment-1")
    data, record, folder = published(store, job_id)
    if body["role"] != role or body["campaignId"] != data["campaignId"]:
        raise LabError("auth_forbidden", "assessment role/campaign differs from authenticated envelope")
    with store.connect() as db:
        batch = db.execute('SELECT runId FROM batches WHERE batchNo=? AND campaignId=?', (body['batchNo'], data['campaignId'])).fetchone()
        refs = {a["artifactId"]: dict(a) for a in db.execute(
            "SELECT a.*,j.caseId FROM artifacts a JOIN attempts t ON t.attemptId=a.ownerId "
            "JOIN jobs j ON j.activeAttemptId=t.attemptId WHERE j.campaignId=? AND j.state='succeeded' AND a.complete=1",
            (data["campaignId"],))}
        cases = {row["caseId"] for row in refs.values()}
    if batch:
        from .batch_state import load_checkpoint, request_hash
        bundle = load_checkpoint(store, batch['runId'], 'execute')
        if bundle is None or request_hash(bundle) != body['inputBundleHash']:
            raise LabError('artifact_corrupt', 'assessment differs from the common computed bundle')
        allowed = {item['caseId']: {check['checkId'] for check in item['qualityResults']} for item in bundle['jobs']}
        for finding in body['findings']:
            if finding['checkId'] not in allowed.get(finding['caseId'], set()):
                raise LabError('artifact_corrupt', 'assessment check/case not in the computed bundle')
    for finding in body["findings"]:
        if finding["caseId"] not in cases:
            raise LabError("artifact_corrupt", "assessment cites an unsealed/unknown artifact or case")
        for reference in finding["artifactRefs"]:
            artifact = refs.get(reference["artifactId"])
            if artifact is None or artifact["sha256"] != reference["sha256"] or artifact["caseId"] != finding["caseId"]:
                raise LabError("artifact_corrupt", "assessment artifact/field ownership differs from sealed source")
            source_folder = store.path.parent / "cases" / artifact["caseId"] / artifact["ownerId"]
            source_path = source_folder / artifact["relativeName"]
            if source_path.is_symlink() or source_path.resolve().parent != source_folder.resolve():
                raise LabError("path_forbidden", "assessment source escaped owned attempt")
            if source_path.stat().st_size != artifact["bytes"] or sha256(source_path) != artifact["sha256"]:
                raise LabError("artifact_corrupt", "assessment source original hash/size differs")
    with store.connect(transaction=True) as db:
        prior = db.execute("SELECT * FROM assessments WHERE jobId=? AND role=? AND batchNo=?", (job_id, role, body["batchNo"])).fetchone()
        if prior:
            if prior["bodyHash"] != document.sha256:
                raise LabError("idempotency_conflict", "assessment differs for same job/role/batch")
            assessment_id, dedup = prior["assessmentId"], True
        else:
            assessment_id, artifact_id = uid(), uid()
            name = "assessment-" + assessment_id + ".json"
            seal(folder / name, document.canonical)
            db.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)", (artifact_id, data["activeAttemptId"], name, document.sha256,
                       len(document.canonical), 1, "assessment"))
            db.execute("INSERT INTO assessments VALUES(?,?,?,?,?,?)", (assessment_id, job_id, role, body["batchNo"], document.sha256, artifact_id))
            store._event(db, assessment_id, "assessment_accepted", {"jobId": job_id, "role": role, "bodyHash": document.sha256})
            dedup = False
    return {"campaignId": data["campaignId"], "jobId": job_id, "requestHash": document.sha256,
            "assessmentId": assessment_id, "contentHash": document.sha256, "deduplicated": dedup}
