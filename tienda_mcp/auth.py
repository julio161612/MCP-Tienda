"""Versión remota: quién puede entrar (autenticación) y qué puede hacer (autorización)."""

import logging
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import anyio.to_thread
import jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from tienda_mcp.config import RemoteSettings

logger = logging.getLogger(__name__)


class VerificadorJWT(TokenVerifier):
    """Comprueba los tokens (pases) que firma el servicio de inicio de sesión."""

    def __init__(self, issuer: str, audience: str):
        self.issuer = issuer
        self.audience = audience
        # Descarga las claves públicas del emisor y las guarda un rato.
        self.keys = jwt.PyJWKClient(f"{issuer}/oauth2/jwks")

    async def verify_token(self, token: str) -> AccessToken | None:
        """Devuelve los datos del usuario, o None si el token no vale."""
        try:
            # La descarga de claves bloquea: va en otro hilo para no parar el servidor.
            key = await anyio.to_thread.run_sync(self.keys.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],  # fija: el token no elige cómo se le comprueba
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as error:
            logger.warning("Token rechazado: %s", type(error).__name__)
            return None
        return AccessToken(
            token=token,
            client_id=claims.get("client_id") or claims.get("azp") or claims["sub"],
            scopes=str(claims.get("scope", "")).split(),
            expires_at=claims["exp"],
            resource=self.audience,  # ya comprobado arriba
            subject=claims["sub"],
        )


@dataclass
class ConfiguracionRemota:
    """Opciones para crear el servidor y para arrancarlo por HTTP."""

    servidor: dict[str, Any]
    transporte: dict[str, Any]


def configurar_remoto(settings: RemoteSettings) -> ConfiguracionRemota | None:
    """Prepara OAuth y HTTP. Sin dirección pública devuelve None (modo local)."""
    if settings.public_url is None:
        return None
    resource = f"{settings.public_url}/mcp"
    public = urlsplit(settings.public_url)
    return ConfiguracionRemota(
        servidor={
            "token_verifier": VerificadorJWT(settings.auth_issuer, resource),
            "auth": AuthSettings(
                issuer_url=settings.auth_issuer,
                resource_server_url=resource,
                validate_token_resource=True,
            ),
        },
        transporte={
            "host": settings.host,
            "port": settings.port,
            # Solo se atienden peticiones dirigidas a nuestra dirección.
            "transport_security": TransportSecuritySettings(
                allowed_hosts=[public.netloc],
                allowed_origins=[f"{public.scheme}://{public.netloc}"],
            ),
        },
    )


def exigir_propietario(settings: RemoteSettings) -> None:
    """En remoto, corta a quien no sea propietario. En local no hace nada."""
    if settings.public_url is None:
        return
    token = get_access_token()
    # Sin token o sin lista de propietarios nadie escribe (fallar cerrado).
    if token is None or token.subject not in settings.owners:
        raise ToolError(
            "Como invitado solo puedes consultar. Crear y anular pedidos está "
            "reservado al propietario. No lo reintentes."
        )
