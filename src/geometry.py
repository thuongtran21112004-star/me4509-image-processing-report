"""Use homogeneous coordinates [4]. X points right and Y points up on the plane."""

from dataclasses import dataclass

import cv2
import numpy as np

from .dimensions import dimensions_from_box
from .orientation import axis_angle
from .orientation import smooth_axis as smooth_axis


@dataclass
class Measurement:
    center: np.ndarray
    length: float
    width: float
    box: np.ndarray

    @property
    def angle(self):
        return axis_angle(self.box)


def transform(points, matrix):
    p = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    q = np.c_[p, np.ones(len(p))] @ np.asarray(matrix, dtype=float).T
    if not np.isfinite(q).all() or np.any(np.abs(q[:, 2]) < 1e-9):
        raise ValueError("Points project to infinity; check calibration.")
    return (q[:, :2] / q[:, 2:3]).astype(np.float32)


def measure(points):
    p = np.asarray(points, np.float32).reshape(-1, 2)
    if len(p) < 3 or not np.isfinite(p).all() or abs(cv2.contourArea(p)) < 1e-5:
        raise ValueError("Degenerate contour.")
    rect = cv2.minAreaRect(p)
    box = cv2.boxPoints(rect)
    length, width = dimensions_from_box(box)
    return Measurement(np.asarray(rect[0]), length, width, box)
