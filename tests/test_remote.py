"""Versión remota de punta a punta, todo en este ordenador y con datos inventados.

Arranca el servidor como un proceso real, por HTTP. Una sola tienda simulada hace
también de servicio de inicio de sesión: publica la clave pública (JWKS).
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ElicitResult

from conftest import FakeShop
from tienda_mcp.auth import configurar_remoto, exigir_propietario
from tienda_mcp.config import RemoteSettings

ROOT = Path(__file__).resolve().parent.parent
OWNER = "user_propietario"
GUEST = "user_invitado"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fake_backend(shop: FakeShop) -> ThreadingHTTPServer:
    """Sirve la tienda simulada y la clave pública con la que se comprueban los tokens."""
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
    jwk.update(kid="prueba", use="sig", alg="RS256")

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/oauth2/jwks":
                response = httpx2.Response(200, json={"keys": [jwk]})
            else:
                response = shop.handle(
                    httpx2.Request(self.command, f"http://tienda{self.path}", content=body)
                )
            self.send_response(response.status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response.content)))
            self.end_headers()
            self.wfile.write(response.content)

        do_GET = do_POST = do_DELETE = answer

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


@pytest.fixture(scope="module")
def remote():
    """Arranca el servidor MCP en modo remoto y lo apaga al terminar."""
    shop = FakeShop()
    backend = fake_backend(shop)
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    issuer = f"http://127.0.0.1:{backend.server_port}"
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "-m", "tienda_mcp.server"],
        cwd=ROOT,
        env=os.environ
        | {
            "TIENDA_API_URL": issuer,
            "TIENDA_API_KEY": "clave-de-prueba",
            "TIENDA_PUBLIC_URL": url,
            "TIENDA_AUTH_ISSUER": issuer,
            "TIENDA_OWNER_IDS": OWNER,
            "TIENDA_HOST": "127.0.0.1",
            "PORT": str(port),
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            try:
                httpx2.get(f"{url}/salud")
                break
            except httpx2.RequestError:
                time.sleep(0.1)
        else:
            pytest.fail("El servidor remoto no arrancó")
        yield url, issuer, shop
    finally:
        process.terminate()
        process.wait(timeout=10)
        backend.shutdown()


def make_token(remote, sub=OWNER, key=KEY, seconds=300, **changes) -> str:
    url, issuer, _ = remote
    claims = {
        "sub": sub,
        "iss": issuer,
        "aud": f"{url}/mcp",
        "exp": int(time.time()) + seconds,
    } | changes
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "prueba"})


async def call_tool(remote, sub, name, arguments, mode="auto"):
    """Llama a una tool por HTTP. Devuelve el resultado y las preguntas recibidas."""
    asked = []

    async def confirm(context, params):
        asked.append(params.message)
        return ElicitResult(action="accept", content={"confirmar": True})

    headers = {"Authorization": f"Bearer {make_token(remote, sub)}"}
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        transport = streamable_http_client(f"{remote[0]}/mcp", http_client=http)
        async with Client(transport, elicitation_callback=confirm, mode=mode) as client:
            return await client.call_tool(name, arguments), asked


def post_mcp(remote, token=None, **headers):
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx2.post(f"{remote[0]}/mcp", json={}, headers=headers)


def test_salud_responde_sin_sesion(remote):
    response = httpx2.get(f"{remote[0]}/salud")
    assert (response.status_code, response.text) == (200, "ok")


def test_sin_token_responde_401(remote):
    assert post_mcp(remote).status_code == 401


@pytest.mark.parametrize(
    "bad",
    [
        {"seconds": -60},  # caducado
        {"key": OTHER_KEY},  # firma falsa
        {"aud": "https://otro-servidor/mcp"},  # emitido para otro servicio
        {"iss": "https://otro-emisor"},
    ],
    ids=["caducado", "firma_falsa", "otra_audiencia", "otro_emisor"],
)
def test_token_malo_responde_401(remote, bad):
    assert post_mcp(remote, make_token(remote, **bad)).status_code == 401


def test_token_que_no_es_jwt_responde_401(remote):
    assert post_mcp(remote, "inventado").status_code == 401


def test_publica_donde_iniciar_sesion(remote):
    url, issuer, _ = remote
    data = httpx2.get(f"{url}/.well-known/oauth-protected-resource/mcp").json()
    assert data["resource"] == f"{url}/mcp"
    assert data["authorization_servers"] == [issuer]


def test_rechaza_peticiones_para_otra_direccion(remote):
    response = post_mcp(remote, make_token(remote), Host="otra.direccion")
    assert response.status_code == 421


@pytest.mark.anyio
async def test_invitado_puede_consultar(anyio_backend, remote):
    result, _ = await call_tool(remote, GUEST, "buscar_productos", {})
    assert not result.is_error
    assert len(result.structured_content["productos"]) == 2


@pytest.mark.anyio
@pytest.mark.parametrize("mode", ["auto", "legacy"])
@pytest.mark.parametrize(
    "name, arguments",
    [
        ("crear_pedido", {"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}]}),
        ("anular_pedido", {"order_id": 4}),
    ],
)
async def test_invitado_no_puede_escribir(anyio_backend, remote, name, arguments, mode):
    shop = remote[2]
    shop.writes.clear()
    result, asked = await call_tool(remote, GUEST, name, arguments, mode)
    assert result.is_error
    assert "Como invitado solo puedes consultar" in result.content[0].text
    assert asked == []  # ni siquiera se le pregunta
    assert shop.writes == []


@pytest.mark.anyio
@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_propietario_anula_con_confirmacion(anyio_backend, remote, mode):
    shop = remote[2]
    shop.writes.clear()
    result, asked = await call_tool(remote, OWNER, "anular_pedido", {"order_id": 4}, mode)
    assert not result.is_error
    assert len(asked) == 1
    assert shop.writes == [("DELETE", "/orders/4")]


def test_en_remoto_sin_sesion_nadie_escribe():
    settings = RemoteSettings(
        _env_file=None, public_url="https://x.example", auth_issuer="https://y.example"
    )
    with pytest.raises(ToolError):
        exigir_propietario(settings)


def test_en_local_no_hay_inicio_de_sesion():
    settings = RemoteSettings(_env_file=None, public_url=None)
    assert configurar_remoto(settings) is None
    exigir_propietario(settings)  # no lanza error
