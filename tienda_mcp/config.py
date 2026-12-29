"""Configuración del servidor, leída de variables de entorno o del archivo .env."""

from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Ruta absoluta: el cliente (p. ej. Claude Desktop) puede arrancar desde otra carpeta.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """Ajustes del servidor. Cada atributo se lee de una variable TIENDA_..."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="TIENDA_",
        extra="ignore",
    )

    api_url: str = "http://127.0.0.1:8000"
    api_key: SecretStr = Field(min_length=1)  # obligatoria: sin ella no arranca


class RemoteSettings(BaseSettings):
    """Ajustes de la versión remota. Sin dirección pública, el servidor es local."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="TIENDA_",
        env_ignore_empty=True,  # "TIENDA_PUBLIC_URL=" cuenta como no puesta
        extra="ignore",
    )

    public_url: str | None = None  # https://... donde se publica el servidor
    auth_issuer: str | None = None  # https://... del servicio de inicio de sesión
    owner_ids: str = ""  # usuarios que pueden escribir, separados por comas
    host: str = "127.0.0.1"  # al publicar: 0.0.0.0
    port: int = Field(default=8000, validation_alias="PORT")  # la pone el alojamiento

    @field_validator("public_url", "auth_issuer")
    @classmethod
    def _sin_barra_final(cls, url: str | None) -> str | None:
        return url.rstrip("/") if url else None

    @model_validator(mode="after")
    def _remoto_exige_emisor(self):
        if self.public_url and not self.auth_issuer:
            raise ValueError("Con TIENDA_PUBLIC_URL hace falta TIENDA_AUTH_ISSUER.")
        return self

    @property
    def owners(self) -> set[str]:
        return {owner.strip() for owner in self.owner_ids.split(",") if owner.strip()}


def load_settings() -> Settings:
    """Lee y valida la configuración."""
    return Settings()
