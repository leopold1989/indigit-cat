import hashlib
import json
from pathlib import Path

from .candidate import Candidate, ROOT
from .contracts import canonical
from .files import seal, sha256


def freeze_inputs(directory: Path) -> str:
    base = Candidate.capture()
    paths = [p for parent in ('tools/mcp_lab', 'tests/mcp_lab') for p in (ROOT / parent).rglob('*')
             if p.is_file() and '__pycache__' not in p.parts]
    paths += [ROOT / name for name in ('docs/ENVIRONMENT.md', 'tools/versions.json', 'docs/design/DES-024.md')]
    value = {'baseCandidate': json.loads(base.identity), 'files': {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted(paths)}}
    raw = canonical(value)
    seal(directory / 'source-inputs.json', raw)
    return hashlib.sha256(raw).hexdigest()
