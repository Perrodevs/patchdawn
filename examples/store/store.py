def total(price, quantity):
    """Calculate the purchase total in whole units of currency."""
    if price < 0 or quantity < 0:
        raise ValueError("Price and quantity must be nonnegative")
    return price + quantity
