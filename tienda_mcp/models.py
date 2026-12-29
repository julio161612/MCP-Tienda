"""Forma de los datos que entran y salen de las tools."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def asumir_utc(fecha: datetime) -> datetime:
    """Añade la zona UTC a una fecha sin zona: la API las envía así."""
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)


FechaUTC = Annotated[datetime, AfterValidator(asumir_utc)]


class LineaNueva(BaseModel):
    """Una línea de un pedido que se quiere crear."""

    model_config = ConfigDict(extra="forbid")  # un campo mal escrito no se ignora

    product_id: int = Field(ge=1, description="Número del producto")
    quantity: int = Field(ge=1, le=1000, description="Unidades")


class Confirmacion(BaseModel):
    """Respuesta de la persona a una confirmación."""

    confirmar: bool = Field(description="¿Confirmas la operación?")


class ResultadoAccion(BaseModel):
    hecho: bool  # False: no se ha cambiado nada
    mensaje: str


class LineaPedido(BaseModel):
    producto: str
    cantidad: int
    precio_unitario: Decimal  # precio en el momento de la compra


class DetallePedido(BaseModel):
    numero: int
    fecha: FechaUTC
    cliente: str
    lineas: list[LineaPedido]
    total: Decimal


class ResumenPedido(BaseModel):
    numero: int
    fecha: FechaUTC
    total: Decimal


class Cliente(BaseModel):
    numero: int
    nombre: str
    email: str
    pedidos: list[ResumenPedido]


class BusquedaClientes(BaseModel):
    clientes: list[Cliente]
    aviso: str | None = None


class Producto(BaseModel):
    numero: int
    nombre: str
    precio: Decimal  # precio actual
    stock: int


class BusquedaProductos(BaseModel):
    productos: list[Producto]
    aviso: str | None = None
