import json
from pathlib import Path

from .contracts import canonical
from .files import seal


def logs(directory: Path, private: tuple[bytes, ...], nonces: tuple[str, ...]) -> None:
    changed = []
    for path in directory.glob('*'):
        if path.suffix not in {'.stderr', '.stdout'}:
            continue
        raw = path.read_bytes()
        updated = raw
        for value in private:
            updated = updated.replace(value, b'<private>')
            escaped = json.dumps(value.decode('latin-1'), ensure_ascii=True)[1:-1].encode()
            updated = updated.replace(escaped, b'<private>')
        for nonce in nonces:
            updated = updated.replace(nonce.encode(), b'<private-nonce>')
        if updated != raw:
            path.write_bytes(updated)
            changed.append(path.name)
    seal(directory / 'log-redaction.json', canonical({'changed': changed, 'credentialValuesRetained': False,
         'privateValueHashesRetained': False, 'rawChangedLogsRetained': False}))
