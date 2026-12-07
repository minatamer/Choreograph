"""Exercise browser consent and bound OAuth credentials against isolated object storage."""

import base64
import hashlib
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_requests import NOW

from choreograph.api import create_app
from choreograph.errors import DomainError
from choreograph.mcp.configuration import BUSINESS_SCOPE, McpConfiguration, business_resource
from choreograph.mcp.oauth import SCOPE, OAuthClient, list_grants, resolve_grant
from choreograph.models import Idempotency
from choreograph.persistence import Session, repo_rows

pytestmark = pytest.mark.parametrize("database", ["objects"], indirect=True)

RESOURCE = "http://127.0.0.1:45863/mcp"
BUSINESS_RESOURCE = business_resource(RESOURCE)
LOCAL_CLIENT = "loopback-test-client"
CALLBACK = "http://127.0.0.1:49812/callback"
VERIFIER = "local-example-oauth-verifier-" + "v" * 25
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")


class FixtureVerification:
    def __init__(self):
        self.issued = {}

    def verify(self, proof, action, binding):
        return self.issued.pop(proof, None) == (action, binding)

    def proof(self, action):
        nonce, proof = str(uuid4()), uuid4().hex
        self.issued[proof] = (action, nonce)
        return {"idempotency-key": nonce, "x-turnstile-token": proof}


@pytest.fixture
def visitor(database):
    engine, settings = database
    clock = [NOW]
    verification = FixtureVerification()
    config = McpConfiguration(RESOURCE, lambda _proof: False,
                              {LOCAL_CLIENT: OAuthClient("Local SDK fixture", (CALLBACK,))},
                              business_resource=BUSINESS_RESOURCE)
    app = create_app(settings, engine, lambda: clock[0], verification_provider=verification, mcp_config=config)
    headers = {"x-choreograph-bridge": settings.bridge_secret, "origin": settings.origin}
    with TestClient(app) as client:
        started = client.post(
            "/v1/session", headers={**headers, **verification.proof("workspace")}, json={"timezone": "UTC"}
        )
        assert started.status_code == 200
        yield app, engine, client, headers, started.json(), verification, clock


def request(**changes):
    return {
        "client_id": LOCAL_CLIENT, "redirect_uri": CALLBACK, "response_type": "code",
        "code_challenge": CHALLENGE, "code_challenge_method": "S256", "state": "client-state",
        "resource": RESOURCE, "scope": SCOPE, **changes,
    }


def approve(visitor, params=None, *, allow_direct_booking=None, **extras):
    _, _, client, headers, state, verification, _ = visitor
    body = {"generation": state["generation"], "request": params or request()}
    if allow_direct_booking is not None:
        body["allow_direct_booking"] = allow_direct_booking
    return client.post(
        "/v1/mcp/authorize",
        json=body,
        headers={"x-csrf-token": state["csrf"], **headers, **verification.proof("mcp"), **extras},
    )


def issue_approval(visitor, params=None, *, allow_direct_booking=None):
    reply = approve(visitor, params, allow_direct_booking=allow_direct_booking)
    assert reply.status_code == 200, reply.json()
    redirect = urlsplit(reply.json()["redirect_url"])
    query = parse_qs(redirect.query)
    assert urlsplit((params or request())["redirect_uri"]).netloc == redirect.netloc
    assert query["iss"] == [visitor[0].state.settings.origin]
    assert query["state"] == [(params or request())["state"]]
    return query["code"][0], reply.json()["grant_id"]


def issue_code(visitor, params=None, *, allow_direct_booking=None):
    return issue_approval(visitor, params, allow_direct_booking=allow_direct_booking)[0]


def exchange(visitor, code, **changes):
    _, _, client, headers, _, _, _ = visitor
    return client.post(
        "/v1/mcp/token", headers=headers,
        json={
            "grant_type": "authorization_code", "code": code, "code_verifier": VERIFIER,
            "client_id": LOCAL_CLIENT, "redirect_uri": CALLBACK, "resource": RESOURCE, **changes,
        },
    )


def test_preview_honors_pinned_clients_and_never_issues_credentials(visitor):
    _, engine, client, headers, _, _, _ = visitor
    for params, name in [
        (request(), "Local SDK fixture"),
        (request(client_id="https://chatgpt.com/oauth/codex/client.json",
                 redirect_uri="http://localhost:54500/callback"), "Codex"),
        (request(client_id="https://claude.ai/oauth/mcp-oauth-client-metadata",
                 redirect_uri="https://claude.ai/api/mcp/auth_callback"), "Claude"),
        (request(client_id="https://claude.ai/oauth/claude-code-client-metadata",
                 redirect_uri="http://127.0.0.1:3118/callback"), "Claude Code"),
    ]:
        result = client.post("/v1/mcp/consent", headers=headers, json={"request": params})
        assert result.status_code == 200
        assert result.json()["assistant"] == name
        callback = urlsplit(result.json()["cancel_url"])
        assert "code" not in parse_qs(callback.query)
        assert parse_qs(callback.query)["error"] == ["access_denied"]
    with Session(engine) as db:
        assert not repo_rows(db, Idempotency)


