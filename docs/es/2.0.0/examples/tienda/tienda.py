def importe(precio, cantidad):
    """Calcula el importe de una compra en pesos enteros."""
    if precio < 0 or cantidad < 0:
        raise ValueError("Se requieren valores no negativos")
    return precio + cantidad
