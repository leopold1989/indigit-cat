"""Package an explicitly selected local flow.json as an offline HTML viewer."""

import argparse
import json
from pathlib import Path
import sys


BYTE_LIMIT = 12 * 1024 * 1024
RESOURCE_DIR = Path(__file__).resolve().parent


def _reject_constant(value):
    raise ValueError(f"nonfinite JSON constant: {value}")


def bundle(flow_path: Path, output_path: Path) -> Path:
    """Bound reads, escape data, inline local resources, exclusively create HTML.

    Package semantics are deliberately adjudicated by the same JS validator as
    file import. This function establishes neither identity nor science status.
    """
    with flow_path.open("rb") as stream:
        raw = stream.read(BYTE_LIMIT + 1)
    if len(raw) > BYTE_LIMIT:
        raise ValueError("flow JSON exceeds 12 MiB")
    try:
        value = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
        data = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid UTF-8 JSON") from error
    data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    html = (RESOURCE_DIR / "smoke_viewer.html").read_text(encoding="utf-8")
    slots = {
        "<!-- FLOW_DATA -->": data,
        '<script src="smoke_flow.js"></script>': '<script>\n'
        + (RESOURCE_DIR / "smoke_flow.js").read_text(encoding="utf-8") + '\n</script>',
        '<script src="smoke_viewer.js"></script>': '<script>\n'
        + (RESOURCE_DIR / "smoke_viewer.js").read_text(encoding="utf-8") + '\n</script>',
    }
    for slot, replacement in slots.items():
        if html.count(slot) != 1:
            raise ValueError("viewer template must have exactly one of each slot")
        html = html.replace(slot, replacement)
    created = False
    try:
        with output_path.open("x", encoding="utf-8", newline="\n") as stream:
            created = True
            stream.write(html)
    except OSError:
        # A failed write must not leave an apparently complete viewer. Never
        # remove a preexisting output if exclusive creation itself failed.
        if created:
            output_path.unlink(missing_ok=True)
        raise
    return output_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flow", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        output = bundle(args.flow, args.output)
    except (OSError, ValueError) as error:
        print(f"smoke-preview: {error}", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
