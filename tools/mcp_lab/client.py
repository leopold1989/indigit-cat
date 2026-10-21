import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from .errors import LabError
from .json_types import JsonObject
from .service_identity import credentials, validate_descriptor


@asynccontextmanager
async def connected(descriptor: JsonObject, role: str) -> AsyncIterator[Client]:
    try:
        async with _session(descriptor, role) as client:
            yield client
    except* LabError as errors:
        raise business_failure(errors) from None
    except* httpx2.HTTPError as errors:
        raise LabError('recording_failed', 'MCP transport failed; submitted effects remain durable') from errors


def business_failure(error: BaseException) -> LabError:
    match error:
        case LabError():
            return error
        case BaseExceptionGroup(exceptions=children):
            return business_failure(children[0])
        case unexpected:
            raise unexpected


@asynccontextmanager
async def _session(descriptor: JsonObject, role: str) -> AsyncIterator[Client]:
    validate_descriptor(descriptor)
    token = credentials(descriptor, role)
    limits = httpx2.Limits(max_connections=8, max_keepalive_connections=4, keepalive_expiry=30)
    transport = httpx2.AsyncHTTPTransport(retries=0, limits=limits, trust_env=False)
    async with httpx2.AsyncClient(transport=transport, trust_env=False, follow_redirects=False,
            timeout=httpx2.Timeout(connect=5, read=15, write=10, pool=10),
            headers={'Authorization': 'Bearer ' + token}) as http:
        async with Client(streamable_http_client(descriptor['url'], http_client=http), mode='2026-07-28') as client:
            caps = await call(client, 'capabilities', {})
            for field in ('backendId', 'candidateId'):
                if caps[field] != descriptor[field]:
                    raise LabError('identity_mismatch', 'active service identity differs: ' + field)
            if caps['activeCampaignId'] != descriptor['campaignId'] or caps['serviceNonce'] != descriptor['serviceNonce']:
                raise LabError('backend_campaign_mismatch', 'active campaign/service nonce differs')
            yield client


async def call(client: Client, name: str, arguments: JsonObject) -> JsonObject:
    result = await client.call_tool(name, arguments)
    envelope = result.structured_content
    if envelope is None:
        raise LabError('recording_failed', 'MCP returned no structured envelope')
    if not envelope['ok']:
        raise LabError(envelope['error']['code'], envelope['error']['message'])
    return envelope['result']


async def wait_job(client: Client, job_id: str, tick: Callable[[], None] | None = None) -> JsonObject:
    deadline = time.monotonic() + 300
    while True:
        if tick is not None:
            tick()
        result = await call(client, 'get_job', {'jobId': job_id})
        if result['stage'] == 'terminal':
            return result
        if time.monotonic() >= deadline:
            raise LabError('deadline_exceeded', 'bounded job wait exceeded 300 seconds')
        await anyio.sleep(.05)
