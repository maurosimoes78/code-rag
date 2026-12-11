"""Inventory service: stock levels, reservations and automatic reordering."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class OutOfStockError(Exception):
    """Raised when a reservation asks for more units than are available."""


@dataclass
class Product:
    sku: str
    name: str
    quantity: int = 0
    reorder_point: int = 10
    reorder_quantity: int = 50
    reserved: int = 0

    @property
    def available(self) -> int:
        return self.quantity - self.reserved


@dataclass
class PurchaseOrder:
    sku: str
    quantity: int
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class InventoryService:
    """Keeps track of products and raises purchase orders when stock runs low."""

    def __init__(self) -> None:
        self._products: dict[str, Product] = {}
        self._orders: list[PurchaseOrder] = []

    def add_product(self, product: Product) -> None:
        if product.sku in self._products:
            raise ValueError(f"duplicate sku: {product.sku}")
        self._products[product.sku] = product

    def reserve(self, sku: str, units: int) -> None:
        """Reserves units for a pending order, failing if stock is insufficient."""
        product = self._products[sku]
        if units > product.available:
            raise OutOfStockError(f"only {product.available} units of {sku} available")
        product.reserved += units
        self._reorder_if_needed(product)

    def ship(self, sku: str, units: int) -> None:
        """Ships previously reserved units and decrements the stock."""
        product = self._products[sku]
        if units > product.reserved:
            raise ValueError("cannot ship more units than were reserved")
        product.reserved -= units
        product.quantity -= units
        logger.info("shipped %d x %s", units, sku)

    def restock(self, sku: str, units: int) -> None:
        self._products[sku].quantity += units

    def _reorder_if_needed(self, product: Product) -> None:
        pending = any(order.sku == product.sku for order in self._orders)
        if product.available <= product.reorder_point and not pending:
            self._orders.append(PurchaseOrder(product.sku, product.reorder_quantity))
            logger.warning("reorder raised for %s", product.sku)

    @property
    def purchase_orders(self) -> list[PurchaseOrder]:
        return list(self._orders)
