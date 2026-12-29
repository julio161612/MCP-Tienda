"""Forma de los datos que devuelven las tools."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class LineaPedido(BaseModel):
    producto: str
    cantidad: int
    precio_unitario: Decimal  # precio en el momento de la compra


class DetallePedido(BaseModel):
    numero: int
    fecha: datetime
    cliente: str
    lineas: list[LineaPedido]
    total: Decimal


class ResumenPedido(BaseModel):
    numero: int
    fecha: datetime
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
