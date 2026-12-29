"""Utilidades de texto."""

import unicodedata


def normalizar(texto: str) -> str:
    """Pasa a minúsculas y quita tildes y espacios de los extremos, para comparar."""
    decomposed = unicodedata.normalize("NFKD", texto)  # "é" -> "e" + tilde suelta
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().strip()
