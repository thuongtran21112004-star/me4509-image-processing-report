"""Tracking, geometry and annotations for one measurement stream."""

import time
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .me_calib import camera_eye
from .me_shapes import NAMES, segment
from .segmentation import Settings
from .tracking import Tracker

METRICS = ["length", "width", "a", "b", "c", "h", "diameter", "radius", "area", "perimeter"]
FIELDS = [
    "frame",
    "time_s",
    "id",
    "label",
    "status",
    "confirmed",
    "unit",
    "x",
    "y",
    "angle_deg",
    *METRICS,
    "reason",
    "calibration_id",
    "synthetic",
]
COLORS = {"CN": (230, 118, 26), "TG": (76, 111, 218), "TR": (188, 88, 150)}


def dimensions(row):
    if row["status"] not in ("measured", "pixel"):
        return ""
    if row["label"] == "TR":
        return "D %.2f  R %.2f" % (row["diameter"], row["radius"])
    if row["label"] == "TG":
        return "%.1f / %.1f / %.1f  h %.1f" % tuple(row[k] for k in ("a", "b", "c", "h"))
    return "%.2f x %.2f" % (row["length"], row["width"])


@lru_cache(maxsize=12)
def font_for(size, bold):
    for name in (
        ("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def draw_labels(image, labels, occupied):
    """Place two-line labels outside object bounds, even near the frame edge."""
    h, w = image.shape[:2]
    size = min(21, max(12, round(w / 67)))
    font, bold = font_for(size, False), font_for(size, True)
    for row, bounds, color in labels:
        x, y, sw, sh = bounds
        name = NAMES.get(row["label"], "Khác")
        title = (f"#{row['id']}  " if row["id"] != "" else "") + name
        if row["status"] == "invalid":
            detail = {"touches_roi": "Chạm biên", "other": "Ngoài 3 hình", "limit": "Quá số vật"}[
                row["reason"]
            ]
        else:
            title += "   G (%.1f, %.1f) %s" % (row["x"], row["y"], row["unit"])
            if row["status"] == "predicted":
                detail = "Vị trí dự đoán"
            else:
                detail = dimensions(row) + " " + row["unit"]
                if row["angle_deg"] != "":
                    detail += "   %+.1f°" % row["angle_deg"]
                else:
                    detail += "   Góc N/A"
        tw = min(w, int(max(bold.getlength(title), font.getlength(detail))) + 26)
        th = min(h, 2 * size + 22)
        cx, cy = x + sw // 2, y + sh // 2
        choices = [
            (cx - tw // 2, y - th - 8),
            (cx - tw // 2, y + sh + 8),
            (x + sw + 8, cy - th // 2),
            (x - tw - 8, cy - th // 2),
            (x + sw - tw, y - th - 8),
            (x, y - th - 8),
            (x + sw - tw, y + sh + 8),
            (x, y + sh + 8),
            (cx - tw // 2, 3),
            (cx - tw // 2, h - th - 3),
        ]

        def cost(pos):
            x0, y0 = pos
            return sum(
                max(0, min(x0 + tw, right) - max(x0, left))
                * max(0, min(y0 + th, bottom) - max(y0, top))
                for left, top, right, bottom in occupied
            )

        options = [(min(w - tw, max(0, left)), min(h - th, max(0, top))) for left, top in choices]
        left, top = min(options, key=cost)
        occupied.append((left, top, left + tw, top + th))
        plate = Image.new("RGB", (tw, th), (17, 43, 62))
        pen = ImageDraw.Draw(plate)
        pen.rectangle((0, 0, 4, th), fill=color[::-1])
        pen.text((12, 3), title, font=bold, fill=(255, 255, 255))
        pen.text((12, size + 10), detail, font=font, fill=(202, 239, 239))
        image[top : top + th, left : left + tw] = np.asarray(plate)[:, :, ::-1]


class Session:
    def __init__(
        self, cal=None, settings=None, tracking=True, gate=None, missing=0.65, thickness=15.0
    ):
        self.cal = cal
        self.settings = settings or Settings(min_area=280)
        self.tracking = tracking
        self.thickness = float(thickness)
        self.eye = camera_eye(cal, self.thickness)
        self.unit = "mm" if cal else "px"
        # Match observations within each shape class to prevent ID swaps across classes.
        self.trackers = {key: Tracker(gate or (75 if cal else 160), missing) for key in NAMES}
        self.ids = {}
        self.size = None
        self.stamp = -1

    def project(self, points):
        pts = np.asarray(points).reshape(-1, 2)
        if self.cal:
            pts = self.cal.to_image(pts)
        else:
            pts = np.c_[pts[:, 0], self.size[1] - 1 - pts[:, 1]]
        return np.rint(pts).astype(np.int32)

    def subjects(self, found, stamp):
        if not self.tracking:
            for d in found:
                yield "", d, None, False
            return
        for label, tracker in self.trackers.items():
            current = [d for d in found if d.measurement.label == label]
            for tr in tracker.update(current, stamp):
                uid = self.ids.setdefault((label, tr.track_id), len(self.ids) + 1)
                yield uid, tr.detection, tr, tr.last_seen != stamp

    def process(self, frame, index, stamp):
        start = time.perf_counter()
        size = frame.shape[1::-1]
        if self.size and self.size != size:
            raise ValueError("Luồng đã đổi độ phân giải. Mở lại và hiệu chuẩn đúng kích thước.")
        if stamp <= self.stamp or not np.isfinite(stamp):
            raise ValueError("Thời gian khung hình không tăng.")
        self.size, self.stamp = size, stamp
        clean = self.cal.undistort(frame) if self.cal else frame
        mask, found, rejected = segment(clean, self.cal, self.settings, self.eye)
        image = clean.copy()
        if self.cal:
            cv2.polylines(
                image, [np.rint(self.cal.points).astype(np.int32)], True, (90, 166, 105), 1
            )
        rows, labels, occupied = [], [], []

        def record(status, label="", uid=""):
            row = dict.fromkeys(FIELDS, "")
            row.update(
                frame=index,
                time_s=round(stamp, 6),
                id=uid,
                label=label,
                status=status,
                unit=self.unit,
                calibration_id=self.cal.calibration_id if self.cal else "",
                synthetic=bool(self.cal and self.cal.synthetic),
            )
            rows.append(row)
            return row

        for uid, detection, tr, lost in self.subjects(found, stamp):
            m = detection.measurement
            row = record(
                "predicted" if lost else ("measured" if self.cal else "pixel"), m.label, uid
            )
            center = (
                tr.state[:2] if lost else m.center
            )  # Predicted rows carry a position only (Table 4).
            xy = tuple(self.project([center])[0])
            row.update(
                x=round(float(center[0]), 3),
                y=round(float(center[1]), 3),
                confirmed=tr.confirmed if tr else "",
            )
            color = COLORS[m.label] if not lost else (0, 150, 225)
            if tr and len(tr.trail) > 1:
                cv2.polylines(image, [self.project(tr.trail)], False, color, 2, cv2.LINE_AA)
            if lost:
                bounds = (xy[0] - 6, xy[1] - 6, 12, 12)
            else:
                if self.eye:
                    cv2.drawContours(
                        image, [detection.contour], -1, (150, 150, 150), 1, cv2.LINE_AA
                    )
                cv2.polylines(image, [self.project(m.outline)], True, (60, 175, 35), 2, cv2.LINE_AA)
                row.update({k: round(float(v), 4) for k, v in m.fields.items()})
                bounds = cv2.boundingRect(detection.contour)
                r = 0.46 * m.length
                for axis in np.eye(2):
                    for f in np.linspace(-1, 0.8, 7):
                        a, b = self.project([center + axis * r * f, center + axis * r * (f + 0.16)])
                        cv2.line(image, tuple(a), tuple(b), (160, 160, 150), 1, cv2.LINE_AA)
                if m.angle is not None:
                    row["angle_deg"] = round(m.angle, 3)
                    angles = np.radians(np.linspace(0, m.angle, 24))
                    vectors = np.c_[np.cos(angles), np.sin(angles)] * r
                    cv2.polylines(
                        image,
                        [self.project(center + vectors * 0.55)],
                        False,
                        (15, 178, 240),
                        2,
                        cv2.LINE_AA,
                    )
                    tip = self.project([center + vectors[-1]])[0]
                else:
                    tip = self.project([center + [m.fields["radius"], 0]])[0]
                cv2.arrowedLine(
                    image, xy, tuple(tip), (25, 65, 235), 2, cv2.LINE_AA, tipLength=0.18
                )
            cv2.circle(image, xy, 4, (10, 30, 245) if not lost else color, -1)
            labels.append((row, bounds, color))
            x, y, w, h = bounds
            occupied.append((x - 2, y - 2, x + w + 2, y + h + 2))
        for contour, reason in rejected:
            record("invalid", "Khác")["reason"] = reason
            cv2.drawContours(image, [contour], -1, (40, 70, 200), 1)
            x, y, w, h = cv2.boundingRect(contour)
            occupied.append((x - 2, y - 2, x + w + 2, y + h + 2))
            labels.append((rows[-1], (x, y, w, h), (40, 70, 200)))
        if not rows:
            record("empty")
        draw_labels(image, labels, occupied)
        if self.cal and self.cal.synthetic:
            cv2.putText(
                image, "ME4509   /   SYNTHETIC DEMO", (18, 27), 0, 0.6, (95, 65, 32), 1, cv2.LINE_AA
            )
        return dict(
            raw=frame,
            clean=clean,
            mask=mask,
            image=image,
            rows=rows,
            processing_s=time.perf_counter() - start,
        )
