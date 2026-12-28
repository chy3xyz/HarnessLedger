import unittest

from shopkit.models import Customer, Order
from shopkit import shipping, discounts, orders, reports, validators


def make_order(total_price=60.0, coupon=None, status="pending", region="US"):
    return Order("A1", Customer("Ada"), [{"sku": "X", "qty": 1, "price": total_price}],
                 region=region, status=status, coupon=coupon)


class ShopkitBaselineTests(unittest.TestCase):
    def test_subtotal(self):
        self.assertEqual(make_order(12.5).subtotal(), 12.5)

    def test_shipping_fee(self):
        o = make_order()
        self.assertEqual(shipping.compute_shipping_fee(o, "standard", 60.0), 0.0)
        self.assertEqual(shipping.compute_shipping_fee(o, "standard", 10.0), 5.0)

    def test_fixed_coupon_normal(self):
        self.assertEqual(discounts.discount_amount(make_order(100.0, coupon="SAVE5")), 5.0)

    def test_quote_without_coupon(self):
        q = orders.quote(make_order(60.0))
        self.assertEqual(q, {"subtotal": 60.0, "discount": 0.0, "tax": 4.8, "shipping": 0.0, "total": 64.8})

    def test_transitions(self):
        o = make_order()
        orders.transition(o, "paid")
        orders.transition(o, "shipped")
        with self.assertRaises(ValueError):
            orders.transition(o, "pending")

    def test_validate_region(self):
        with self.assertRaises(ValueError):
            validators.validate_order(make_order(region="XX"))

    def test_summarize(self):
        s = reports.summarize([make_order(60.0, status="paid")])
        self.assertEqual(s["revenue"], 64.8)
        self.assertEqual(s["by_status"]["paid"], 1)


if __name__ == "__main__":
    unittest.main()
