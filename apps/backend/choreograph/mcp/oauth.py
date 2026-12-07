"""OAuth grants for explicit, temporary access to one guest workspace."""

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode, urlsplit, urlunsplit
from uuid import uuid4

from fastapi import Depends, Path, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from choreograph.contracts import MutationView
from choreograph.errors import DomainError
from choreograph.models import Idempotency, Workspace
from choreograph.persistence import repo_first, repo_rows, workspace_lock
from choreograph.sessions import COOKIE, digest, find_workspace, require_csrf
from choreograph.verification import require_verification

from .configuration import CUSTOMER_SCOPE, McpScope

SCOPE = CUSTOMER_SCOPE
_CODE = "mcp_code"
_GRANT = "mcp_grant"
_CODE_TTL = timedelta(minutes=3)
_MAX_PENDING = 4
_MAX_GRANTS = 4
_OPAQUE = re.compile(r"[A-Za-z0-9_-]{43,128}", re.ASCII)
_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}", re.ASCII)
_VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}", re.ASCII)
_GRANT_ID_PATTERN = r"^[0-9a-f]{32}$"
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_NO_STORE = {"cache-control": "no-store", "pragma": "no-cache"}


@dataclass(frozen=True)
class OAuthClient:
    name: str
    redirect_uris: tuple[str, ...]
    loopback_ports: bool = False


# Pin the exact public identities and registered callbacks. They are client
# allowlist values, never URLs for the server to fetch. Hosted interoperability
# is exercised separately on the supported clients.
_PUBLIC_CLIENTS = {
    "https://chatgpt.com/oauth/codex/client.json": OAuthClient(
        "Codex", ("http://127.0.0.1/callback", "http://localhost/callback"), loopback_ports=True
    ),
    "https://claude.ai/oauth/mcp-oauth-client-metadata": OAuthClient(
        "Claude", ("https://claude.ai/api/mcp/auth_callback",)
    ),
    "https://claude.ai/oauth/claude-code-client-metadata": OAuthClient(
        "Claude Code", ("http://localhost/callback", "http://127.0.0.1/callback"), loopback_ports=True
    ),
}


class OAuthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(min_length=1, max_length=256)
    redirect_uri: str = Field(min_length=1, max_length=512)
    response_type: str = Field(min_length=1, max_length=32)
    code_challenge: str = Field(min_length=1, max_length=128)
    code_challenge_method: str = Field(min_length=1, max_length=16)
    state: str = Field(min_length=1, max_length=512)
    resource: str = Field(min_length=1, max_length=512)
    scope: str = Field(default="", max_length=128)


class ConsentContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: OAuthRequest


class ApproveConsent(ConsentContext):
    generation: int = Field(strict=True, ge=1)
    allow_direct_booking: bool = Field(default=False, strict=True)


class McpApprovalResult(BaseModel):
    redirect_url: str
    grant_id: str = Field(pattern=_GRANT_ID_PATTERN)


class McpAuthorizationReceipt(BaseModel):
    connected: bool


class TokenExchange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grant_type: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=1, max_length=128)
    code_verifier: str = Field(min_length=1, max_length=128)
    client_id: str = Field(min_length=1, max_length=256)
    redirect_uri: str = Field(min_length=1, max_length=512)
    resource: str = Field(min_length=1, max_length=512)


class DisconnectGrant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generation: int = Field(strict=True, ge=1)
    revision: int | None = Field(default=None, strict=True, ge=1)
    grant_id: str = Field(pattern=_GRANT_ID_PATTERN)


@dataclass(frozen=True)
class ActiveGrant:
    id: str
    client_id: str
    client: str
    expires_at: datetime
    scope: McpScope
    allow_direct_booking: bool = False


class OAuthError(Exception):
    def __init__(self, error: str, description: str, status: int = 400):
        self.error = error
        self.description = description
        self.status = status

    def response(self) -> JSONResponse:
        return JSONResponse(
            {"error": self.error, "error_description": self.description},
            status_code=self.status,
            headers=_NO_STORE,
        )


