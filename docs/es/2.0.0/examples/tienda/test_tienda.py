import unittest

from tienda import importe


class Tienda(unittest.TestCase):
    def test_varias_piezas(self):
        self.assertEqual(importe(15, 3), 45)

    def test_sin_piezas(self):
        self.assertEqual(importe(15, 0), 0)

    def test_negativos(self):
        with self.assertRaises(ValueError):
            importe(-1, 3)
