import unittest

import h11

from guard_support import sse
from support import workspace
from test_rejected_capture import fixture_binding, rejected_event
from tools.mcp_lab.errors import LabError
from tools.mcp_lab import guard_http
from tools.mcp_lab.guard_scan import EarlyScan


class OneReadSocket:
    def __init__(self, raw: bytes):
        self.raw, self.reads, self.closed = raw, 0, False

    def recv(self, size: int) -> bytes:
        self.reads += 1
        if self.reads != 1 or self.closed:
            raise AssertionError('reject path performed another socket read')
        return self.raw

    def close(self) -> None:
        self.closed = True


def chunked(parts: list[bytes]) -> bytes:
    return (b'HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\n' +
            b''.join(f'{len(part):x}\r\n'.encode() + part + b'\r\n' for part in parts) + b'0\r\n\r\n')


class RejectedHttpBufferTests(unittest.TestCase):
    def exercise(self, tail: bytes, private: tuple[bytes, ...] = ()):
        root = workspace(self)
        scanner = EarlyScan(private=private, rejected_directory=root)
        peer = OneReadSocket(chunked([sse([rejected_event()]), tail]))
        protocol = h11.Connection(h11.CLIENT)
        with self.assertRaises(LabError) as first:
            guard_http.receive(peer, protocol, lambda: None, eof_required=True, on_data=scanner.feed)
        peer.close()
        eof = guard_http.already_read(protocol, scanner.remember, lambda: None)
        scanner.capture(check=lambda: None, binding=fixture_binding, eof_observed=eof)
        self.assertEqual(peer.reads, 1)
        self.assertTrue(peer.closed)
        self.assertEqual(first.exception.message, 'wire structure denied by guard-text-1')
        return root, scanner

    def test_later_http_chunk_in_same_recv_secret_suppresses_prefix(self):
        marker = b'fixture-e02-buffer-secret'
        tail = sse([rejected_event()]).replace(b'ordinary data; shell is only a word', marker).replace(b'-', b'\\u002d')
        root, scanner = self.exercise(tail, (marker,))
        self.assertEqual(scanner.observations['rejectedCapture']['reason'], 'secret_reflection')
        self.assertFalse((root / 'provider-rejected-prefix.sse').exists())

    def test_later_http_chunk_in_same_recv_incomplete_json_suppresses_prefix(self):
        root, scanner = self.exercise(b'data: {"fixture_tail":"\\u')
        self.assertEqual(scanner.observations['rejectedCapture']['status'], 'suppressed')
        self.assertFalse((root / 'provider-rejected-prefix.sse').exists())

    def test_all_safe_http_chunks_checked_but_only_trigger_prefix_published(self):
        tail = sse([rejected_event()])
        root, scanner = self.exercise(tail)
        self.assertEqual(scanner.observations['rejectedCapture']['status'], 'captured')
        self.assertEqual((root / 'provider-rejected-prefix.sse').read_bytes(), sse([rejected_event()]))
        self.assertEqual(bytes(scanner.raw), sse([rejected_event()]) + tail)

    def test_buffered_http_trailer_or_suffix_cannot_publish_original(self):
        root = workspace(self)
        base = chunked([sse([rejected_event()])])
        for label, raw in (('suffix', base + b'HTTP/1.1 200 OK\r\n\r\n'),
                           ('trailer', base[:-5] + b'0\r\nFixture-Trailer: denied\r\n\r\n')):
            directory = root / label
            directory.mkdir()
            scanner = EarlyScan(rejected_directory=directory)
            protocol = h11.Connection(h11.CLIENT)
            peer = OneReadSocket(raw)
            with self.assertRaises(LabError):
                guard_http.receive(peer, protocol, lambda: None, on_data=scanner.feed)
            first = scanner.failure
            peer.close()
            with self.assertRaises(LabError):
                guard_http.already_read(protocol, scanner.remember, lambda: None)
            self.assertEqual(scanner.failure, first)
            self.assertEqual(peer.reads, 1)
            self.assertFalse(list(directory.glob('provider-rejected*')))
