"""Acciones: sin un "sí" de la persona no se cambia nada."""

import pytest

pytestmark = pytest.mark.anyio

NEW_ORDER = {"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}]}
ACTIONS = [("crear_pedido", NEW_ORDER), ("anular_pedido", {"order_id": 4})]


async def test_aceptar_crea_el_pedido(shop, connect):
    async with connect(answer=True) as client:
        result = await client.call_tool("crear_pedido", NEW_ORDER)

    assert result.structured_content["hecho"] is True
    assert shop.writes == [("POST", "/orders", NEW_ORDER)]


async def test_aceptar_anula_el_pedido(shop, connect):
    async with connect(answer=True) as client:
        result = await client.call_tool("anular_pedido", {"order_id": 4})

    assert result.structured_content["hecho"] is True
    assert shop.writes == [("DELETE", "/orders/4")]


@pytest.mark.parametrize("tool, args", ACTIONS)
@pytest.mark.parametrize("answer", [False, "decline", "cancel"])
async def test_rechazar_no_escribe(shop, connect, tool, args, answer):
    async with connect(answer=answer) as client:
        result = await client.call_tool(tool, args)

    assert result.structured_content["hecho"] is False
    assert shop.writes == []


@pytest.mark.parametrize("tool, args", ACTIONS)
async def test_cliente_sin_confirmacion_no_escribe(shop, connect, tool, args):
    with pytest.raises(Exception):
        async with connect(answer=None) as client:
            await client.call_tool(tool, args)

    assert shop.writes == []


@pytest.mark.parametrize(
    "args, message",
    [
        ({**NEW_ORDER, "items": [{"product_id": 1, "quantity": 28}]}, "Sin stock"),
        ({**NEW_ORDER, "items": NEW_ORDER["items"] * 2}, "repetido"),
        ({**NEW_ORDER, "items": [{"product_id": 9, "quantity": 1}]}, "No existe el producto"),
        ({**NEW_ORDER, "items": []}, "lista de 1 a 20"),
        ({**NEW_ORDER, "confirmacion": {"confirmar": True}}, "Parámetro desconocido"),
    ],
)
async def test_pedido_imposible_no_llega_a_preguntar(shop, connect, args, message):
    # answer=None: si el servidor preguntara, la llamada fallaría y el test también.
    async with connect(answer=None) as client:
        result = await client.call_tool("crear_pedido", args)

    assert result.is_error
    assert message in result.content[0].text
    assert shop.writes == []
