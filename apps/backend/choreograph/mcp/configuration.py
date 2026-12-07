"""MCP resource configuration for the API and the direct local adapter."""

import hmac
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

_LOCAL_CREDENTIAL = re.compile(r"[A-Za-z0-9_-]{43,128}")
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_RUN_APP_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+run\.app")
HOSTED_ORIGIN = "https://trychoreograph.com"
HOSTED_RESOURCE = f"{HOSTED_ORIGIN}/mcp"
CUSTOMER_SCOPE = "juniper.customer"
BUSINESS_SCOPE = "juniper.business"
McpScope = Literal["juniper.customer", "juniper.business"]


@dataclass(frozen=True)
class McpConfiguration:
    resource: str
    verify_caller: Callable[[str], bool] | None = field(default=None, repr=False)
    clients: Mapping | None = field(default=None, repr=False)
    business_resource: str | None = None
    relay_resource: str | None = None
    transport_host: str | None = None
    guide_pack: Path | None = None

    @property
    def mounted_business_resource(self) -> str | None:
        if self.business_resource and self.transport_host:
            return business_resource(self.relay_resource) if self.relay_resource else self.business_resource
        return None

    def scope_for_resource(self, resource: str) -> McpScope | None:
        if resource in (self.resource, self.relay_resource):
            return CUSTOMER_SCOPE
        if resource in (self.business_resource, self.mounted_business_resource):
            return BUSINESS_SCOPE
        return None


def business_resource(resource: str) -> str:
    return resource + "/business"


def local_relay_resource(value: str | None, issuer: str, direct_resource: str, *, local: bool) -> str | None:
    if not value:
        return None
    origin = urlsplit(issuer)
    if (
        not local or origin.scheme != "http" or origin.hostname not in _LOOPBACK
        or issuer != f"http://{origin.netloc}" or origin.username or origin.password
        or value != issuer + "/mcp" or value == direct_resource
    ):
        raise ValueError("MCP_LOCAL_RELAY_CONFIGURATION_INVALID")
    return value


def _api_host(values: Mapping[str, str], *, local: bool) -> str:
    origin = values.get("CHOREOGRAPH_API_URL", "http://127.0.0.1:45861" if local else "")
    target = urlsplit(origin)
    host = target.hostname
    if (
        not host or target.username or target.password or target.query or target.fragment
        or origin not in (f"{target.scheme}://{target.netloc}", f"{target.scheme}://{target.netloc}/")
        or (local and (target.scheme != "http" or host not in _LOOPBACK or not target.port))
        or (not local and (target.scheme != "https" or not _RUN_APP_HOST.fullmatch(host) or target.port is not None))
        or target.netloc != target.netloc.lower()
    ):
        raise ValueError("MCP_API_CONFIGURATION_INVALID")
    return target.netloc


def configuration(values: Mapping[str, str], origin: str, *, local: bool = False):
    resource = values.get("CHOREOGRAPH_MCP_RESOURCE", "")
    relay = local_relay_resource(values.get("CHOREOGRAPH_MCP_RELAY_ENDPOINT"), origin, resource, local=local)
    if not resource:
        if relay:
            raise ValueError("MCP_LOCAL_RELAY_CONFIGURATION_INVALID")
        return None
    endpoint = urlsplit(resource)
    if (
        not endpoint.hostname or endpoint.username or endpoint.password
        or endpoint.path != "/mcp" or endpoint.query or endpoint.fragment
        or (origin == HOSTED_ORIGIN and resource != HOSTED_RESOURCE)
    ):
        raise ValueError("MCP_RESOURCE_INVALID")
    pack_value = values.get("CHOREOGRAPH_MCP_GUIDE_PACK")
    pack = Path(pack_value) if pack_value else None
    if local:
        secret = values.get("CHOREOGRAPH_MCP_LOCAL_KEY", "")
        if (
            not _LOCAL_CREDENTIAL.fullmatch(secret) or endpoint.scheme != "http"
            or endpoint.hostname not in _LOOPBACK or urlsplit(origin).hostname not in _LOOPBACK
        ):
            raise ValueError("MCP_LOCAL_CONFIGURATION_INVALID")

        def verify_caller(proof: str) -> bool:
            return bool(_LOCAL_CREDENTIAL.fullmatch(proof) and hmac.compare_digest(proof, secret))

        return McpConfiguration(
            resource, verify_caller, business_resource=business_resource(resource), relay_resource=relay,
            transport_host=_api_host(values, local=True) if relay else None, guide_pack=pack,
        )

    if origin != HOSTED_ORIGIN or resource != HOSTED_RESOURCE:
        raise ValueError("MCP_RESOURCE_INVALID")
    return McpConfiguration(
        resource, business_resource=business_resource(resource),
        transport_host=_api_host(values, local=False), guide_pack=pack,
    )