def _callback_allowed(client: OAuthClient, value: str) -> bool:
    if not value.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        return False
    if value in client.redirect_uris:
        return True
    if not client.loopback_ports:
        return False
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
        if parsed.scheme != "http" or host not in _LOOPBACK or not port:
            return False
        authority = f"[{host}]" if host == "::1" else host
        if parsed.netloc != f"{authority}:{port}":
            return False
        # RFC 8252 native callback port exception. The other URI components
        # still match the corresponding registration exactly.
        normalized = urlunsplit(parsed._replace(netloc=authority))
        return normalized == value.replace(f"{authority}:{port}", authority, 1) and normalized in client.redirect_uris
    except ValueError:
        return False


def _validate_client(app, params: OAuthRequest) -> tuple[OAuthClient, McpScope]:
    clients = getattr(app.state, "mcp_clients", None) or {}
    client = clients.get(params.client_id) or _PUBLIC_CLIENTS.get(params.client_id)
    if not client or not _callback_allowed(client, params.redirect_uri):
        raise DomainError("MCP_CLIENT_UNSUPPORTED", "This assistant or callback is unavailable.", 400)
    scope = app.state.mcp_config.scope_for_resource(params.resource)
    if (
        scope is None
        or params.response_type != "code"
        or params.code_challenge_method != "S256"
        or not _CHALLENGE.fullmatch(params.code_challenge)
        or params.scope not in {"", scope}
        or not params.state.isascii()
        or any(ord(c) < 32 or ord(c) == 127 for c in params.state)
    ):
        raise DomainError("MCP_REQUEST_INVALID", "Start a new connection in your assistant.", 400)
    return client, scope


def _redirect(params: OAuthRequest, issuer: str, **payload: str) -> str:
    uri = urlsplit(params.redirect_uri)
    query = urlencode({**payload, "state": params.state, "iss": issuer})
    return urlunsplit(uri._replace(query=f"{uri.query}&{query}" if uri.query else query))


def _row_key(kind: str, raw: str) -> str:
    return digest(f"choreograph:{kind}:v1:{raw}")


def _workspace(db, workspace_id, now: datetime, *, lock: bool) -> Workspace | None:
    workspace = repo_first(db, Workspace, filters={"id": workspace_id}, lock=lock)
    if workspace is None:
        return None
    if lock:
        workspace_lock(db, workspace)
    return workspace if workspace.active and workspace.expires_at > now else None


def _active(row: Idempotency, workspace: Workspace, now: datetime) -> bool:
    return (
        workspace.active
        and workspace.expires_at > now
        and row.result["generation"] == workspace.generation
        and row.result["expires_at"] > now.timestamp()
    )


def _rows(db, workspace: Workspace, operation: str) -> list[Idempotency]:
    return repo_rows(db, Idempotency, filters={"workspace_id": workspace.id, "operation": operation})


def _prune(db, workspace: Workspace, operation: str, now: datetime) -> list[Idempotency]:
    current = []
    for row in _rows(db, workspace, operation):
        if _active(row, workspace, now):
            current.append(row)
        else:
            db.delete(row)
    return current


def _find_credential(db, kind: str, value: str, now: datetime, *, lock: bool):
    if not _OPAQUE.fullmatch(value):
        return None, None
    filters = {"key": _row_key(kind, value), "operation": kind}
    row = repo_first(db, Idempotency, filters=filters)
    if row is None:
        return None, None
    workspace = _workspace(db, row.workspace_id, now, lock=lock)
    if workspace is None:
        return None, None
    if lock:
        # Reread after taking the workspace lock. Reset and disconnect take the
        # same lock; older object snapshots also fail their generation/CAS.
        row = repo_first(db, Idempotency, filters={**filters, "workspace_id": workspace.id})
    if row is None or not _active(row, workspace, now):
        return None, None
    return workspace, row