@pytest.mark.parametrize("params", [
    request(client_id="https://not-our-client.invalid/client.json"),
    request(client_id="https://chatgpt.com/oauth/codex/client.json", redirect_uri="https://malicious.invalid/callback"),
    request(client_id="https://chatgpt.com/oauth/codex/client.json",
            redirect_uri="http://attacker@localhost:54500/callback"),
    request(client_id="https://chatgpt.com/oauth/codex/client.json",
            redirect_uri="http://localhost:54500/callback?code=injected"),
    request(client_id="https://claude.ai/oauth/mcp-oauth-client-metadata",
            redirect_uri="https://claude.ai/api/mcp/auth_callback/changed"),
    request(resource="https://other-resource.invalid/mcp"),
    request(scope="juniper.customer offline_access"),
    request(code_challenge_method="plain"),
])
def test_changed_client_callback_resource_scope_or_pkce_is_refused(visitor, params):
    _, _, client, headers, _, _, _ = visitor
    preview = client.post("/v1/mcp/consent", headers=headers, json={"request": params})
    assert preview.status_code == 400 and "cancel_url" not in preview.json()
    assert approve(visitor, params).status_code == 400


def test_business_and_customer_codes_and_grants_are_independent(visitor):
    _, engine, client, headers, state, _, clock = visitor
    owner_request = request(resource=BUSINESS_RESOURCE, scope=BUSINESS_SCOPE)
    preview = client.post("/v1/mcp/consent", headers=headers, json={"request": owner_request})
    assert preview.json()["scope"] == BUSINESS_SCOPE
    assert approve(visitor, request(resource=BUSINESS_RESOURCE)).status_code == 400
    assert approve(visitor, request(scope=BUSINESS_SCOPE)).status_code == 400
    refused = approve(visitor, owner_request, allow_direct_booking=True)
    assert refused.status_code == 400 and refused.json()["code"] == "MCP_REQUEST_INVALID"
    customer_code = issue_code(visitor)
    assert exchange(visitor, customer_code, resource=BUSINESS_RESOURCE).json()["error"] == "invalid_grant"
    customer_token = exchange(visitor, customer_code).json()["access_token"]
    business_code = issue_code(visitor, owner_request)
    assert exchange(visitor, business_code).json()["error"] == "invalid_grant"
    business = exchange(visitor, business_code, resource=BUSINESS_RESOURCE).json()
    assert business["scope"] == BUSINESS_SCOPE
    business_token = business["access_token"]
    with Session(engine) as db:
        workspace, customer = resolve_grant(db, customer_token, clock[0], resource=RESOURCE)
        _, owner = resolve_grant(db, business_token, clock[0], resource=BUSINESS_RESOURCE, scope=BUSINESS_SCOPE)
        assert customer.id != owner.id and owner.scope == BUSINESS_SCOPE
        assert customer.allow_direct_booking is False and owner.allow_direct_booking is False
        assert [grant["id"] for grant in list_grants(db, workspace, clock[0])] == [customer.id]
        assert [grant["id"] for grant in list_grants(db, workspace, clock[0], scope=BUSINESS_SCOPE)] == [owner.id]
    with Session(engine) as db, pytest.raises(DomainError, match="MCP_CONNECT_REQUIRED"):
        resolve_grant(db, business_token, clock[0], resource=RESOURCE)
    disconnected = client.post("/v1/mcp/disconnect", headers={**headers, "x-csrf-token": state["csrf"]},
                               json={"generation": state["generation"], "grant_id": owner.id})
    assert disconnected.status_code == 200
    with Session(engine) as db:
        assert resolve_grant(db, customer_token, clock[0], resource=RESOURCE)[1].id == customer.id
    with Session(engine) as db, pytest.raises(DomainError, match="MCP_CONNECT_REQUIRED"):
        resolve_grant(db, business_token, clock[0], resource=BUSINESS_RESOURCE, scope=BUSINESS_SCOPE)


def test_consent_needs_current_browser_csrf_and_a_new_mcp_proof(visitor):
    app, _, client, headers, state, verification, _ = visitor
    body = {"generation": state["generation"], "request": request()}

    with TestClient(app) as other:
        result = other.post("/v1/mcp/authorize", headers=headers, json=body)
    assert result.status_code == 401
    assert approve(visitor, **{"x-csrf-token": "wrong"}).status_code == 403
    wrong_action = client.post(
        "/v1/mcp/authorize",
        headers={**headers, "x-csrf-token": state["csrf"], **verification.proof("assistant")},
        json=body,
    )
    assert wrong_action.status_code == 403 and wrong_action.json()["code"] == "VERIFICATION_REQUIRED"
    stale = client.post(
        "/v1/mcp/authorize",
        headers={**headers, "x-csrf-token": state["csrf"], **verification.proof("mcp")},
        json={**body, "generation": state["generation"] + 1},
    )
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_GENERATION"


