"""Deterministic synthetic scene. This is not camera accuracy evidence."""

import cv2
import numpy as np

from .calibration import Calibration

SIZE = (960, 640)
POINTS = np.array([[80, 65], [875, 100], [835, 580], [110, 550]], np.float32)


def profile():
    return Calibration.create(
        SIZE,
        POINTS,
        400,
        260,
        synthetic=True,
        camera_note="SYNTHETIC scene; ideal pinhole, no lens distortion",
    )


_SCENE_PROFILE = None


def scene(index, fps=30):
    global _SCENE_PROFILE
    if _SCENE_PROFILE is None:
        _SCENE_PROFILE = profile()
    c = _SCENE_PROFILE
    frame = np.full((SIZE[1], SIZE[0], 3), 205, np.uint8)
    cv2.fillConvexPoly(frame, POINTS.astype(np.int32), (240, 240, 240))
    t = index / fps
    specs = [
        (120 + 28 * np.sin(t), 175 + 12 * np.cos(t * 0.7), 90.0, 42.0, (25 + t * 18) % 180),
        (285 + 18 * np.cos(t * 0.8), 78 + 10 * np.sin(t), 65.0, 32.0, (145 - t * 12) % 180),
    ]
    truth = []
    for i, (x, y, length, width, angle) in enumerate(specs, 1):
        box = cv2.boxPoints(((x, y), (length, width), angle))
        image_box = c.to_image(box)
        cv2.fillConvexPoly(frame, np.rint(image_box).astype(np.int32), (40, 55, 70))
        truth.append(dict(id=i, x=x, y=y, length=length, width=width, angle=angle))
    return frame, truth
