from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SensitivityFamily:
    id: str
    candidates: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class SensitivityDeclaration:
    id: str
    group_id: str
    parameter: str
    metric: str
    baseline_level: str
    levels: tuple[str, ...]
    families: tuple[SensitivityFamily, ...]
