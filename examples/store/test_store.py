import unittest

from store import total


class StoreTests(unittest.TestCase):
    def test_multiple_items(self):
        self.assertEqual(total(15, 3), 45)

    def test_zero_items(self):
        self.assertEqual(total(15, 0), 0)

    def test_negative_price(self):
        with self.assertRaises(ValueError):
            total(-1, 3)
