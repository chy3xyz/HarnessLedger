COUPONS = {
    "SAVE10": ("percent", 0.10),
    "SAVE5": ("fixed", 5.0),
    "VIP20": ("percent", 0.20),
}

MAX_DISCOUNT_RATIO = 0.30


def discount_amount(order):
    if not order.coupon or order.coupon not in COUPONS:
        return 0.0
    kind, value = COUPONS[order.coupon]
    sub = round(sum(i["qty"] * i["price"] for i in order.items), 2)
    if kind == "percent":
        raw = sub * value * (1.25 if order.customer.tier == "vip" else 1.0)
        return round(min(raw, sub * MAX_DISCOUNT_RATIO), 2)
    return round(value, 2)
