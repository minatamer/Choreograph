"""Run the optional Choreograph MCP listener for local development."""

import argparse
import os
from pathlib import Path
from urllib.parse import SplitResult, urlsplit

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings

from .configuration import BUSINESS_SCOPE, business_resource
from .gateway import WorkspaceGateway
from .server import create_server
from .transport import http_app, load_guides

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def endpoint(value: str, path: str = "") -> SplitResult:
    url = urlsplit(value)
    if (
        not url.hostname or url.username or url.password or url.query or url.fragment
        or url.scheme != "http" or url.hostname not in LOOPBACK
        or url.path != path
    ):
        raise ValueError("An exact HTTP loopback URL is required.")
    return url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="streamable-http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=os.environ.get("PORT", "45863"))
    args = parser.parse_args()

    api = os.environ.get("CHOREOGRAPH_MCP_API_URL", "http://127.0.0.1:45861")
    resource = os.environ.get("CHOREOGRAPH_MCP_RESOURCE", f"http://localhost:{args.port}/mcp")
    issuer = os.environ.get("CHOREOGRAPH_MCP_ISSUER", "http://localhost:45860")
    local_key = os.environ.get("CHOREOGRAPH_MCP_LOCAL_KEY")
    stdio_token = os.environ.get("CHOREOGRAPH_MCP_STDIO_TOKEN") if args.transport == "stdio" else None
    pack = os.environ.get("CHOREOGRAPH_MCP_GUIDE_PACK")
    try:
        endpoint(api)
        resource_url = endpoint(resource, "/mcp")
        endpoint(issuer)
        if not local_key or args.host not in LOOPBACK:
            raise ValueError("Local MCP credentials require loopback URLs.")
        guides = load_guides(Path(pack) if pack else None)
    except (ValueError, OSError):
        parser.error("Invalid MCP origins, credentials, or guide pack. Check the local MCP configuration.")

    gateway = WorkspaceGateway(api, resource, guides, local_key=local_key, stdio_token=stdio_token)
    if args.transport == "stdio":
        create_server(gateway).run(transport="stdio")
        return
    security = TransportSecuritySettings(
        allowed_hosts=[resource_url.netloc, f"127.0.0.1:{args.port}"],
        allowed_origins=[f"{resource_url.scheme}://{resource_url.netloc}"],
    )
    owner = WorkspaceGateway(api, business_resource(resource), guides, scope=BUSINESS_SCOPE, local_key=local_key)
    uvicorn.run(http_app(issuer, security, gateway, owner), host=args.host, port=args.port,
                log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
