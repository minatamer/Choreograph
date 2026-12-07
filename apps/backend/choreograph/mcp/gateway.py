"""Narrow client for the Choreograph API's MCP authority."""

import json
import re
from abc import ABC, abstractmethod
from dataclasses import asdict

import anyio
import httpx
from mcp.server.auth.provider import AccessToken

from choreograph.errors import DomainError

from .configuration import CUSTOMER_SCOPE, McpScope
from .guides import GuideIndex
from .server import ToolName

AUTHORITY_PATH = "/internal/mcp"
MAX_BODY = 16_384
MAX_RESPONSE = 65_536
DISPATCH_TIMEOUT = 5
_CREDENTIAL = re.compile(r"[A-Za-z0-9_-]{43,128}")
_ERROR_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,47}")


async def _response_bytes(response: httpx.Response, limit: int) -> bytearray:
    chunks = bytearray()
    async for chunk in response.aiter_bytes(chunk_size=8192):
        if len(chunks) + len(chunk) > limit:
            raise ValueError("oversize API result")
        chunks.extend(chunk)
    return chunks


class ToolGateway(ABC):
    def __init__(
        self,
        resource: str,
        guides: GuideIndex,
        *,
        scope: McpScope = CUSTOMER_SCOPE,
        stdio_token: str | None = None,
    ):
        self.resource = resource
        self.scope = scope
        self.guides = guides
        self.stdio_token = stdio_token

    @abstractmethod
    async def _post(self, operation: str, fields: dict[str, object], token: str) -> dict: ...

    async def verify_token(self, token: str) -> AccessToken | None:
        if not _CREDENTIAL.fullmatch(token):
            return None
        try:
            result = await self._post("verify_grant", {}, token)
        except DomainError as error:
            if error.status in {401, 403, 404, 410}:
                return None
            raise
        client_id, expires = result.get("client_id"), result.get("expires_at")
        if not isinstance(client_id, str) or not client_id or type(expires) is not int or expires <= 0:
            return None
        if result.get("scope") != self.scope:
            return None
        return AccessToken(
            token=token, client_id=client_id, scopes=[self.scope], resource=self.resource, expires_at=expires
        )

    async def __call__(
        self, tool: ToolName, fields: dict[str, object], token: str | None
    ) -> dict[str, object]:
        token = token or self.stdio_token
        if not token or not _CREDENTIAL.fullmatch(token):
            raise DomainError("MCP_CONNECT_REQUIRED", "Connect this assistant to your Juniper demo first.", 401)
        if tool == "search_service_guides":
            question = fields["question"]
            if not isinstance(question, str) or not question.strip():
                raise DomainError("MCP_QUESTION_REQUIRED", "Ask a question about Juniper's services or policies.", 422)
            fields = {"passages": [asdict(passage) for passage in self.guides.search(question)]}
        return await self._post(tool, fields, token)


class WorkspaceGateway(ToolGateway):
    """Direct local development listener to the application's local authority."""

    def __init__(
        self,
        api: str,
        resource: str,
        guides: GuideIndex,
        *,
        scope: McpScope = CUSTOMER_SCOPE,
        local_key: str | None = None,
        stdio_token: str | None = None,
        dispatch_timeout: float = DISPATCH_TIMEOUT,
    ):
        super().__init__(resource, guides, scope=scope, stdio_token=stdio_token)
        self.api = api
        self.local_key = local_key
        self.dispatch_timeout = dispatch_timeout

    async def _post(self, operation: str, fields: dict[str, object], token: str) -> dict:
        try:
            if not self.local_key:
                raise ValueError("missing local caller proof")
            headers = {"authorization": f"Bearer {token}", "x-choreograph-mcp-caller": self.local_key}
            with anyio.fail_after(self.dispatch_timeout):
                async with (
                    httpx.AsyncClient(timeout=self.dispatch_timeout, trust_env=False) as http,
                    http.stream(
                        "POST", self.api + AUTHORITY_PATH,
                        json={"operation": operation, "fields": fields, "resource": self.resource}, headers=headers,
                    ) as response,
                ):
                    status = response.status_code
                    result = json.loads(await _response_bytes(response, MAX_RESPONSE))
            if not isinstance(result, dict):
                raise ValueError("invalid API result")
        except (TimeoutError, httpx.HTTPError, ValueError):
            raise DomainError("MCP_API_UNAVAILABLE", "Choreograph is unavailable. Try again shortly.", 503) from None
        if status >= 400:
            code, message = result.get("code"), result.get("message")
            if status == 401:
                raise DomainError("MCP_CONNECT_REQUIRED", "Connect this assistant to your Juniper demo first.", 401)
            if isinstance(code, str) and _ERROR_CODE.fullmatch(code) and isinstance(message, str):
                raise DomainError(code, message[:240], status)
            raise DomainError("MCP_API_UNAVAILABLE", "Choreograph is unavailable. Try again shortly.", 503)
        return result
