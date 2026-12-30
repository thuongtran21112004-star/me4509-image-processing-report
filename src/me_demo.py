"""Synthetic source for the three objects. No camera or external assets needed."""

import cv2
import numpy as np

from .calibration import Calibration


def demo_profile():
    return Calibration.create(
        (1000, 720),
        [[45, 52], [950, 41], [966, 665], [33, 679]],
        300,
        200,
        synthetic=True,
        camera_note="synthetic three-shape demo",
    )


def fill(frame, polygon, color):
    """Paint a convex polygon by pixel coverage. fillConvexPoly would enlarge it by about half a pixel."""
    p = cv2.convexHull(np.asarray(polygon, np.float32))[:, 0].astype(float)
    if cv2.contourArea(p.astype(np.float32), True) < 0:
        p = p[::-1]
    h, w = frame.shape[:2]
    x0, y0 = np.maximum(np.floor(p.min(axis=0)).astype(int) - 1, 0)
    x1, y1 = np.minimum(np.ceil(p.max(axis=0)).astype(int) + 2, [w, h])
    if x0 >= x1 or y0 >= y1:
        return
    x, y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
    distance = np.full(x.shape, -np.inf)
    for a, e in zip(p, np.roll(p, -1, axis=0) - p):
        size = np.hypot(*e)
        if size > 1e-6:
            distance = np.maximum(distance, ((x - a[0]) * e[1] - (y - a[1]) * e[0]) / size)
    cover = np.clip(0.5 - distance, 0, 1)[:, :, None]
    part = frame[y0:y1, x0:x1]
    part[:] = np.rint(part * (1 - cover) + np.array(color) * cover)


def scene(cal, index, hide=None, eye=None):
    """eye adds the side walls seen by a camera above the plane."""
    w, h = cal.image_size
    frame = np.full((h, w, 3), 244, np.uint8)
    t = index / 30  # Synthetic time in seconds at 30 frames/s (report §6.4).
    a = np.linspace(0, 2 * np.pi, 90, endpoint=False)
    shapes = [
        (
            "CN",
            np.array([[-25, -15], [25, -15], [25, 15], [-25, 15]]),
            (150 + 40 * np.sin(t), 147 + 16 * np.cos(t)),
            -30 + 23 * t,
        ),
        (
            "TG",
            np.array([[2, 0], [-1, np.sqrt(3)], [-1, -np.sqrt(3)]]) * 25 / np.sqrt(3),
            (215 + 28 * np.cos(t), 47),
            27 - 27 * t,
        ),
        ("TR", np.c_[20 * np.cos(a), 20 * np.sin(a)], (80, 51 + 13 * np.sin(t)), 0),
    ]
    for label, vertices, center, angle in shapes:
        if label == hide:
            continue
        u = np.radians(angle)
        points = vertices @ np.array([[np.cos(u), np.sin(u)], [-np.sin(u), np.cos(u)]]) + center
        if eye:
            points = np.vstack([points, eye[0] + (points - eye[0]) * eye[1]])
        fill(frame, cal.to_image(points), (111, 63, 30))
    return frame
