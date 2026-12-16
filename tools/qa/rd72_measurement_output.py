"""Write a measurement receipt to a borrowed text stream, or stop.

Callers keep the stream. A failed return may leave a prefix and never a
second document; discard those bytes. Only a strictly advancing, in-range
positive integer write count is accepted.
"""

from __future__ import annotations


def write_complete(stream, text: str) -> bool:
    """Return True only when every character was written and flushed."""
    if not callable(getattr(stream, "write", None)) or not callable(getattr(stream, "flush", None)):
        return False
    try:
        pending = text
        while pending:
            count = stream.write(pending)
            if isinstance(count, bool) or not isinstance(count, int) or count <= 0 or count > len(pending):
                return False
            pending = pending[count:]
        stream.flush()
    except (OSError, UnicodeError, ValueError):
        return False
    return True
