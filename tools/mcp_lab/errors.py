class LabError(Exception):
    def __init__(self, code: str, message: str, stage: str = "foundation"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.stage = stage
        self.diagnostic = None

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"

    @property
    def exit_code(self) -> int:
        if self.code in {"path_forbidden", "auth_forbidden"}:
            return 3
        if self.code in {"version_unsupported", "dependency_missing", "job_object_unavailable", "host_incompatible"}:
            return 4
        if self.code in {"idempotency_conflict", "store_busy", "queue_full", "stale_fence", "backend_campaign_mismatch"}:
            return 5
        if self.code in {"billing_unknown", "paused", "resource_exhausted", "identity_unknown", "identity_mismatch", "isolation_failed"}:
            return 6
        if self.code == "requires_host_action":
            return 6
        if self.code in {"artifact_corrupt", "recording_failed", "solver_failed", "replay_mismatch"}:
            return 7
        if self.code == "cancelled":
            return 8
        if self.code in {"deadline_exceeded", "process_exit_unconfirmed"}:
            return 9
        return 2
