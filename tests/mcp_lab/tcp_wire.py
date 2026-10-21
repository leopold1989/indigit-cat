import json
import time
from contextlib import asynccontextmanager

import anyio
import httpx2
import win32api
import win32con
import win32process
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.process_identity import process_identity


class Wire:
    def __init__(self, path):
        self.path, self.events = path, []

    @staticmethod
    def headers(headers):
        return {key: value for key, value in headers.items() if key.lower() not in
                {"authorization", "proxy-authorization", "cookie", "set-cookie"}}

    async def request(self, request):
        if request.method in {"POST", "DELETE"}:
            self.events.append({"direction": "request", "method": request.method, "url": str(request.url),
                "headers": self.headers(request.headers), "body": json.loads(request.content) if request.content else None})

    async def response(self, response):
        body = None
        if "application/json" in response.headers.get("content-type", ""):
            raw = await response.aread()
            body = json.loads(raw) if raw else None
        self.events.append({"direction": "response", "method": response.request.method,
            "url": str(response.request.url), "status": response.status_code,
            "headers": self.headers(response.headers), "body": body})

    def http(self, token):
        return httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}, trust_env=False,
            event_hooks={"request": [self.request], "response": [self.response]})

    def save(self, tokens):
        raw = canonical(self.events)
        if any(token.encode() in raw for token in tokens.values()):
            raise AssertionError("bearer leaked into wire evidence")
        self.path.write_bytes(raw)


@asynccontextmanager
async def official(wire, url, token, mode="auto"):
    async with wire.http(token) as http:
        async with Client(streamable_http_client(url, http_client=http), mode=mode) as client:
            yield client, http


def business_error(testcase, response, code):
    testcase.assertTrue(response.is_error)
    body = response.structured_content
    testcase.assertIsNotNone(body)
    testcase.assertFalse(body["ok"])
    testcase.assertIsNone(body["result"])
    error = body["error"]
    testcase.assertEqual(error["code"], code, body)
    testcase.assertEqual(set(error), {"code", "message", "campaignId", "jobId", "stage", "simTimeS",
                                    "retryable", "evidenceRefs", "details"})
    testcase.assertEqual(set(error["details"]), {"field", "nativeExitCode", "reason"})
    return body


async def observed_native(store, job_id):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with store.connect() as db:
            row = db.execute("SELECT a.* FROM attempts a JOIN jobs j ON a.attemptId=j.activeAttemptId WHERE j.jobId=? AND a.state='running' AND a.pid IS NOT NULL", (job_id,)).fetchone()
        if row:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, row["pid"])
            try:
                if win32process.GetExitCodeProcess(handle) == win32con.STILL_ACTIVE:
                    actual = process_identity(row["pid"], int(handle))
                    if str(actual["creationFileTime"]) != row["creationFileTime"] or actual["executableHash"] != row["executableHash"]:
                        raise AssertionError("live native identity differs from durable attempt")
                    return actual
            finally:
                handle.Close()
        await anyio.sleep(.005)
    raise AssertionError("no actually alive native attempt observed")
