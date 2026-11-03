# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# Run from explicit ROOT: rtk <fixed Python3.12.6> -X utf8 -B -s <this file> [strict-json.ctest.log]
"""Check real Python decoder semantics; native-unit mode needs a fresh granted CTest log."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Final

ROOT: Final = Path('C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench')
BASE: Final = Path(__file__).resolve().parent


def main() -> None:
    """Record literals separately from actual C++ output; neither is HTTP P/S proof."""
    if Path.cwd().resolve() != ROOT or sys.version_info[:3] != (3, 12, 6) or not sys.dont_write_bytecode:
        raise SystemExit('Explicit ROOT cwd and fixed Python3.12.6 -B -s required')
    if len(sys.argv) not in (1, 2):
        raise SystemExit('Expected no argument or one fresh strict-json.ctest.log path')
    cases = []
    for token, expected_type, expected_sign in [('0', 'int', 1.0), ('-0', 'int', 1.0), ('-0.0', 'float', -1.0)]:
        value = json.loads(token)
        observed = {'token': token, 'type': type(value).__name__, 'sign': math.copysign(1.0, value)}
        if value != 0 or observed['type'] != expected_type or observed['sign'] != expected_sign:
            raise SystemExit('Python zero literal semantics differ: ' + repr(observed))
        cases.append(observed)
    result = {'status': 'PASS_LITERAL_DECODER_ONLY', 'python': sys.version, 'cases': cases,
              'nativeExecutedByProbe': False, 'actualNativeUnitConsumed': False,
              'actualNativePSParity': 'PENDING', 'actualHTTP': 'PENDING'}
    destination = BASE / 'consumer-literal-proof.json'
    if len(sys.argv) == 2:
        source = Path(sys.argv[1]).resolve(strict=True)
        expected = ROOT / '.omo/build/native-signed-zero-20261103/strict-json.ctest.log'
        if source != expected.resolve(strict=True):
            raise SystemExit('Only the fresh packet strict_json log may be consumed')
        raw = source.read_bytes()
        marker = 'SIGNED_ZERO_JSON '
        specimens = [line.split(marker, 1)[1] for line in raw.decode('utf-8').splitlines() if marker in line]
        if len(specimens) != 1:
            raise SystemExit('Expected exactly one actual C++ JSON specimen')
        wire = json.loads(specimens[0])
        for key in ('exactNegative', 'numberNegative'):
            value = wire[key]
            if type(value) is not float or value != 0 or math.copysign(1.0, value) != -1.0:
                raise SystemExit('Actual C++ JSON lost negative zero: ' + key)
        if wire['positive'] != 0 or math.copysign(1.0, wire['positive']) != 1.0:
            raise SystemExit('Actual C++ JSON changed positive zero')
        result.update(status='PASS_ACTUAL_NATIVE_UNIT_DECODER', actualNativeUnitConsumed=True,
                      nativeLog=str(source), nativeLogSha256=hashlib.sha256(raw).hexdigest(),
                      actualCppJSON=specimens[0])
        destination = BASE / 'new-grant-attempt-001/consumer-native-unit-proof.json'
    with destination.open('x', encoding='utf-8') as output:
        output.write(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
