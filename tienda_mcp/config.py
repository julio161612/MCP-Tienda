"""Configuración del servidor, leída de variables de entorno o del archivo .env."""

from pathlib import Path

from pydantic import Field, SecretStr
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


def load_settings() -> Settings:
    """Lee y valida la configuración."""
    return Settings()
