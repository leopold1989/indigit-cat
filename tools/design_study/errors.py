from enum import StrEnum


class ErrorCode(StrEnum):
    INPUT = "invalid_input"
    JSON = "invalid_json"
    DUPLICATE = "duplicate_key"
    SCHEMA = "unsupported_schema"
    DOMAIN = "out_of_domain"
    MISSING = "missing_input"
    BUDGET = "resource_budget"
    IO = "input_io"


class StudyError(Exception):
    """Stable diagnostic fields; exception machinery must retain mutability."""

    code: ErrorCode
    path: str
    reason: str

    def __init__(self, code: ErrorCode, path: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.path = path
        self.reason = reason

    def __str__(self) -> str:
        return f"{self.code}: {self.path}: {self.reason}"
