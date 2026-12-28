from .orders import quote
from . import shipping


def summarize(orders):
    by_status = {"pending": 0, "paid": 0, "shipped": 0, "cancelled": 0}
    revenue = 0.0
    for o in orders:
        by_status[o.status] += 1
        if o.status in ("paid", "shipped"):
            revenue = round(revenue + quote(o)["total"], 2)
    return {"by_status": by_status, "revenue": revenue}


def express_fee_total(orders):
    total = 0.0
    for o in orders:
        total += shipping.compute_shipping_fee(o, "express", 0.0)
    return round(total, 2)
