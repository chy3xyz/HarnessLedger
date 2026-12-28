from . import config


def tax_amount(order, taxable_amount):
    rate = config.TAX_RATES.get(order.region, 0.0)
    return round(max(0.0, taxable_amount) * rate, 2)
