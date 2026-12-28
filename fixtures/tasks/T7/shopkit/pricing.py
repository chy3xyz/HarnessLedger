def line_total(item):
    return round(item["qty"] * item["price"], 2)


def subtotal(order):
    return round(sum(line_total(i) for i in order.items), 2)
