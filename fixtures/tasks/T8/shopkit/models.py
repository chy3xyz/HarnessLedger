STATUSES = ("pending", "paid", "shipped", "cancelled")


class Customer:
    def __init__(self, name, tier="standard"):
        self.name = name
        self.tier = tier


class Order:
    def __init__(self, order_id, customer, items, region="US", status="pending", coupon=None):
        self.order_id = order_id
        self.customer = customer
        self.items = list(items)
        self.region = region
        self.status = status
        self.coupon = coupon

    def subtotal(self):
        return round(sum(line["qty"] * line["price"] for line in self.items), 2)
