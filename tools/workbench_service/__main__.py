"""Trusted launcher: fixed Python, approved registry, private readiness descriptor."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import site
import sys
import threading


def configure_runtime(path: Path) -> None:
    """Load the explicitly selected, already registered lab runtime, never user site."""
    if site.ENABLE_USER_SITE:
        raise SystemExit('Launch with PYTHONNOUSERSITE=1')
    for package, version in [('pywin32', '312'), ('jsonschema', '4.26.0')]:
        metadata = path / f'{package}-{version}.dist-info' / 'METADATA'
        if not metadata.is_file() or f'Version: {version}\n' not in metadata.read_text(encoding='utf-8'):
            raise SystemExit('Registered lab dependency unavailable: ' + str(metadata))
    site.addsitedir(str(path.resolve(strict=True)))


def main() -> None:
    if sys.version_info[:3] != (3, 12, 6):
        raise SystemExit('Python 3.12.6 required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registry', type=Path, required=True)
    parser.add_argument('--store', type=Path, required=True)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--runtime-site', type=Path, default=os.environ.get('WORKBENCH_RUNTIME_SITE'), required='WORKBENCH_RUNTIME_SITE' not in os.environ)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('Port must be 0..65535; binding is always 127.0.0.1')
    configure_runtime(args.runtime_site)
    from .application import Application, Registry
    from .contracts import encoded
    from .http_api import Server
    app = Application(args.store, Registry(args.registry))
    try:
        with Server(app, args.port) as server:
            descriptor = app.directory / 'session.json'
            descriptor.write_bytes(encoded({'url': server.origin, 'token': server.token}))
            print(json.dumps({'url': server.origin, 'sessionFile': str(descriptor)}), flush=True)

            def shutdown() -> None:
                server.shutdown()

            def control() -> None:
                for line in sys.stdin:
                    if line.strip() == 'shutdown':
                        shutdown()
                        return
                # The trusted launcher closing its control pipe revokes this service.
                shutdown()

            threading.Thread(target=control, name='workbench-control', daemon=True).start()
            signal.signal(signal.SIGINT, lambda *_: threading.Thread(target=shutdown).start())
            try:
                server.serve_forever(poll_interval=.05)
            finally:
                descriptor.unlink(missing_ok=True)
    finally:
        app.close()


if __name__ == '__main__':
    main()
