from . import shipping


def lookup_shipping_func():
    return getattr(shipping, "compute_shipping_fee")
