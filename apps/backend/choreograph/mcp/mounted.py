"""MCP transport inside the trusted API process."""

from contextlib import contextmanager
from threading import BoundedSemaphore

from anyio import fail_after
from anyio.from_thread import check_cancelled
from anyio.to_thread import run_sync
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from choreograph.errors import DomainError

from .authority import Call, _call_scoped_tool
from .configuration import BUSINESS_SCOPE, CUSTOMER_SCOPE
from .gateway import DISPATCH_TIMEOUT, ToolGateway
from .ingress import MAX_CONCURRENT
from .transport import http_app


class MountedGateway(ToolGateway):
    def __init__(self, app, resource, guides, *, scope=CUSTOMER_SCOPE, workers=None, dispatch_timeout=DISPATCH_TIMEOUT):
        super().__init__(resource, guides, scope=scope)
        self.app = app
        self.dispatch_timeout = dispatch_timeout
        self._workers = workers if workers is not None else BoundedSemaphore(MAX_CONCURRENT)

    def _call(self, call: Call, token: str) -> dict:
        check_cancelled()
        if not self._workers.acquire(blocking=False):
            raise DomainError("MCP_BUSY", "Choreograph is busy. Try again shortly.", 429)
        try:
            # The worker keeps its slot until the transaction closes, even if
            # the client stops waiting. Cancellation before commit rolls back.
            with contextmanager(self.app.state.unit_of_work)() as db:
                check_cancelled()
                result = _call_scoped_tool(self.app, db, call, f"Bearer {token}", self.app.state.clock())
                check_cancelled()
                return result
        finally:
            self._workers.release()

    async def _post(self, operation: str, fields: dict[str, object], token: str) -> dict:
        call = Call(operation=operation, fields=fields, resource=self.resource)
        try:
            with fail_after(self.dispatch_timeout):
                return await run_sync(self._call, call, token, abandon_on_cancel=True)
        except IntegrityError as error:
            if getattr(error.orig, "sqlstate", None) == "23P01":
                raise DomainError("TIME_OCCUPIED", "That time was just reserved. Choose another time.", 409) from None
            raise DomainError("MCP_API_UNAVAILABLE", "Choreograph is unavailable. Try again shortly.", 503) from None
        except OperationalError as error:
            if getattr(error.orig, "sqlstate", None) in {"40P01", "40001", "55P03", "57014"}:
                raise DomainError("WRITE_RETRY", "The demo is busy. Refresh the details and try again.", 409) from None
            raise DomainError("MCP_API_UNAVAILABLE", "Choreograph is unavailable. Try again shortly.", 503) from None
        except (TimeoutError, SQLAlchemyError):
            raise DomainError("MCP_API_UNAVAILABLE", "Choreograph is unavailable. Try again shortly.", 503) from None


def mounted_transport(app, config, guides):
    issuer = app.state.settings.origin
    workers = BoundedSemaphore(MAX_CONCURRENT)
    customer = MountedGateway(app, config.relay_resource or config.resource, guides, workers=workers)
    gateways = [customer]
    if config.mounted_business_resource:
        gateways.append(MountedGateway(app, config.mounted_business_resource, guides, scope=BUSINESS_SCOPE, workers=workers))
    security = TransportSecuritySettings(allowed_hosts=[config.transport_host], allowed_origins=[issuer])
    return http_app(issuer, security, *gateways)
