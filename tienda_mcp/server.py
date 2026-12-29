"""Punto de entrada del servidor MCP."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, Any, Literal

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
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
from tienda_mcp.validation import con_mensaje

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


class TiendaServer(MCPServer):
    """MCPServer que además rechaza parámetros desconocidos o ausentes."""

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context | None = None
    ):
        """Revisa los nombres de los parámetros antes de ejecutar la tool.

        Sin esto, el SDK descarta en silencio un parámetro mal escrito.
        """
        tool = next((t for t in await self.list_tools() if t.name == name), None)
        if tool is not None:  # si la tool no existe, ya responde el SDK
            valid = tool.input_schema.get("properties", {})
            unknown = [key for key in arguments if key not in valid]
            missing = [
                key for key in tool.input_schema.get("required", []) if key not in arguments
            ]
            problems = []
            if unknown:
                problems.append(f"Parámetro desconocido: {', '.join(unknown)}.")
            if missing:
                problems.append(f"Falta el parámetro: {', '.join(missing)}.")
            if problems:
                raise ToolError(
                    f"{' '.join(problems)} Los válidos son: {', '.join(valid)}."
                )
        return await super().call_tool(name, arguments, context)


mcp = TiendaServer("tienda", lifespan=lifespan)


@mcp.tool(annotations=SOLO_LECTURA)
async def ver_pedido(
    order_id: Annotated[
        int,
        Field(ge=1, description="Número del pedido"),
        con_mensaje(
            "El número de pedido es un entero mayor que 0. "
            "Si no lo sabes, usa buscar_cliente."
        ),
    ],
    ctx: Context[AppContext],
) -> DetallePedido:
    """Muestra un pedido: cliente, fecha, productos, cantidades, precios pagados y total."""
    client = ctx.request_context.lifespan_context.client
    order = await api_request(
        client,
        "GET",
        f"/orders/{order_id}",
        not_found=(
            f"No existe el pedido {order_id}. "
            "Usa buscar_cliente para ver los pedidos de una persona."
        ),
    )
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
        StringConstraints(strip_whitespace=True, min_length=2, max_length=100),
        Field(description="Parte del nombre o del email"),
        con_mensaje(
            "Escribe entre 2 y 100 caracteres del nombre o del email del cliente."
        ),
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
        str,
        Field(max_length=100, description="Parte del nombre; vacío no filtra por nombre"),
        con_mensaje("Escribe como máximo 100 caracteres del nombre del producto."),
    ] = "",
    disponibilidad: Annotated[
        Literal["todos", "disponibles", "agotados"],
        Field(description="Filtra según haya stock o no"),
        con_mensaje("disponibilidad debe ser: todos, disponibles o agotados."),
    ] = "todos",
    orden: Annotated[
        Literal["nombre", "precio_menor", "precio_mayor"],
        Field(description="Cómo ordenar el resultado"),
        con_mensaje("orden debe ser: nombre, precio_menor o precio_mayor."),
    ] = "nombre",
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
        and (
            disponibilidad == "todos"
            or (product["stock"] > 0) == (disponibilidad == "disponibles")
        )
    ]
    if orden == "nombre":
        found.sort(key=lambda p: normalizar(p.nombre))
    else:
        found.sort(key=lambda p: p.precio, reverse=orden == "precio_mayor")
    return BusquedaProductos(
        productos=found,
        aviso=None
        if found
        else (
            "Ningún producto coincide. Para ver el catálogo entero, deja el texto "
            "vacío y usa disponibilidad 'todos'."
        ),
    )


if __name__ == "__main__":
    mcp.run()  # sin argumentos usa stdio
