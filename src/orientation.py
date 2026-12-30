"""Orientation feature: an undirected long axis, independent of tracking and size output."""

import numpy as np


def axis_angle(box, minimum_aspect=1.1):
    box = np.asarray(box, dtype=float).reshape(4, 2)
    edges = np.roll(box, -1, axis=0) - box
    lengths = np.linalg.norm(edges, axis=1)
    i = int(np.argmax(lengths))
    if min(lengths) <= 1e-6 or max(lengths) / min(lengths) < minimum_aspect:
        return None
    return float(np.degrees(np.arctan2(edges[i, 1], edges[i, 0])) % 180)


def smooth_axis(previous, current, alpha=0.35):
    if current is None or previous is None:
        return current
    a, b = np.deg2rad([previous * 2, current * 2])
    x = (1 - alpha) * np.cos(a) + alpha * np.cos(b)
    y = (1 - alpha) * np.sin(a) + alpha * np.sin(b)
    if np.hypot(x, y) < 1e-6:
        return None
    return float(np.rad2deg(np.arctan2(y, x)) / 2 % 180)


class OrientationEstimator:
    def __init__(self):
        self.history = {}

    def update(self, box, track_id=None):
        raw = axis_angle(box)
        if track_id is None:
            return raw, raw
        smoothed = smooth_axis(self.history.get(track_id), raw)
        self.history[track_id] = smoothed
        return raw, smoothed

    def retain(self, active_ids):
        self.history = {key: value for key, value in self.history.items() if key in active_ids}
