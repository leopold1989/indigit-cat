import base64
import hashlib

import anyio
from mcp import Client

from tools.mcp_lab.json_types import JsonObject


async def wait_job(client: Client, job_id: str, timeout_s: float = 25) -> JsonObject:
    deadline = anyio.current_time() + timeout_s
    while True:
        result = (await client.call_tool(
            "get_job", {"jobId": job_id})).structured_content
        assert result["ok"], result
        status = result["result"]
        if status["stage"] == "terminal":
            return status
        if anyio.current_time() >= deadline:
            raise AssertionError(f"job did not become terminal: {status}")
        await anyio.sleep(.03)


async def download_artifact(
    client: Client,
    job_id: str,
    artifact_id: str,
) -> JsonObject:
    chunks = []
    offset = 0
    pages = 0
    artifact_sha256 = None
    total_bytes = None
    while True:
        page = (await client.call_tool("get_artifact", {
            "jobId": job_id,
            "artifactId": artifact_id,
            "offset": offset,
            "limit": 16384,
        })).structured_content
        assert page["ok"], page
        body = page["result"]
        chunks.append(base64.b64decode(body["data"]))
        pages += 1
        artifact_sha256 = body["sha256"]
        total_bytes = body["totalBytes"]
        offset = body["nextOffset"]
        if offset is None:
            break
    downloaded = b"".join(chunks)
    return {
        "sha256": hashlib.sha256(downloaded).hexdigest(),
        "declaredSha256": artifact_sha256,
        "bytes": len(downloaded),
        "declaredBytes": total_bytes,
        "pages": pages,
    }
