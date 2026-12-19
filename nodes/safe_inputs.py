"""
The same calculation, written for the contract the node actually has.

Every literal input arrives as a string, so each one is converted before use, and each
conversion says what it wants. Empty and missing values are handled, because a dynamic
input from an earlier step can be either.

Run it:  python noderunner.py nodes/safe_inputs.py --input quantity=10 --input unit_price=2.50
"""


def as_int(inputs, name, default=0):
    raw = (inputs.get(name) or "").strip()
    if not raw:
        return default
    try:
        return int(float(raw))      # "10.0" is a valid integer from the designer
    except ValueError as exc:
        raise ValueError(f"Input '{name}' should be a whole number, got {raw!r}") from exc


def as_float(inputs, name, default=0.0):
    raw = (inputs.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Input '{name}' should be a number, got {raw!r}") from exc


def main(inputs):
    quantity = as_int(inputs, "quantity")
    unit_price = as_float(inputs, "unit_price")
    discount = as_float(inputs, "discount_pct")

    subtotal = quantity * unit_price
    total = round(subtotal * (1 - discount / 100), 2)

    return {
        "subtotal": round(subtotal, 2),
        "discount_applied": round(subtotal - total, 2),
        "total": total,
    }
