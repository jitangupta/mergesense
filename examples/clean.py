"""Compute the area of a rectangle."""

def rectangle_area(width: float, height: float) -> float:
    """Return width * height. Raises ValueError on negative input."""
    if width < 0 or height < 0:
        raise ValueError("dimensions must be non-negative")
    return width * height
