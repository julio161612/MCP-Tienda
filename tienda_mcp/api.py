"""Comunicación con la API de la tienda."""

from typing import Any

import httpx2
from mcp.server.mcpserver.exceptions import ToolError

from tienda_mcp.config import Settings

TIMEOUT_SECONDS = 90  # la API publicada y Neon tardan en despertar si están dormidas


def create_client(
    settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
) -> httpx2.AsyncClient:
    """Prepara el cliente HTTP con la dirección y la clave de la API."""
    return httpx2.AsyncClient(
        base_url=settings.api_url,
        headers={"X-API-Key": settings.api_key.get_secret_value()},
        timeout=TIMEOUT_SECONDS,
        transport=transport,
    )


async def api_request(
    client: httpx2.AsyncClient,
    method: str,
    path: str,
    json: Any = None,
    not_found: str | None = None,
) -> Any:
    """Llama a la API y convierte cada fallo en un mensaje que diga qué hacer."""
    try:
        response = await client.request(method, path, json=json)
    except httpx2.TimeoutException:
        # Al escribir, la API puede haber guardado el cambio aunque no respondiera.
        raise ToolError(
            "La API tardó demasiado en responder. Si la operación cambiaba datos, "
            "comprueba si se hizo antes de repetirla."
        )
    except httpx2.RequestError:
        raise ToolError(
            f"No se puede conectar con la API en {client.base_url}. "
            "Comprueba que está arrancada y que TIENDA_API_URL es correcta."
        )

    if response.status_code == 401:
        raise ToolError(
            "La API rechazó la clave. TIENDA_API_KEY debe ser igual que "
            "API_KEY en la API. No reintentes hasta corregirlo."
        )
    if response.status_code == 404 and not_found:
        raise ToolError(not_found)
    if not response.is_success:
        raise ToolError(_error_detail(response))
    if response.status_code == 204:
        return None
    try:
        return response.json()
    except ValueError:
        raise ToolError(
            "La respuesta no es de la API de la tienda. Revisa TIENDA_API_URL."
        )


def _error_detail(response: httpx2.Response) -> str:
    """Saca el mensaje de error que envía la API (campo "detail")."""
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"La API falló con el código {response.status_code}."
    if isinstance(detail, list):  # errores de validación (422): uno por campo
        return "Datos no válidos: " + "; ".join(
            f"{'.'.join(str(part) for part in error['loc'][1:])}: {error['msg']}"
            for error in detail
        )
    return str(detail)