def test_pkce_code_single_use_and_grant_bound_to_browser_workspace(visitor):
    _, engine, _, _, state, _, clock = visitor
    code = issue_code(visitor)
    for edits in (
        {"code_verifier": "wrong" * 11},
        {"redirect_uri": CALLBACK + "/changed"},
        {"client_id": "different-client"},
        {"resource": RESOURCE + "/other"},
    ):
        rejected = exchange(visitor, code, **edits)
        assert rejected.status_code == 400 and "access_token" not in rejected.json()
    reply = exchange(visitor, code)
    assert reply.status_code == 200 and reply.headers["Cache-Control"] == "no-store"
    payload = reply.json()
    assert set(payload) == {"access_token", "token_type", "expires_in", "scope"}
    assert payload["expires_in"] == 7200 and payload["scope"] == SCOPE
    token = payload["access_token"]
    assert exchange(visitor, code).json()["error"] == "invalid_grant"
    with Session(engine) as db:
        workspace, grant = resolve_grant(db, token, clock[0], resource=RESOURCE)
        assert str(workspace.id) == state["workspace_id"]
        assert workspace.generation == state["generation"]
        assert workspace.timezone == state["timezone"]
        assert grant.expires_at == workspace.expires_at
        assert grant.allow_direct_booking is False
        assert list_grants(db, workspace, clock[0]) == [
            {"id": grant.id, "client": "Local SDK fixture", "expires_at": grant.expires_at.isoformat(),
             "allow_direct_booking": False}
        ]
        assert all(token not in str(row.result) and token != row.key for row in repo_rows(db, Idempotency))
        assert not repo_rows(db, Idempotency, filters={"operation": "mcp_code"})
    with Session(engine) as db, pytest.raises(DomainError, match="MCP_CONNECT_REQUIRED"):
        resolve_grant(db, token, clock[0], resource="https://other.invalid/mcp")


def test_only_browser_opt_in_grants_direct_booking(visitor):
    _, engine, client, headers, state, _, clock = visitor
    for malformed in ("true", 1):
        assert approve(visitor, allow_direct_booking=malformed).status_code == 422
    assert approve(visitor, allow_direct_booking=True, **{"x-csrf-token": "wrong"}).status_code == 403

    older_code = issue_code(visitor)
    rejected = exchange(visitor, older_code, allow_direct_booking=True)
    assert rejected.status_code == 400 and rejected.json()["error"] == "invalid_request"
    older_token = exchange(visitor, older_code).json()["access_token"]
    with Session(engine) as db, db.begin():
        [older_row] = repo_rows(db, Idempotency, filters={"operation": "mcp_grant"})
        older_row.result = {key: value for key, value in older_row.result.items() if key != "allow_direct_booking"}

    chosen_code = issue_code(visitor, allow_direct_booking=True)
    # Redemption cannot turn the selected permission on or off.
    assert exchange(visitor, chosen_code, allow_direct_booking=False).status_code == 400
    chosen = exchange(visitor, chosen_code)
    assert chosen.status_code == 200 and chosen.json()["scope"] == SCOPE
    assert "allow_direct_booking" not in chosen.json()
    with Session(engine) as db:
        original_workspace, older = resolve_grant(db, older_token, clock[0], resource=RESOURCE)
        same_workspace, opted_in = resolve_grant(db, chosen.json()["access_token"], clock[0], resource=RESOURCE)
        assert older.allow_direct_booking is False and opted_in.allow_direct_booking is True
        assert original_workspace.id == same_workspace.id
    visible = client.get("/v1/session", headers=headers).json()["mcp"]["grants"]
    assert {grant["id"]: grant["allow_direct_booking"] for grant in visible} == {
        older.id: False, opted_in.id: True,
    }
    disconnected = client.post(
        "/v1/mcp/disconnect", headers={**headers, "x-csrf-token": state["csrf"]},
        json={"generation": state["generation"], "grant_id": opted_in.id},
    )
    assert disconnected.status_code == 200
    assert [grant["id"] for grant in disconnected.json()["state"]["mcp"]["grants"]] == [older.id]
    with Session(engine) as db, pytest.raises(DomainError, match="MCP_CONNECT_REQUIRED"):
        resolve_grant(db, chosen.json()["access_token"], clock[0], resource=RESOURCE)


