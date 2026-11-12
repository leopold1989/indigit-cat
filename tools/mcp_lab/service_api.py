from collections.abc import Callable

from mcp.server.mcpserver import Context, MCPServer
from mcp.types import CallToolResult, TextContent
from pydantic import JsonValue, StrictInt

from . import prototype_backend, prototype_study
from .artifact_access import get_artifact as read_artifact, get_job as read_job
from .assessments import submit_assessment as assess
from .candidate import CLI_SHA256
from .contracts import KINDS, canonical
from .errors import LabError
from .json_types import JsonObject
from .replay import submit_replay
from .runtime_store import job
from .schema_build import CHECKS, DEFAULT_RESOURCES
from .store_types import uid, utc
from .transport import PRINCIPAL


def build_server(store, campaign_id: str, candidate, backend_id: str, service_nonce: str | None = None) -> MCPServer:
    server = MCPServer("vehicle-lab-req029")

    def invoke(permission: str, action: Callable[[], JsonObject], job_id: str | None = None) -> CallToolResult:
        request_id = uid()
        error = None
        result = None
        try:
            principal = PRINCIPAL.get()
            if principal is None or principal["campaignId"] != campaign_id or permission not in principal["permissions"]:
                raise LabError("auth_forbidden", "tool permission unavailable")
            if job_id is not None:
                try:
                    scoped = job(store, job_id)
                except LabError as missing:
                    if missing.code == "config_invalid":
                        raise LabError("auth_forbidden", "job unavailable") from missing
                    raise
                if scoped["campaignId"] != campaign_id:
                    raise LabError("auth_forbidden", "job unavailable")
            result = {"campaignId": campaign_id, "jobId": job_id, "requestHash": None, **action()}
        except (LabError, OSError) as failure:
            code = failure.code if isinstance(failure, LabError) else "artifact_corrupt"
            error = {"code": code, "message": str(failure), "campaignId": campaign_id, "jobId": job_id,
                     "stage": "mcp", "simTimeS": None, "retryable": False, "evidenceRefs": [],
                     "details": {"field": None, "nativeExitCode": None, "reason": str(failure)}}
        envelope = {"ok": error is None, "requestId": request_id, "result": result, "error": error}
        return CallToolResult(content=[TextContent(type="text", text=canonical(envelope).decode("ascii"))],
                              structured_content=envelope, is_error=error is not None)

    @server.tool()
    def capabilities(ctx: Context) -> CallToolResult:
        def describe():
            try:
                prototype = prototype_backend.preflight(candidate.cli, CLI_SHA256)
            except LabError as failure:
                prototype = {"available": False, "reason": failure.message, "scientificStatus": "unvalidated"}
            try:
                study = prototype_study.preflight(candidate.cli, CLI_SHA256)
            except LabError as failure:
                study = {"available": False, "reason": failure.message, "scientificStatus": "unvalidated"}
            return {"serverId": "vehicle-lab-req029", "backendId": backend_id, "serviceNonce": service_nonce, "activeCampaignId": campaign_id,
                    "candidateId": candidate.digest, "schemaVersions": list(KINDS),
                    "actualProtocolVersion": ctx.protocol_version,
                    "models": ["electric", "combustion", "prototype"],
                    "modes": ["legacy", "extended", "dynamic", "prototype"], "checks": CHECKS,
                    "prototype": {**prototype, "study": study},
                    "prototypeChecks": list(prototype_backend.CHECKS),
                    "prototypeStudyChecks": list(prototype_study.STUDY_CHECKS),
                    "limits": DEFAULT_RESOURCES, "permissions": PRINCIPAL.get()["permissions"],
                    "hostCompatibility": {"sdkModern": "2026-07-28", "sdkLegacy": "separately tested",
                                          "codexHost": "not_run", "copilotHost": "not_run"}}
        return invoke("read", describe)

    @server.tool()
    def submit_case(campaignId: str, idempotencyKey: str, scenario: dict[str, JsonValue]) -> CallToolResult:
        def submit():
            if campaignId != campaign_id:
                raise LabError("auth_forbidden", "campaign unavailable")
            kind = "scenario-1"
            match scenario.get("schemaVersion"):  # noqa: MATCH_OK
                case prototype_backend.SCENARIO_KIND:
                    prototype_backend.preflight(candidate.cli, CLI_SHA256)
                    kind = prototype_backend.SCENARIO_KIND
                case prototype_study.STUDY_SCENARIO_KIND:
                    prototype_study.preflight(candidate.cli, CLI_SHA256)
                    kind = prototype_study.STUDY_SCENARIO_KIND
                case _:
                    kind = "scenario-1"
            document = store.parse(canonical(scenario), kind)
            submitted = store.submit(campaign_id, idempotencyKey, document)
            return {"jobId": submitted.job_id, "state": submitted.state, "requestHash": submitted.request_hash,
                    "deduplicated": submitted.deduplicated}
        return invoke("submit", submit)

    @server.tool()
    def get_job(jobId: str) -> CallToolResult:
        return invoke("read", lambda: read_job(store, jobId), jobId)

    @server.tool()
    def cancel_job(jobId: str) -> CallToolResult:
        return invoke("cancel", lambda: {**store.cancel(jobId), "cancelRequestedAt": utc()}, jobId)

    @server.tool()
    def resume_job(jobId: str) -> CallToolResult:
        def resume():
            deduplicated = store.resume_interrupted(jobId)
            current = job(store, jobId)
            return {
                "jobId": jobId,
                "state": current["state"],
                "deduplicated": deduplicated,
            }
        return invoke("submit", resume, jobId)

    @server.tool()
    def get_artifact(jobId: str, artifactId: str, offset: StrictInt, limit: StrictInt) -> CallToolResult:
        return invoke("read", lambda: read_artifact(store, jobId, artifactId, offset, limit), jobId)

    @server.tool()
    def replay_case(jobId: str, idempotencyKey: str) -> CallToolResult:
        return invoke("replay", lambda: submit_replay(store, jobId, idempotencyKey), jobId)

    @server.tool()
    def submit_assessment(jobId: str, role: str, assessment: dict[str, JsonValue]) -> CallToolResult:
        def submit():
            if role != PRINCIPAL.get()["role"]:
                raise LabError("auth_forbidden", "assessment role differs from token")
            return assess(store, jobId, role, assessment)
        return invoke("assessment", submit, jobId)

    return server
