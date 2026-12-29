"""Preguntas de confirmación (elicitation) antes de cambiar datos.

Estas funciones solo leen: el SDK puede ejecutarlas más de una vez.
"""

from decimal import Decimal

from mcp.server.mcpserver import Context, Elicit
from mcp.server.mcpserver.exceptions import ToolError

from tienda_mcp.api import api_request
from tienda_mcp.auth import exigir_propietario
from tienda_mcp.context import AppContext
from tienda_mcp.models import Confirmacion, LineaNueva


async def confirmar_pedido(
    customer_id: int, items: list[LineaNueva], ctx: Context[AppContext]
) -> Elicit[Confirmacion]:
    """Comprueba que el pedido es posible y pregunta a la persona si lo crea."""
    exigir_propietario(ctx.request_context.lifespan_context.remoto)
    if len({item.product_id for item in items}) != len(items):
        raise ToolError(
            "Hay un producto repetido. Junta sus unidades en una sola línea."
        )
    client = ctx.request_context.lifespan_context.client
    customer = await api_request(
        client,
        "GET",
        f"/customers/{customer_id}",
        not_found=f"No existe el cliente {customer_id}. Usa buscar_cliente.",
    )
    products = {p["id"]: p for p in await api_request(client, "GET", "/products")}

    lines = []
    total = Decimal("0")
    for item in items:
        product = products.get(item.product_id)
        if product is None:
            raise ToolError(
                f"No existe el producto {item.product_id}. Usa buscar_productos."
            )
        if product["stock"] < item.quantity:
            raise ToolError(
                f"Sin stock suficiente de {product['name']}: pides {item.quantity} "
                f"y quedan {product['stock']}."
            )
        total += Decimal(product["price"]) * item.quantity
        lines.append(f"- {item.quantity} × {product['name']} a {product['price']}")

    return Elicit(
        f"¿Crear este pedido para {customer['name']}?\n"
        + "\n".join(lines)
        + f"\nTotal: {total}",
        Confirmacion,
    )


async def confirmar_anulacion(
    order_id: int, ctx: Context[AppContext]
) -> Elicit[Confirmacion]:
    """Enseña el pedido y pregunta a la persona si lo anula."""
    exigir_propietario(ctx.request_context.lifespan_context.remoto)
    client = ctx.request_context.lifespan_context.client
    order = await api_request(
        client,
        "GET",
        f"/orders/{order_id}",
        not_found=f"No existe el pedido {order_id}. Usa buscar_cliente.",
    )
    customer = await api_request(client, "GET", f"/customers/{order['customer_id']}")
    products = await api_request(client, "GET", "/products")
    names = {p["id"]: p["name"] for p in products}
    lines = [
        f"- {item['quantity']} × {names.get(item['product_id'], item['product_id'])}"
        for item in order["items"]
    ]
    return Elicit(
        f"¿Anular el pedido {order_id} de {customer['name']}?\n"
        + "\n".join(lines)
        + f"\nTotal: {order['total']}\n"
        "El pedido se borrará y sus unidades volverán al stock.",
        Confirmacion,
    )
