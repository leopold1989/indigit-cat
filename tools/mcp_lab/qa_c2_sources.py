import argparse
import urllib.request
import sys
from pathlib import Path

from .contracts import canonical
from .files import seal, sha256
from .guard_wire import digest
from .live_gateway import GatewayRegistration


def capture(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=False)
    registration = GatewayRegistration.capture()
    gateway = output / 'gateway'
    gateway.mkdir()
    for name, expected in registration.source_hashes:
        raw = (registration.package_root / name).read_bytes()
        if digest(raw) != expected:
            raise RuntimeError('registered source changed before archive')
        target = gateway / name
        target.parent.mkdir(parents=True, exist_ok=True)
        seal(target, raw)
    url = 'https://raw.githubusercontent.com/openai/codex/4ebc485ca321243727539187169425fcf972f2c4/codex-rs/protocol/src/models.rs'
    with urllib.request.urlopen(url, timeout=15) as response:
        raw = response.read(3145729)
        if response.status != 200 or len(raw) > 3145728:
            raise RuntimeError('fixed primary source unavailable or over limit')
    seal(output / 'codex-models.rs', raw)
    seal(output / 'source-manifest.json', canonical({'codexModels': {'url': url, 'sha256': digest(raw)},
        'gateway': registration.projection(), 'files': {path.relative_to(output).as_posix(): sha256(path)
            for path in output.rglob('*') if path.is_file()}, 'canonicalUsageContentsRead': False,
        'budgetFinding': 'sendBudget created at ingress; logCtx.executionBudget has no assignment in installed sources; reserved/policyVersion/logicalRequestId remain optional',
        'sdkProtocolArchive': 'experiments/mcp-lab-qa/c2-protocol-sources-20261020'}))
    print('fixed source archive complete; generation=0; canonical usage contents read=false')


def capture_client(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=False)
    url = 'https://raw.githubusercontent.com/openai/codex/4ebc485ca321243727539187169425fcf972f2c4/codex-rs/core/src/client.rs'
    with urllib.request.urlopen(url, timeout=15) as response:
        raw = response.read(3145729)
        if response.status != 200 or len(raw) > 3145728:
            raise RuntimeError('fixed primary source unavailable or over limit')
    seal(output / 'codex-client.rs', raw)
    seal(output / 'manifest.json', canonical({'url': url, 'sha256': digest(raw),
        'finding': 'x-codex-routing-hint declared constant and inserted from original responses metadata for HTTP and WebSocket; header value stays memory-only',
        'generation': False}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--client', action='store_true')
    args = parser.parse_args()
    if args.worker:
        (capture_client if args.client else capture)(args.output)
    else:
        from .qa import Evidence
        evidence = Evidence(args.output)
        evidence.run('capture', [sys.executable, '-m', 'tools.mcp_lab.qa_c2_sources', '--worker',
            '--output', str(evidence.path / 'archive')] + (['--client'] if args.client else []), timeout_s=45)
