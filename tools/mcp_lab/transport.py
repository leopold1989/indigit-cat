import hashlib
import secrets
from contextvars import ContextVar
from pathlib import Path

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .contracts import canonical, decode
from .errors import LabError
from .files import seal
from .json_types import JsonObject
from .store_types import uid
from .windows_security import protect_directory

PRINCIPAL: ContextVar[JsonObject | None] = ContextVar("mcp_lab_principal", default=None)
PERMISSIONS = {"A": ["submit", "read", "assessment"], "B": ["submit", "read", "assessment"],
               "operator": ["submit", "read", "cancel", "replay"], "reader": ["read"]}


def issue_token(directory: Path, campaign_id: str, role: str) -> tuple[Path, str]:
    if role not in PERMISSIONS:
        raise LabError("auth_forbidden", "unregistered token role")
    protect_directory(directory)
    token = secrets.token_urlsafe(32)
    path = directory / (uid() + ".json")
    seal(path, canonical({"tokenId": path.stem, "campaignId": campaign_id, "role": role,
                          "permissions": PERMISSIONS[role], "token": token}))
    return path, token


class Gate:
    def __init__(self, app: ASGIApp, *, port: int, campaign_id: str, credentials: list[Path]):
        self.app, self.campaign_id = app, campaign_id
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.origins = {"http://" + host for host in self.hosts}
        self.tokens = []
        self.sessions = {}
        for path in credentials:
            data = decode(path.read_bytes())
            if set(data) != {"tokenId", "campaignId", "role", "permissions", "token"} or data["campaignId"] != campaign_id:
                raise LabError("auth_forbidden", "credential scope differs from active campaign")
            if data["role"] not in PERMISSIONS or data["permissions"] != PERMISSIONS[data["role"]]:
                raise LabError("auth_forbidden", "credential permissions differ from registered role")
            token = data.pop("token")
            self.tokens.append((hashlib.sha256(token.encode()).digest(), data))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = scope["headers"]
        values = {key: [v.decode("latin1") for k, v in headers if k == key] for key in (b"host", b"origin", b"authorization")}
        status, reason = 0, ""
        if len(values[b"host"]) != 1 or values[b"host"][0] not in self.hosts:
            status, reason = 403, "Host forbidden"
        elif len(values[b"origin"]) > 1 or any(origin not in self.origins for origin in values[b"origin"]):
            status, reason = 403, "Origin forbidden"
        elif scope["path"] != "/mcp":
            status, reason = 404, "MCP path unavailable"
        auth = values[b"authorization"]
        digest = hashlib.sha256(auth[0][7:].encode()).digest() if len(auth) == 1 and auth[0].startswith("Bearer ") else None
        principal = next((data for expected, data in self.tokens if digest is not None and secrets.compare_digest(expected, digest)), None)
        if not status and principal is None:
            status, reason = (401 if not auth else 403), "Bearer authorization required"
        if status:
            await JSONResponse({"error": reason}, status_code=status)(scope, receive, send)
            return
        session_id = next((v.decode("ascii") for k, v in headers if k == b"mcp-session-id"), None)
        if session_id in self.sessions and self.sessions[session_id] != principal["tokenId"]:
            await JSONResponse({"error": "session authorization differs"}, status_code=403)(scope, receive, send)
            return
        body = bytearray()
        if scope["method"] == "POST":
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body.extend(message.get("body", b""))
                if len(body) > 262144:
                    await JSONResponse({"error": "inputBytes exceeded"}, status_code=413)(scope, receive, send)
                    return
                if not message.get("more_body", False):
                    break
            try:
                document = decode(bytes(body))
            except LabError as error:
                await JSONResponse({"error": error.code}, status_code=400)(scope, receive, send)
                return
            if isinstance(document, dict) and document.get("method") == "initialize":
                params = document.get("params", {})
                if params.get("protocolVersion") != "2025-11-25" or params.get("clientInfo") != {"name": "mcp", "version": "0.1.0"}:
                    await JSONResponse({"error": "host_incompatible", "testedLegacy": "official SDK 2.3.0 default Client / 2025-11-25"},
                                       status_code=403)(scope, receive, send)
                    return
        delivered = False

        async def buffered_receive():
            nonlocal delivered
            if scope["method"] == "POST" and not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        context = PRINCIPAL.set(principal)
        async def scoped_send(message):
            if message["type"] == "http.response.start":
                issued = next((v.decode("ascii") for k, v in message.get("headers", []) if k.lower() == b"mcp-session-id"), None)
                if issued:
                    self.sessions[issued] = principal["tokenId"]
                if scope["method"] == "DELETE" and message["status"] == 200:
                    self.sessions.pop(session_id, None)
            await send(message)
        try:
            await self.app(scope, buffered_receive, scoped_send)
        finally:
            PRINCIPAL.reset(context)
