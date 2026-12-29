"""Piezas comunes de los tests: una tienda simulada y un cliente en memoria."""

import json

import httpx2
import pytest
from mcp import Client
from mcp.types import ElicitResult

from tienda_mcp import server
from tienda_mcp.config import RemoteSettings

CUSTOMERS = [
    {"id": 1, "name": "Laura Gómez", "email": "laura@example.com"},
    {"id": 2, "name": "Ana López", "email": "ana@example.com"},
]
PRODUCTS = [
    {"id": 1, "name": "Café de Etiopía", "price": "9.90", "stock": 27},
    {"id": 2, "name": "Molinillo", "price": "39.00", "stock": 0},
]
ORDER = {
    "id": 4,
    "customer_id": 1,
    "created_at": "2026-12-01T10:00:00",
    "items": [{"product_id": 1, "quantity": 2, "unit_price": "9.00"}],
    "total": "18.00",
}


class FakeShop:
    """Imita la API y apunta cada intento de cambiar datos."""

    def __init__(self):
        self.writes = []
        self.failure = None  # función que sustituye la respuesta, para simular fallos

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if self.failure:
            return self.failure(request)
        path = request.url.path
        if request.method == "POST":
            self.writes.append(("POST", path, json.loads(request.content)))
            return httpx2.Response(201, json={"id": 5, "total": "19.80"})
        if request.method == "DELETE":
            self.writes.append(("DELETE", path))
            return httpx2.Response(204)
        data = {
            "/customers": CUSTOMERS,
            "/customers/1": CUSTOMERS[0],
            "/products": PRODUCTS,
            "/orders": [ORDER],
            "/orders/4": ORDER,
        }.get(path)
        if data is None:
            return httpx2.Response(404, json={"detail": "No encontrado"})
        return httpx2.Response(200, json=data)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def shop(monkeypatch):
    """Conecta el servidor a una tienda simulada nueva. No usa el .env ni la red."""
    fake = FakeShop()
    monkeypatch.setenv("TIENDA_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("TIENDA_API_URL", "http://api.prueba")
    # Modo local, aunque el .env tenga datos de la versión remota.
    monkeypatch.setattr(server, "REMOTO", RemoteSettings(_env_file=None, public_url=None))
    real_create_client = server.create_client
    monkeypatch.setattr(
        server,
        "create_client",
        lambda settings: real_create_client(settings, httpx2.MockTransport(fake.handle)),
    )
    return fake


@pytest.fixture
def connect(shop):
    """Crea un cliente. answer: True, False, "decline", "cancel" o None (sin soporte)."""

    def make(answer=None):
        async def callback(context, params):
            if isinstance(answer, bool):
                return ElicitResult(action="accept", content={"confirmar": answer})
            return ElicitResult(action=answer)

        return Client(
            server.mcp, elicitation_callback=None if answer is None else callback
        )

    return make
