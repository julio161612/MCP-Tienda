"""Punto de entrada del servidor MCP."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp_types import ToolAnnotations
from pydantic import Field, StringConstraints

from tienda_mcp.api import api_request, create_client
from tienda_mcp.config import load_settings
from tienda_mcp.models import (
    BusquedaClientes,
    BusquedaProductos,
    Cliente,
    DetallePedido,
    LineaPedido,
    Producto,
    ResumenPedido,
)
from tienda_mcp.text import normalizar

MAX_CLIENTES = 10

# Pista para el cliente MCP: estas tools no modifican nada.
SOLO_LECTURA = ToolAnnotations(read_only_hint=True)


@dataclass
class AppContext:
    """Recursos que comparten todas las tools."""

    client: httpx2.AsyncClient


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[AppContext]:
    """Abre el cliente HTTP al arrancar y lo cierra al apagar."""
    async with create_client(load_settings()) as client:
        yield AppContext(client=client)


mcp = MCPServer("tienda", lifespan=lifespan)


@mcp.tool(annotations=SOLO_LECTURA)
async def ver_pedido(
    order_id: Annotated[int, Field(description="Número del pedido")],
    ctx: Context[AppContext],
) -> DetallePedido:
    """Muestra un pedido: cliente, fecha, productos, cantidades, precios pagados y total."""
    client = ctx.request_context.lifespan_context.client
    order = await api_request(client, "GET", f"/orders/{order_id}")
    customer = await api_request(client, "GET", f"/customers/{order['customer_id']}")
    products = await api_request(client, "GET", "/products")
    names = {product["id"]: product["name"] for product in products}
    return DetallePedido(
        numero=order["id"],
        fecha=order["created_at"],
        cliente=customer["name"],
        lineas=[
            LineaPedido(
                producto=names.get(item["product_id"], f"Producto {item['product_id']}"),
                cantidad=item["quantity"],
                precio_unitario=item["unit_price"],
            )
            for item in order["items"]
        ],
        total=order["total"],
    )


@mcp.tool(annotations=SOLO_LECTURA)
async def buscar_cliente(
    texto: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=2),
        Field(description="Parte del nombre o del email"),
    ],
    ctx: Context[AppContext],
) -> BusquedaClientes:
    """Busca clientes por nombre o email y muestra los pedidos de cada uno.

    Si hay varias coincidencias, pregunta al usuario a cuál se refiere.
    """
    client = ctx.request_context.lifespan_context.client
    wanted = normalizar(texto)
    found = [
        customer
        for customer in await api_request(client, "GET", "/customers")
        if wanted in normalizar(customer["name"])
        or wanted in normalizar(customer["email"])
    ]
    if not found:
        return BusquedaClientes(
            clientes=[],
            aviso="Ningún cliente coincide. Prueba con otra parte del nombre o el email.",
        )
    orders = await api_request(client, "GET", "/orders")
    return BusquedaClientes(
        clientes=[
            Cliente(
                numero=customer["id"],
                nombre=customer["name"],
                email=customer["email"],
                pedidos=[
                    ResumenPedido(
                        numero=order["id"],
                        fecha=order["created_at"],
                        total=order["total"],
                    )
                    for order in orders
                    if order["customer_id"] == customer["id"]
                ],
            )
            for customer in found[:MAX_CLIENTES]
        ],
        aviso=(
            f"Hay {len(found)} coincidencias y solo se muestran {MAX_CLIENTES}. "
            "Pide un texto más concreto."
            if len(found) > MAX_CLIENTES
            else None
        ),
    )


@mcp.tool(annotations=SOLO_LECTURA)
async def buscar_productos(
    ctx: Context[AppContext],
    texto: Annotated[
        str, Field(description="Parte del nombre; vacío muestra el catálogo entero")
    ] = "",
) -> BusquedaProductos:
    """Busca productos y muestra su precio actual y las unidades en stock."""
    client = ctx.request_context.lifespan_context.client
    wanted = normalizar(texto)
    found = [
        Producto(
            numero=product["id"],
            nombre=product["name"],
            precio=product["price"],
            stock=product["stock"],
        )
        for product in await api_request(client, "GET", "/products")
        if wanted in normalizar(product["name"])
    ]
    return BusquedaProductos(
        productos=found,
        aviso=None if found else "Ningún producto coincide. Deja el texto vacío para verlos todos.",
    )


if __name__ == "__main__":
    mcp.run()  # sin argumentos usa stdio
