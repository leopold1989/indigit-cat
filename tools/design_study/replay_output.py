import math
import re
from typing import Final

from .replay_types import NumericalOutcome, ReplayState

REPLAY_LINE: Final = re.compile(
    r"Replay: hash_matches=([01]) structure_matches=([01]) rows=(\d{1,7}) "
    r"max_normalized_difference=([+\-0-9.eE]+|inf)(?: \(([A-Za-z0-9_]+)\))? "
    r"tolerance=([+\-0-9.eE]+) -> (REPRODUCED|MISMATCH)"
    r" \(reproducibility only; scientific validation: UNVALIDATED\)"
)


def parse_replay_output(stdout: str, exit_code: int | None, expected_rows: int) -> NumericalOutcome:
    lines = [line for line in stdout.splitlines() if line.startswith("Replay:")]
    if len(lines) != 1 or (match := REPLAY_LINE.fullmatch(lines[0])) is None:
        return NumericalOutcome(ReplayState.UNKNOWN, reason="missing/ambiguous native replay result")
    hash_flag, structure_flag, rows, difference, column, tolerance, verdict = match.groups()
    try:
        diff, tol = float(difference), float(tolerance)
    except ValueError:
        return NumericalOutcome(ReplayState.UNKNOWN, reason="invalid native replay numeric result")
    hashes, structure, count = hash_flag == "1", structure_flag == "1", int(rows)
    valid = tol == 1e-6 and diff >= 0 and not math.isnan(diff) and count == expected_rows
    reproduced = hashes and structure and diff <= tol
    consistent = (verdict == "REPRODUCED" and exit_code == 0 and reproduced or
                  verdict == "MISMATCH" and exit_code == 1 and not reproduced)
    state = ReplayState.REPRODUCED if valid and consistent and reproduced else ReplayState.MISMATCH
    if not valid or not consistent:
        state = ReplayState.UNKNOWN
    return NumericalOutcome(state, hashes, structure, count, diff if math.isfinite(diff) else None,
                            column, tol, "" if valid and consistent else "inconsistent native replay result")
