# Servidor MCP de una tienda

Permite preguntar a un asistente de IA por los pedidos, clientes y productos de una tienda, y
crear o anular pedidos **siempre con confirmación de una persona**. Funciona en local y en
remoto, con inicio de sesión OAuth.

> *"¿Qué ha pedido Laura?"* → el asistente consulta la tienda y responde con sus pedidos.

**Servidor remoto:** `https://mcp-tienda-cafe-origen.onrender.com/mcp`
([estado](https://mcp-tienda-cafe-origen.onrender.com/salud))

Proyecto 5 de Neuronode, sobre la [API REST del proyecto 4](https://github.com/julio161612/API-Rest-Tienda).
La tienda, "Café Origen", y todos sus datos son inventados.

## El problema

Para saber qué pasó con un pedido hay que abrir la base de datos o llamar a la API a mano. Con
[MCP](https://modelcontextprotocol.io) (Model Context Protocol, un estándar para conectar
asistentes de IA con otros sistemas), el asistente usa la API por la persona, dentro de unos
límites que fija el servidor.

## Arquitectura

```mermaid
flowchart LR
    U[Persona] --> C[Cliente MCP<br>claude.ai o Claude Code]
    C -->|1. inicia sesión| W[WorkOS AuthKit]
    C -->|2. pregunta con token| S[Servidor MCP<br>Render]
    S -.->|3. verifica la firma| W
    S -->|4. API key| A[API REST<br>Render]
    A --> D[(Postgres<br>Neon)]
```

El servidor no guarda contraseñas: solo verifica los tokens que firma WorkOS. La clave de la
API la tiene el servidor, nunca el cliente.

## Tools

| Tool | Qué hace | Quién puede en remoto |
|---|---|---|
| `ver_pedido` | Pedido con cliente, productos y total | Cualquier usuario |
| `buscar_cliente` | Busca por nombre o email y muestra sus pedidos | Cualquier usuario |
| `buscar_productos` | Precio y stock, con filtro y orden | Cualquier usuario |
| `crear_pedido` | Crea un pedido, previa confirmación | Solo el propietario |
| `anular_pedido` | Anula un pedido, previa confirmación | Solo el propietario |

## Decisiones

| Decisión | Por qué | Qué descarté |
|---|---|---|
| Tools agrupadas por intención | El asistente elige mejor entre `buscar_cliente` y `ver_pedido` que entre rutas sueltas | Una tool por cada ruta de la API |
| Listas cerradas en filtro y orden | Un valor inventado se rechaza con las opciones válidas | Texto libre |
| Errores que guían | Dicen qué corregir, y el asistente puede hacerlo solo | Devolver el código de error |
| Confirmación con *elicitation* (el servidor pregunta a la persona) | El asistente no puede confirmar por ella | Un parámetro `confirmar=true` |
| Sin confirmación no se escribe | Un cliente que no sepa preguntar no cambia nada | Ejecutar igualmente |
| Invitados de solo lectura, comprobado en el servidor | La protección no depende del cliente | Ocultar las tools |
| Sin identificador de propietario, nadie escribe | Ante la duda, cerrado | Permitir por defecto |
| Un solo programa para local y remoto | Las tools no se desincronizan | Dos servidores |

## Fallos reales y cómo los arreglé

| Síntoma | Causa | Arreglo |
|---|---|---|
| Un parámetro mal escrito (`disponible` en vez de `disponibilidad`) devolvía todos los productos | El SDK descarta en silencio lo que no conoce | El servidor rechaza parámetros desconocidos e indica los válidos |
| Claude Desktop consultaba, pero no creaba pedidos | En mi prueba no admitía *elicitation* | Para las acciones uso Claude Code o claude.ai. No se llegó a escribir nada |
| Claude Code rechazaba las respuestas con fechas, aunque los tests pasaban | Las fechas no llevaban zona horaria | Se añade UTC y hay un test que lo comprueba |
| Tras iniciar sesión, el servidor respondía 401 (`InvalidAudienceError` en los logs) | El proveedor no tenía registrada la dirección del servidor, y el token salía con otro destinatario | Registrar la URL como *Resource Indicator* en WorkOS |

## Fases

| Fase | Contenido |
|---|---|
| 1 | Conexión del servidor con la API |
| 2 | Tools de consulta |
| 3 | Validación, listas cerradas y errores que guían |
| 4 | Crear y anular con confirmación |
| 5 | Conexión a Claude Desktop y Claude Code, y tests |
| 6 | Versión remota con OAuth |

El avance se puede seguir en el historial de commits.

## Pruébalo

### En la web de Claude (sin instalar nada)

1. En [claude.ai](https://claude.ai), ve a **Ajustes > Conectores** y añade un conector
   personalizado.
2. Pega `https://mcp-tienda-cafe-origen.onrender.com/mcp`.
3. Pulsa **Conectar** y regístrate en la pantalla que se abre.
4. En un chat nuevo, pregunta `¿Qué ha pedido Laura?` y después `Anula el pedido 4`.

Entrarás como invitado: verás los pedidos, y la anulación se rechazará.

### Con Claude Code

Crea un archivo `.mcp.json` en una carpeta:

```json
{
  "mcpServers": {
    "tienda-remota": {
      "type": "http",
      "url": "https://mcp-tienda-cafe-origen.onrender.com/mcp"
    }
  }
}
```

Abre una conversación nueva, escribe `/mcp`, elige `tienda-remota` e inicia sesión.

**La primera respuesta puede tardar un par de minutos:** los dos servicios usan el plan
gratuito de Render y se duermen si no se usan.

## Ejecutarlo en local

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Escribe en `.env` la misma clave que usa la API. Con la API clonada en una carpeta hermana
llamada `API REST Tienda`, arráncala con doble clic en `arrancar_api.bat`.

Para conectarlo a Claude Code (en `.mcp.json`) o a Claude Desktop (**Ajustes > Desarrollador >
Editar configuración**), cambiando las rutas:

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

## Publicar tu propia copia

Variables de entorno, además de las de `.env.example`: `TIENDA_HOST=0.0.0.0` en el
alojamiento. Arranque: `python -m tienda_mcp.server`. Ruta de salud: `/salud`. En el proveedor
de sesión hay que activar el registro de clientes (CIMD y DCR) y añadir la URL terminada en
`/mcp` como *Resource Indicator*.

## Tests

```
python -m pytest
```

52 tests con una API simulada: no necesitan nada encendido ni tocan datos. Los de la versión
remota arrancan el servidor por HTTP con un emisor de tokens falso y prueban tokens caducados,
falsos o para otro destinatario, y que un invitado no pueda escribir.

## Límites conocidos

- WorkOS está en su entorno de pruebas (*staging*).
- Los listados de la API no filtran ni paginan: el servidor filtra después de recibirlos todos.
