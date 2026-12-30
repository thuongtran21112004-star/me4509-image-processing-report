"""Shared detection followed by independently enabled tracking, orientation and dimensions."""

import time
from dataclasses import asdict

import cv2
import numpy as np

from .dimensions import dimension_fields
from .features import Features
from .orientation import OrientationEstimator
from .segmentation import Settings, detect
from .tracking import Tracker

FIELDS = [
    "run_id",
    "frame_idx",
    "timestamp_s",
    "track_id",
    "status",
    "confirmed",
    "x_mm",
    "y_mm",
    "length_mm",
    "width_mm",
    "x_px",
    "y_px",
    "length_px",
    "width_px",
    "axis_angle_deg",
    "smoothed_angle_deg",
    "invalid_reason",
    "calibration_id",
    "synthetic",
]


class Pipeline:
    def __init__(self, calibration=None, settings=None, features=None, synthetic=False):
        self.calibration = calibration
        self.settings = settings or Settings()
        self.features = features or Features()
        self.synthetic = synthetic or bool(calibration and calibration.synthetic)
        self.tracker = Tracker(gate=65 if calibration else 120) if self.features.tracking else None
        self.orientation = OrientationEstimator() if self.features.orientation else None
        self.image_size = None
        self.timestamp = None

    def process(self, frame, index, timestamp):
        start = time.perf_counter()
        if not np.isfinite(timestamp) or (
            self.timestamp is not None and timestamp <= self.timestamp
        ):
            raise ValueError("Frame timestamps must be finite and strictly increasing.")
        self.timestamp = timestamp
        size = (frame.shape[1], frame.shape[0])
        if self.image_size is not None and self.image_size != size:
            raise ValueError("Source resolution changed. Restart and recalibrate.")
        self.image_size = size
        c, features = self.calibration, self.features
        clean = c.undistort(frame) if c else frame
        view = clean.copy()
        mask, detections = detect(view, c, self.settings)
        valid = [d for d in detections if d.valid]
        if self.tracker:
            tracks = self.tracker.update(valid, timestamp)
            subjects = [(t, t.detection, t.last_seen == timestamp) for t in tracks]
            if self.orientation:
                self.orientation.retain({t.track_id for t in tracks})
        else:
            subjects = [(None, d, True) for d in valid]
        rows = []

        def record(track_id="", status="", confirmed="", reason=""):
            r = dict.fromkeys(FIELDS, "")
            r.update(
                frame_idx=index,
                timestamp_s=round(timestamp, 6),
                track_id=track_id,
                status=status,
                confirmed=confirmed,
                invalid_reason=reason,
                calibration_id=c.calibration_id if c else "",
                synthetic=self.synthetic,
            )
            return r

        def image_points(points):
            p = np.asarray(points).reshape(-1, 2)
            return c.to_image(p) if c else np.c_[p[:, 0], frame.shape[0] - 1 - p[:, 1]]

        for t, d, measured in subjects:
            if not measured:
                status = "predicted"
            elif features.orientation or features.dimensions:
                status = "measured" if c else "uncalibrated"
            else:
                status = "tracked" if t else "detected"
            r = record(t.track_id if t else "", status, t.confirmed if t else "")
            unit = "mm" if c else "px"
            m = d.measurement
            center = m.center if measured else t.state[:2]
            r["x_" + unit], r["y_" + unit] = [round(float(v), 3) for v in center]
            center_px = np.rint(image_points([center])[0]).astype(int)
            color = (90, 210, 65) if measured else (0, 180, 255)
            parts = [f"ID {t.track_id}" if t else "Object"]
            if measured:
                cv2.polylines(view, [np.rint(d.image_box).astype(np.int32)], True, color, 2)
                if features.dimensions:
                    r.update(dimension_fields(m.box, unit))
                    parts.append(f"{m.length:.1f} x {m.width:.1f} {unit}")
                if self.orientation:
                    angle, smoothed = self.orientation.update(m.box, t.track_id if t else None)
                    r["axis_angle_deg"] = "" if angle is None else round(angle, 3)
                    r["smoothed_angle_deg"] = "" if smoothed is None else round(smoothed, 3)
                    parts.append("axis undefined" if angle is None else f"{angle:.1f} deg")
                    if angle is not None:
                        axis = (
                            np.array([np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))])
                            * m.length
                            * 0.4
                        )
                        endpoints = np.rint(image_points([center - axis, center + axis])).astype(
                            int
                        )
                        cv2.line(view, tuple(endpoints[0]), tuple(endpoints[1]), (255, 150, 40), 2)
                if not features.dimensions and not features.orientation:
                    parts.append(f"({center[0]:.0f}, {center[1]:.0f}) {unit}")
            else:
                parts.append("predicted")
            if t and not t.confirmed:
                parts.append("[tentative]")
            if t and len(t.trail) >= 2:
                cv2.polylines(
                    view,
                    [np.rint(image_points(t.trail)).astype(np.int32)],
                    False,
                    (255, 160, 30),
                    1,
                )
            cv2.circle(view, tuple(center_px), 4, color, -1)
            label = " | ".join(parts)
            text_at = (
                int(np.clip(center_px[0] - 80, 5, max(5, size[0] - 300))),
                int(np.clip(center_px[1] - 30, 65, size[1] - 10)),
            )
            (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(
                view,
                (text_at[0] - 3, text_at[1] - th - 4),
                (text_at[0] + tw + 3, text_at[1] + baseline + 3),
                (250, 250, 250),
                -1,
            )
            cv2.putText(
                view, label, text_at, cv2.FONT_HERSHEY_SIMPLEX, 0.45, (25, 25, 25), 1, cv2.LINE_AA
            )
            rows.append(r)
        for d in detections:
            if not d.valid:
                cv2.drawContours(view, [d.contour], -1, (30, 30, 240), 2)
                at = tuple(d.contour[0, 0].astype(int))
                cv2.putText(view, d.reason, at, cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 200), 1)
                rows.append(record(status="invalid", reason=d.reason))
        if not rows:
            rows.append(record(status="empty"))
        if c:
            cv2.polylines(view, [np.rint(c.points).astype(np.int32)], True, (200, 120, 0), 1)
        mode = ("SYNTHETIC DEMO | " if self.synthetic else "") + (
            " + ".join(features.names()).upper() or "DETECTION"
        )
        mode += " | " + ("mm" if c else "px")
        elapsed = time.perf_counter() - start
        cv2.rectangle(view, (0, 0), (size[0], 50), (30, 35, 40), -1)
        cv2.putText(
            view, mode, (12, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 230, 250), 1, cv2.LINE_AA
        )
        cv2.putText(
            view,
            f"Frame {index} | t={timestamp:.2f}s | processing {elapsed * 1000:.1f} ms",
            (12, 42),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (230, 230, 230),
            1,
        )
        return dict(
            image=view,
            clean=clean,
            mask=mask,
            rows=rows,
            processing_s=elapsed,
            features=asdict(features),
        )
