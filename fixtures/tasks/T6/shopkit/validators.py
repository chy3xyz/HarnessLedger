from . import config
from .models import STATUSES

STATUS_CODES = {"pending": 0, "paid": 1, "shipped": 2, "cancelled": 3}


def validate_order(order):
    if order.status not in STATUSES or order.status not in STATUS_CODES:
        raise ValueError(f"invalid status: {order.status}")
    if order.region not in config.TAX_RATES:
        raise ValueError(f"unknown region: {order.region}")
    for item in order.items:
        if item["qty"] <= 0 or item["price"] < 0:
            raise ValueError("item quantity and price must be positive")
    return True
