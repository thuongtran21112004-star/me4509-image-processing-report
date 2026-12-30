"""Threshold, morphology and contour quality checks on the working plane."""

from dataclasses import dataclass

import cv2
import numpy as np

from .geometry import measure, transform


@dataclass
class Settings:
    polarity: str = "dark"
    threshold: int = -1  # Select Otsu's threshold [5] when the value is -1.
    min_area: float = 400
    kernel: int = 3
    rectangularity: float = 0.78
    max_objects: int = 5
    shadow_filter: bool = True  # ME4509 auto threshold for black blocks on light paper


@dataclass
class Detection:
    contour: np.ndarray
    measurement: object
    image_box: np.ndarray
    valid: bool
    reason: str


_ROI_CACHE = {}


def _roi_masks(h, w, calibration):
    """ROI and its eroded interior depend only on image size and calibration points."""
    key = (
        h,
        w,
        None if calibration is None else np.asarray(calibration.points, np.float32).tobytes(),
    )
    cached = _ROI_CACHE.get(key)
    if cached is None:
        roi = np.zeros((h, w), np.uint8)
        if calibration:
            cv2.fillConvexPoly(roi, np.rint(calibration.points).astype(np.int32), 255)
        else:
            roi[:] = 255
        interior = cv2.erode(
            roi, np.ones((7, 7), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0
        )
        if len(_ROI_CACHE) >= 8:
            _ROI_CACHE.clear()
        cached = _ROI_CACHE[key] = (roi, interior)
    return cached


def detect(frame, calibration=None, settings=None):
    s = settings or Settings()
    if s.polarity not in ("dark", "light") or not -1 <= s.threshold <= 255:
        raise ValueError("Invalid threshold configuration.")
    if (
        s.kernel < 1
        or s.kernel % 2 == 0
        or s.min_area <= 0
        or not 0 < s.rectangularity <= 1
        or not 1 <= s.max_objects <= 5
    ):
        raise ValueError("Invalid segmentation configuration.")
    h, w = frame.shape[:2]
    roi, interior = _roi_masks(h, w, calibration)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    threshold = s.threshold
    if threshold < 0:
        samples = gray[roi > 0].reshape(-1, 1) if calibration else gray
        threshold, _ = cv2.threshold(samples, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mode = cv2.THRESH_BINARY_INV if s.polarity == "dark" else cv2.THRESH_BINARY
    _, binary = cv2.threshold(gray, threshold, 255, mode)
    if calibration:
        binary = cv2.bitwise_and(binary, roi)
    kernel = np.ones((s.kernel, s.kernel), np.uint8)
    # Remove isolated foreground pixels, then fill small holes [1, Ch. 5, slides 67–68] [6].
    mask = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    if calibration:
        mask = cv2.bitwise_and(mask, roi)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    areas = [(cv2.contourArea(c), c) for c in contours]
    detections = []
    for _, contour in sorted(
        (a for a in areas if a[0] >= s.min_area), key=lambda a: a[0], reverse=True
    ):
        p = contour.reshape(-1, 2)
        world = (
            calibration.to_world(p)
            if calibration
            else transform(p, [[1, 0, 0], [0, -1, h - 1], [0, 0, 1]])
        )
        try:
            m = measure(world)
        except ValueError:
            continue
        ratio = abs(cv2.contourArea(world)) / (m.length * m.width)
        reason = ""
        if np.any(interior[p[:, 1], p[:, 0]] == 0):
            reason = "touches_roi"
        elif ratio < s.rectangularity:
            reason = "non_rectangular_or_merged"
        box = (
            calibration.to_image(m.box) if calibration else np.c_[m.box[:, 0], h - 1 - m.box[:, 1]]
        )
        detections.append(Detection(contour, m, box, not reason, reason))
    valid = [d for d in detections if d.valid]
    for d in valid[s.max_objects :]:
        d.valid, d.reason = False, "object_limit"
    return mask, detections