def _grant_view(row: Idempotency) -> ActiveGrant:
    data = row.result
    return ActiveGrant(
        id=data["grant_id"],
        client_id=data["client_id"],
        client=data["client"],
        expires_at=datetime.fromtimestamp(data["expires_at"], UTC),
        scope=data["scope"],
        allow_direct_booking=data["scope"] == CUSTOMER_SCOPE and data.get("allow_direct_booking") is True,
    )


def list_grants(
    db, workspace: Workspace, now: datetime, *, scope: McpScope | None = CUSTOMER_SCOPE,
) -> list[dict[str, str | bool]]:
    return [
        {"id": grant.id, "client": grant.client, "expires_at": grant.expires_at.isoformat(),
         "allow_direct_booking": grant.allow_direct_booking}
        for row in _rows(db, workspace, _GRANT)
        if _active(row, workspace, now) and (scope is None or row.result["scope"] == scope)
        for grant in [_grant_view(row)]
    ]


def resolve_grant(
    db, token: str, now: datetime, *, resource: str, scope: McpScope = CUSTOMER_SCOPE, lock: bool = True,
) -> tuple[Workspace, ActiveGrant]:
    workspace, row = _find_credential(db, _GRANT, token, now, lock=lock)
    if workspace is None or row.result["resource"] != resource or row.result["scope"] != scope:
        raise DomainError("MCP_CONNECT_REQUIRED", "Connect this assistant to your Juniper demo first.", 401)
    return workspace, _grant_view(row)


def _new_code(
    db, workspace: Workspace, params: OAuthRequest, client: OAuthClient, scope: McpScope, now: datetime,
    *, allow_direct_booking: bool,
) -> tuple[str, str]:
    active = _prune(db, workspace, _CODE, now)
    for entry in sorted(active, key=lambda row: row.result["expires_at"])[:max(0, len(active) - _MAX_PENDING + 1)]:
        db.delete(entry)
    raw = secrets.token_urlsafe(32)
    grant_id = uuid4().hex
    key = _row_key(_CODE, raw)
    db.add(Idempotency(
        workspace_id=workspace.id, key=key, operation=_CODE, request_hash=key,
        result={
            "grant_id": grant_id,
            "client_id": params.client_id, "client": client.name, "redirect_uri": params.redirect_uri,
            "resource": params.resource, "scope": scope, "challenge": params.code_challenge,
            "generation": workspace.generation, "allow_direct_booking": allow_direct_booking,
            "expires_at": min(workspace.expires_at, now + _CODE_TTL).timestamp(),
        },
    ))
    return raw, grant_id


def _exchange(db, params: TokenExchange, now: datetime, scope: McpScope | None) -> dict[str, object]:
    if params.grant_type != "authorization_code":
        raise OAuthError("unsupported_grant_type", "Only the authorization code grant is supported.")
    if scope is None:
        raise OAuthError("invalid_target", "Use the MCP resource for this authorization.")
    if not _VERIFIER.fullmatch(params.code_verifier):
        raise OAuthError("invalid_grant", "Start a new connection in your assistant.")

    workspace, code = _find_credential(db, _CODE, params.code, now, lock=True)
    provided = base64.urlsafe_b64encode(hashlib.sha256(params.code_verifier.encode("ascii")).digest()).decode().rstrip("=")
    if workspace is None or (
        code.result["client_id"] != params.client_id
        or code.result["redirect_uri"] != params.redirect_uri
        or code.result["resource"] != params.resource
        or code.result.get("scope", CUSTOMER_SCOPE) != scope
        or not hmac.compare_digest(code.result["challenge"], provided)
    ):
        raise OAuthError("invalid_grant", "Start a new connection in your assistant.")

    remaining = int((workspace.expires_at - now).total_seconds())
    if remaining < 1:
        raise OAuthError("invalid_grant", "Start a new demo and connect again.")
    active = _prune(db, workspace, _GRANT, now)
    if len(active) >= _MAX_GRANTS:
        raise OAuthError("invalid_grant", "Disconnect an assistant in this demo before connecting another.")
    token = secrets.token_urlsafe(48)
    key = _row_key(_GRANT, token)
    db.add(Idempotency(
        workspace_id=workspace.id, key=key, operation=_GRANT, request_hash=key,
        result={
            "grant_id": code.result.get("grant_id") or uuid4().hex,
            "client_id": params.client_id, "client": code.result["client"],
            "generation": workspace.generation, "expires_at": now.timestamp() + remaining,
            "resource": params.resource, "scope": scope,
            "allow_direct_booking": scope == CUSTOMER_SCOPE and code.result.get("allow_direct_booking") is True,
        },
    ))
    db.delete(code)
    workspace.revision += 1
    return {"access_token": token, "token_type": "Bearer", "scope": scope, "expires_in": remaining}


