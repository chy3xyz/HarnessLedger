import unittest
from mathkit.calc import add, divide, average, PRECISION, format_result


class TestCalc(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_divide(self):
        self.assertEqual(divide(6, 3), 2.0)

    def test_average(self):
        self.assertEqual(average([1, 2, 3]), 2.0)

    def test_precision(self):
        self.assertEqual(PRECISION, 2)
        self.assertEqual(format_result(3.14159), "3.14")


if __name__ == "__main__":
    unittest.main()
