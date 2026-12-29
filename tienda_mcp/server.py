"""Punto de entrada del servidor MCP."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver import Context

from tienda_mcp.api import api_request, create_client
from tienda_mcp.config import load_settings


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


@mcp.tool()
async def comprobar_conexion(ctx: Context[AppContext]) -> str:
    """Comprueba que el servidor puede hablar con la API de la tienda."""
    client = ctx.request_context.lifespan_context.client
    products = await api_request(client, "GET", "/products")
    return f"Conexión correcta. Productos en la tienda: {len(products)}."


if __name__ == "__main__":
    mcp.run()  # sin argumentos usa stdio
