"""ID de correlación por solicitud.

El gateway genera un ID por solicitud y lo envía a los servicios en la cabecera X-Correlation-Id (además de devolverlo
al navegador). Cada servicio lo guarda aquí mientras atiende la solicitud y lo escribe en sus logs de auditoría, así
una acción del frontend se puede seguir desde la respuesta del gateway hasta el log del servicio que la procesó.

Solo se acepta un valor corto alfanumérico: la cabecera llega desde el gateway, pero no se escribe en los logs nada
que no tenga ese formato."""
import re
from contextvars import ContextVar

_CID: ContextVar[str | None] = ContextVar("correlation_id", default=None)
_VALID = re.compile(r"^[A-Za-z0-9-]{1,64}$")


def current() -> str | None:
    """ID de correlación de la solicitud en curso, o None fuera de una solicitud (barridos, consumidores de eventos)."""
    return _CID.get()


def install(app) -> None:
    """Registra en la app FastAPI el middleware que lee X-Correlation-Id."""

    @app.middleware("http")
    async def _correlation(request, call_next):
        raw = request.headers.get("x-correlation-id", "")
        token = _CID.set(raw if _VALID.match(raw) else None)
        try:
            return await call_next(request)
        finally:
            _CID.reset(token)
