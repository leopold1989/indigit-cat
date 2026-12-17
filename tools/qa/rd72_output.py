"""Write one text or bytes payload to a borrowed stream, or stop.

Callers keep the stream. A failed return may leave a prefix and never a
second document; discard those bytes. Only a strictly advancing, in-range
positive integer write count is accepted.
"""

from __future__ import annotations


def write_complete(stream, payload: str | bytes) -> bool:
    """Return True only when every character or byte was written and flushed."""
    if not callable(getattr(stream, "write", None)) or not callable(getattr(stream, "flush", None)):
        return False
    try:
        pending = payload
        while pending:
            count = stream.write(pending)
            if isinstance(count, bool) or not isinstance(count, int) or count <= 0 or count > len(pending):
                return False
            pending = pending[count:]
        stream.flush()
    except (OSError, UnicodeError, ValueError):
        return False
    return True


def binary_interface(stream):
    """Return the explicit binary interface, or None when it is missing or refuses.

    AttributeError, OSError, and ValueError from the getter are refusal.
    Any other exception propagates. The caller keeps the stream.
    """
    try:
        return stream.buffer
    except (AttributeError, OSError, ValueError):
        return None
