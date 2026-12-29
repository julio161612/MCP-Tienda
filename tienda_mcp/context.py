"""Recursos compartidos por las tools y sus confirmaciones."""

from dataclasses import dataclass

import httpx2


@dataclass
class AppContext:
    """Recursos que comparten todas las tools."""

    client: httpx2.AsyncClient