def install_oauth_routes(app):
    database = Depends(app.state.unit_of_work, scope="function")

    @app.post("/v1/mcp/consent")
    def consent(body: ConsentContext):
        client, scope = _validate_client(app, body.request)
        return JSONResponse(
            {"assistant": client.name, "scope": scope,
             "cancel_url": _redirect(body.request, app.state.settings.origin, error="access_denied")},
            headers=_NO_STORE,
        )

    @app.post("/v1/mcp/authorize")
    def authorize(body: ApproveConsent, request: Request, response: Response, db=database) -> McpApprovalResult:
        client, scope = _validate_client(app, body.request)
        if body.allow_direct_booking and scope != CUSTOMER_SCOPE:
            raise DomainError("MCP_REQUEST_INVALID", "Direct booking is available for Customer connections.", 400)
        token = request.cookies.get(COOKIE)
        if not token or len(token) > 128:
            raise DomainError("SESSION_REQUIRED", "Start a new demo to continue.", 401)
        # CSRF is session-bound and independent of the database. Do the
        # network check before taking the workspace lock.
        require_csrf(token, request.headers.get("x-csrf-token"), app.state.settings.bridge_secret)
        require_verification(app, request, "mcp")
        workspace, _ = app.state.authorize(request, db, body)
        workspace_lock(db, workspace)
        code, grant_id = _new_code(
            db, workspace, body.request, client, scope, app.state.clock(),
            allow_direct_booking=body.allow_direct_booking,
        )
        response.headers.update(_NO_STORE)
        return McpApprovalResult(
            redirect_url=_redirect(body.request, app.state.settings.origin, code=code), grant_id=grant_id,
        )

    @app.get("/v1/mcp/authorization/{grant_id}")
    def authorization_receipt(
        grant_id: Annotated[str, Path(pattern=_GRANT_ID_PATTERN)], request: Request, response: Response, db=database,
    ) -> McpAuthorizationReceipt:
        now = app.state.clock()
        workspace = find_workspace(db, request.cookies.get(COOKIE), now)
        connected = any(
            row.result["grant_id"] == grant_id and _active(row, workspace, now)
            for row in _rows(db, workspace, _GRANT)
        )
        response.headers.update(_NO_STORE)
        return McpAuthorizationReceipt(connected=connected)

    @app.post("/v1/mcp/token")
    def token(body: dict, db=database):
        try:
            params = TokenExchange.model_validate(body)
            scope = app.state.mcp_config.scope_for_resource(params.resource)
            result = _exchange(db, params, app.state.clock(), scope)
        except ValidationError:
            return OAuthError("invalid_request", "Send the authorization code and matching PKCE fields.").response()
        except OAuthError as error:
            return error.response()
        return JSONResponse(result, headers=_NO_STORE)

    @app.post("/v1/mcp/disconnect", response_model=MutationView)
    def disconnect(body: DisconnectGrant, request: Request, db=database):
        workspace, browser_token = app.state.authorize(request, db, body)
        workspace_lock(db, workspace)
        grant = next((row for row in _rows(db, workspace, _GRANT) if row.result["grant_id"] == body.grant_id), None)
        if grant is not None:
            db.delete(grant)
            workspace.revision += 1
        return MutationView(
            state=app.state.full_view(db, workspace, browser_token),
            request_id=None, applied_revision=workspace.revision, replayed=grant is None,
        )
