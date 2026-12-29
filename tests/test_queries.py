"""Consultas y fallos de la API."""

from datetime import datetime

import httpx2
import pytest

pytestmark = pytest.mark.anyio


async def test_ver_pedido_devuelve_nombres_y_total(connect):
    async with connect() as client:
        result = await client.call_tool("ver_pedido", {"order_id": 4})

    order = result.structured_content
    assert order["cliente"] == "Laura Gómez"
    assert order["lineas"][0]["producto"] == "Café de Etiopía"
    assert order["total"] == "18.00"


async def test_buscar_cliente_ignora_tildes_y_mayusculas(connect):
    async with connect() as client:
        result = await client.call_tool("buscar_cliente", {"texto": "GOMEZ"})

    [customer] = result.structured_content["clientes"]
    assert customer["nombre"] == "Laura Gómez"
    assert [order["numero"] for order in customer["pedidos"]] == [4]


@pytest.mark.parametrize(
    "args, expected",
    [
        ({}, ["Café de Etiopía", "Molinillo"]),
        ({"texto": "cafe"}, ["Café de Etiopía"]),
        ({"disponibilidad": "agotados"}, ["Molinillo"]),
        ({"orden": "precio_mayor"}, ["Molinillo", "Café de Etiopía"]),
    ],
)
async def test_buscar_productos_filtra_y_ordena(connect, args, expected):
    async with connect() as client:
        result = await client.call_tool("buscar_productos", args)

    assert [p["nombre"] for p in result.structured_content["productos"]] == expected


def _down(request):
    raise httpx2.ConnectError("caida", request=request)


def _slow(request):
    raise httpx2.ReadTimeout("lenta", request=request)


@pytest.mark.parametrize(
    "failure, message",
    [
        (_down, "No se puede conectar"),
        (_slow, "tardó demasiado"),
        (lambda r: httpx2.Response(401, json={"detail": "x"}), "rechazó la clave"),
        (lambda r: httpx2.Response(500, text="boom"), "código 500"),
        (lambda r: httpx2.Response(200, text="<html>"), "no es de la API"),
    ],
)
async def test_fallos_de_la_api_dan_un_mensaje_util(shop, connect, failure, message):
    shop.failure = failure

    async with connect() as client:
        result = await client.call_tool("buscar_productos", {})

    assert result.is_error
    assert message in result.content[0].text


@pytest.mark.parametrize(
    "tool, args, message",
    [
        ("ver_pedido", {"order_id": 0}, "entero mayor que 0"),
        ("ver_pedido", {"order_id": 999}, "No existe el pedido 999"),
        ("ver_pedido", {}, "Falta el parámetro: order_id"),
        ("buscar_cliente", {"texto": "a"}, "entre 2 y 100"),
        ("buscar_cliente", {"texto": "a" * 101}, "entre 2 y 100"),
        ("buscar_productos", {"orden": "barato"}, "precio_menor"),
        ("buscar_productos", {"disponible": "agotados"}, "Parámetro desconocido"),
    ],
)
async def test_datos_no_validos(connect, tool, args, message):
    async with connect() as client:
        result = await client.call_tool(tool, args)

    assert result.is_error
    assert message in result.content[0].text


async def test_las_fechas_llevan_zona_horaria(connect):
    # El esquema promete "date-time", que exige zona. Claude Code lo comprueba.
    async with connect() as client:
        order = await client.call_tool("ver_pedido", {"order_id": 4})
        search = await client.call_tool("buscar_cliente", {"texto": "laura"})

    dates = [
        order.structured_content["fecha"],
        search.structured_content["clientes"][0]["pedidos"][0]["fecha"],
    ]
    for date in dates:
        assert datetime.fromisoformat(date).utcoffset() is not None, date
