"""Dimension feature: lengths of a rotated enclosing rectangle in the input coordinate units."""

import numpy as np


def dimensions_from_box(box):
    box = np.asarray(box, dtype=float).reshape(4, 2)
    lengths = np.linalg.norm(np.roll(box, -1, axis=0) - box, axis=1)
    if not np.isfinite(lengths).all() or min(lengths) < 1e-6:
        raise ValueError("Degenerate bounding box.")
    return float(max(lengths)), float(min(lengths))


def dimension_fields(box, unit):
    if unit not in ("px", "mm"):
        raise ValueError("Dimension unit must be px or mm.")
    length, width = dimensions_from_box(box)
    return {"length_" + unit: round(length, 3), "width_" + unit: round(width, 3)}
