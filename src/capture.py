"""Frame sources use media time for files and monotonic time for cameras."""

import time
from pathlib import Path

import cv2
import numpy as np

from .demo import scene


class Source:
    def __init__(self, kind="demo", value=None):
        self.kind, self.index, self.cap = kind, 0, None
        self.started = time.perf_counter()
        self.last_timestamp = -1.0
        self.still = None
        self.fps = 30.0
        if kind == "image":
            self.still = cv2.imdecode(np.fromfile(str(value), np.uint8), cv2.IMREAD_COLOR)
            if self.still is None:
                raise ValueError("Cannot decode image.")
        elif kind in ("camera", "video"):
            self.cap = cv2.VideoCapture(int(value or 0) if kind == "camera" else str(Path(value)))
            if not self.cap.isOpened():
                self.close()
                raise ValueError(f"Cannot open {kind}: {value}")
            reported = self.cap.get(cv2.CAP_PROP_FPS)
            self.fps = float(reported) if np.isfinite(reported) and 1 <= reported <= 240 else 30.0
        elif kind != "demo":
            raise ValueError("Unknown source type.")

    def read(self):
        if self.kind == "demo":
            frame, _ = scene(self.index, self.fps)
        elif self.kind == "image":
            if self.index:
                return None
            frame = self.still.copy()
        else:
            ok, frame = self.cap.read()
            if not ok:
                if self.kind == "camera":
                    raise RuntimeError("Camera stopped returning frames.")
                return None
        timestamp = self.index / self.fps
        if self.kind == "camera":
            timestamp = time.perf_counter() - self.started
        elif self.kind == "video":
            reported = self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if np.isfinite(reported) and reported > self.last_timestamp:
                timestamp = reported
        if timestamp <= self.last_timestamp:
            timestamp = self.last_timestamp + (1e-6 if self.kind == "camera" else 1 / self.fps)
        self.last_timestamp = timestamp
        index = self.index
        self.index += 1
        return index, timestamp, frame

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None
