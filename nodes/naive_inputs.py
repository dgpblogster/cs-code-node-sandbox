"""
The version that fails. Kept because the failure is the lesson.

Inputs look like numbers in the designer, so this treats them as numbers. In the node
they arrive as strings, and "10" * "2.50" is a TypeError, which the designer reports as
DynamicInvocationFailed with no mention of types at all.

Run it:  python noderunner.py nodes/naive_inputs.py --input quantity=10 --input unit_price=2.50
"""


def main(inputs):
    quantity = inputs.get("quantity")
    unit_price = inputs.get("unit_price")
    return {"total": quantity * unit_price}
