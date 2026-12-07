"""Shared Streamable HTTP surface for the API and the direct local adapter."""

from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from mcp.server.auth.routes import build_resource_metadata_url
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.routing import Route

from .gateway import MAX_BODY, ToolGateway
from .guides import GuideIndex
from .ingress import McpAuthFailure, McpIngress
from .server import create_server


def load_guides(pack: Path | None) -> GuideIndex:
    if pack is not None:
        return GuideIndex.from_pack(pack)
    return GuideIndex.from_directory(Path(__file__).resolve().parents[4] / "assets" / "knowledge")


def http_app(issuer: str, security: TransportSecuritySettings, *gateways: ToolGateway) -> Starlette:
    apps = []
    routes = []
    resources = set()
    metadata = set()
    for gateway in gateways:
        auth = AuthSettings(
            issuer_url=issuer, resource_server_url=gateway.resource,
            required_scopes=[gateway.scope], validate_token_resource=True,
        )
        resource_path = urlsplit(gateway.resource).path
        metadata_path = build_resource_metadata_url(auth.resource_server_url).path
        adapter = create_server(gateway, auth=auth, token_verifier=gateway, scope=gateway.scope)
        app = adapter.streamable_http_app(
            streamable_http_path=resource_path, json_response=True, stateless_http=True,
            max_request_body_size=MAX_BODY, transport_security=security,
        )
        app.add_middleware(McpAuthFailure)
        apps.append(app)
        routes.extend((Route(resource_path, app), Route(metadata_path, app)))
        resources.add(resource_path)
        metadata.add(metadata_path)

    @asynccontextmanager
    async def lifespan(_app):
        async with AsyncExitStack() as stack:
            for app in apps:
                await stack.enter_async_context(app.router.lifespan_context(app))
            yield

    combined = Starlette(routes=routes, lifespan=lifespan)
    combined.router.redirect_slashes = False
    combined.add_middleware(
        McpIngress, hosts=security.allowed_hosts, origins=security.allowed_origins,
        resources=resources, metadata=metadata, max_body=MAX_BODY,
    )
    return combined
