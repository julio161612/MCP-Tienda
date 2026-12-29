# Servidor MCP de una tienda

Servidor MCP que permite a un asistente de IA consultar y gestionar una tienda a través de
su [API REST](https://github.com/julio161612/API-Rest-Tienda). Proyecto 5 de Neuronode.

## Tools

| Tool | Qué hace |
|---|---|
| `ver_pedido` | Muestra un pedido con cliente, productos y total |
| `buscar_cliente` | Busca por nombre o email y muestra sus pedidos |
| `buscar_productos` | Precio y stock, con filtro y orden |
| `crear_pedido` | Crea un pedido, previa confirmación de la persona |
| `anular_pedido` | Anula un pedido, previa confirmación de la persona |

Las acciones usan *elicitation*: el cliente MCP debe admitirla. Si no, no se cambia nada.

## Preparar el entorno

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Escribe en `.env` la misma clave que usa la API.

## Arrancar la API

Con la API clonada en una carpeta hermana llamada `API REST Tienda`, doble clic en
`arrancar_api.bat`.

## Conectar con Claude Desktop

En **Ajustes > Desarrollador > Editar configuración**, añade (cambiando las rutas):

```json
{
  "mcpServers": {
    "tienda": {
      "command": "C:\\ruta\\al\\proyecto\\.venv\\Scripts\\python.exe",
      "args": ["-m", "tienda_mcp.server"],
      "env": { "PYTHONPATH": "C:\\ruta\\al\\proyecto" }
    }
  }
}
```

Cierra Claude Desktop del todo (icono junto al reloj > Salir) y ábrelo de nuevo.

## Conectar con Claude Code (para crear y anular)

Las acciones necesitan un cliente que admita *elicitation*. En nuestra prueba, Claude Desktop
consultó sin problemas pero no mostró la confirmación, así que no creó el pedido.

Para usar Claude Code, crea un archivo `.mcp.json` en la carpeta del proyecto con la misma
entrada `mcpServers` de arriba, abre una conversación nueva y acepta el servidor `tienda`.
Ese archivo lleva rutas de tu ordenador: no lo subas a Git.

## Tests

```
python -m pytest
```

Usan una API simulada: no necesitan la API encendida ni tocan datos.
