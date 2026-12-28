from . import config

__all__ = ["compute_shipping_fee"]


def compute_shipping_fee(order, method="standard", subtotal_after_discount=None):
    if method not in config.SHIPPING_BASE:
        raise ValueError(f"unknown shipping method: {method}")
    basis = order.subtotal() if subtotal_after_discount is None else subtotal_after_discount
    if method == "standard" and basis >= config.FREE_SHIPPING_THRESHOLD:
        return 0.0
    return config.SHIPPING_BASE[method]
