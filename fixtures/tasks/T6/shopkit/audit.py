from .shipping import compute_shipping_fee


def shipping_breakdown(order):
    return {
        "standard": compute_shipping_fee(order, "standard", 0.0),
        "express": compute_shipping_fee(order, "express", 0.0),
    }
