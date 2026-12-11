"""Discount rules applied at checkout."""

from decimal import ROUND_HALF_UP, Decimal

TAX_RATE = Decimal("0.21")


def volume_discount(quantity: int) -> Decimal:
    """Tiered discount: 5% from 10 units, 10% from 50, 15% from 100."""
    if quantity >= 100:
        return Decimal("0.15")
    if quantity >= 50:
        return Decimal("0.10")
    if quantity >= 10:
        return Decimal("0.05")
    return Decimal("0")


def price_with_tax(unit_price: Decimal, quantity: int) -> Decimal:
    """Total price after the volume discount, with VAT, rounded to cents."""
    subtotal = unit_price * quantity * (1 - volume_discount(quantity))
    total = subtotal * (1 + TAX_RATE)
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def apply_coupon(total: Decimal, code: str, coupons: dict[str, Decimal]) -> Decimal:
    """Subtracts a fixed-amount coupon, never going below zero."""
    return max(Decimal("0"), total - coupons.get(code.upper(), Decimal("0")))
