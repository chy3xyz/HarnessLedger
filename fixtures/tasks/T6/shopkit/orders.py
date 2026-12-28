from .models import Order
from .pricing import subtotal
from .discounts import discount_amount
from .tax import tax_amount
from .shipping import compute_shipping_fee
from .validators import validate_order

ALLOWED_TRANSITIONS = {
    "pending": ("paid", "cancelled"),
    "paid": ("shipped", "cancelled"),
    "shipped": (),
    "cancelled": (),
}


def create_order(order_id, customer, items, region="US", coupon=None):
    order = Order(order_id, customer, items, region=region, coupon=coupon)
    validate_order(order)
    return order


def quote(order, shipping_method="standard"):
    sub = subtotal(order)
    discount = discount_amount(order)
    after_discount = round(sub - discount, 2)
    tax = tax_amount(order, sub)
    shipping = compute_shipping_fee(order, shipping_method, sub)
    return {
        "subtotal": sub,
        "discount": discount,
        "tax": tax,
        "shipping": shipping,
        "total": round(after_discount + tax + shipping, 2),
    }


def transition(order, target):
    allowed = ALLOWED_TRANSITIONS.get(order.status, ())
    if target not in allowed:
        raise ValueError(f"cannot transition from {order.status} to {target}")
    order.status = target
    return order