def test_authorization_receipt_confirms_only_the_requested_redeemed_grant(visitor):
    app, _, client, headers, state, verification, clock = visitor
    prior_code, prior_id = issue_approval(visitor)
    assert exchange(visitor, prior_code).status_code == 200

    code, grant_id = issue_approval(visitor)
    assert grant_id != prior_id
    path = f"/v1/mcp/authorization/{grant_id}"
    pending = client.get(path, headers=headers)
    assert pending.status_code == 200
    assert pending.json() == {"connected": False}
    assert pending.headers["cache-control"] == "no-store"
    assert client.get(f"/v1/mcp/authorization/{prior_id}", headers=headers).json() == {"connected": True}
    assert exchange(visitor, code, code_verifier="wrong" * 11).status_code == 400
    assert client.get(path, headers=headers).json() == {"connected": False}
    assert exchange(visitor, code).status_code == 200
    assert client.get(path, headers=headers).json() == {"connected": True}
    assert client.get("/v1/mcp/authorization/not-an-id", headers=headers).status_code == 422

    with TestClient(app) as other:
        assert other.get(path, headers=headers).status_code == 401
        assert other.post("/v1/session", headers={**headers, **verification.proof("workspace")},
                          json={"timezone": "UTC"}).status_code == 200
        assert other.get(path, headers=headers).json() == {"connected": False}

    assert client.post("/v1/mcp/disconnect", headers={**headers, "x-csrf-token": state["csrf"]},
                       json={"generation": state["generation"], "grant_id": grant_id}).status_code == 200
    assert client.get(path, headers=headers).json() == {"connected": False}
    clock[0] = NOW + timedelta(hours=2)
    expired = client.get(path, headers=headers)
    assert expired.status_code == 410 and expired.json()["code"] == "SESSION_EXPIRED"
    assert expired.headers["cache-control"] == "no-store"


def test_authorization_code_issued_before_receipts_can_still_be_redeemed(visitor):
    _, engine, _, _, _, _, clock = visitor
    code, _ = issue_approval(visitor)
    with Session(engine) as db, db.begin():
        [pending] = repo_rows(db, Idempotency, filters={"operation": "mcp_code"})
        pending.result = {key: value for key, value in pending.result.items()
                          if key not in {"grant_id", "allow_direct_booking"}}
    token = exchange(visitor, code).json()["access_token"]
    with Session(engine) as db:
        grant = resolve_grant(db, token, clock[0], resource=RESOURCE)[1]
        assert len(grant.id) == 32 and grant.allow_direct_booking is False


def test_disconnect_and_expiry_end_access(visitor):
    _, engine, client, headers, state, _, clock = visitor
    token = exchange(visitor, issue_code(visitor)).json()["access_token"]
    with Session(engine) as db:
        _, grant = resolve_grant(db, token, clock[0], resource=RESOURCE)
    wrong_csrf = client.post(
        "/v1/mcp/disconnect", headers=headers, json={"generation": state["generation"], "grant_id": grant.id}
    )
    assert wrong_csrf.status_code == 403
    disconnected = client.post(
        "/v1/mcp/disconnect", headers={**headers, "x-csrf-token": state["csrf"]},
        json={"generation": state["generation"], "grant_id": grant.id},
    )
    assert disconnected.status_code == 200
    assert disconnected.json()["state"]["mcp"]["grants"] == []
    with Session(engine) as db, pytest.raises(DomainError, match="MCP_CONNECT_REQUIRED"):
        resolve_grant(db, token, clock[0], resource=RESOURCE)
    code = issue_code(visitor)
    clock[0] += timedelta(minutes=3, seconds=1)
    assert exchange(visitor, code).json()["error"] == "invalid_grant"
    token = exchange(visitor, issue_code(visitor)).json()["access_token"]
    clock[0] = NOW + timedelta(hours=2)
    with Session(engine) as db, pytest.raises(DomainError, match="MCP_CONNECT_REQUIRED"):
        resolve_grant(db, token, clock[0], resource=RESOURCE)


def test_reset_prevents_code_and_grant_from_following_new_generation(visitor):
    _, engine, client, headers, state, verification, clock = visitor
    active_code, grant_id = issue_approval(visitor)
    token = exchange(visitor, active_code).json()["access_token"]
    code = issue_code(visitor)
    reset = client.post(
        "/v1/reset", headers={**headers, "x-csrf-token": state["csrf"], **verification.proof("workspace")},
        json={"timezone": "UTC", "generation": state["generation"]},
    )
    assert reset.status_code == 200 and reset.json()["workspace_id"] != state["workspace_id"]
    assert client.get(f"/v1/mcp/authorization/{grant_id}", headers=headers).json() == {"connected": False}
    assert exchange(visitor, code).json()["error"] == "invalid_grant"
    with Session(engine) as db, pytest.raises(DomainError, match="MCP_CONNECT_REQUIRED"):
        resolve_grant(db, token, clock[0], resource=RESOURCE)
