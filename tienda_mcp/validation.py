"""Validación de parámetros con mensajes que guían."""

from typing import Any

from pydantic import ValidationError, ValidatorFunctionWrapHandler, WrapValidator


def con_mensaje(mensaje: str) -> WrapValidator:
    """Sustituye el error técnico de un parámetro por un mensaje que dice qué hacer."""

    def validar(value: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        try:
            return handler(value)  # aplica el tipo y sus límites
        except ValidationError:
            raise ValueError(mensaje)

    return WrapValidator(validar)
