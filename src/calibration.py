"""Profiles bind a plane mapping to an exact image size and intrinsic model."""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path

import cv2
import numpy as np

from .geometry import transform


@dataclass
class Calibration:
    image_size: tuple
    points: np.ndarray
    width_mm: float
    height_mm: float
    matrix: np.ndarray
    camera_matrix: np.ndarray | None = None
    distortion: np.ndarray | None = None
    calibration_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    synthetic: bool = False
    camera_note: str = ""

    @classmethod
    def create(cls, image_size, points, width_mm, height_mm, **kwargs):
        w, h = image_size
        p = np.asarray(points, np.float32)
        if p.shape != (4, 2) or not np.isfinite(p).all():
            raise ValueError("Select exactly four finite points: TL, TR, BR, BL.")
        if (
            w < 2
            or h < 2
            or not np.isfinite([width_mm, height_mm]).all()
            or min(width_mm, height_mm) <= 0
        ):
            raise ValueError("Image size and physical dimensions must be positive.")
        if (
            (p[:, 0] < 0).any()
            or (p[:, 0] >= w).any()
            or (p[:, 1] < 0).any()
            or (p[:, 1] >= h).any()
        ):
            raise ValueError("Reference points must lie inside the image.")
        if not cv2.isContourConvex(p) or cv2.contourArea(p, oriented=True) < 100:
            raise ValueError("Choose a non-degenerate clockwise quadrilateral: TL, TR, BR, BL.")
        # Map image corners to the plane in mm with the origin at the lower left [4].
        target = np.array(
            [[0, height_mm], [width_mm, height_mm], [width_mm, 0], [0, 0]], np.float32
        )
        matrix = cv2.getPerspectiveTransform(p, target)
        if not np.isfinite(matrix).all() or abs(np.linalg.det(matrix)) < 1e-12:
            raise ValueError("Invalid homography.")
        obj = cls(tuple(image_size), p, float(width_mm), float(height_mm), matrix, **kwargs)
        if (obj.camera_matrix is None) != (obj.distortion is None):
            raise ValueError("Intrinsics require both camera matrix and distortion.")
        if obj.camera_matrix is not None:
            obj.camera_matrix = np.asarray(obj.camera_matrix, float)
            obj.distortion = np.asarray(obj.distortion, float)
            if (
                obj.camera_matrix.shape != (3, 3)
                or not np.isfinite(obj.camera_matrix).all()
                or not np.isfinite(obj.distortion).all()
            ):
                raise ValueError("Invalid intrinsic parameters.")
            if obj.distortion.size not in (4, 5, 8, 12, 14):
                raise ValueError("Invalid distortion coefficient count.")
        return obj

    def validate_size(self, image_size):
        if tuple(image_size) != self.image_size:
            raise ValueError(
                f"Calibration size {self.image_size} does not match {tuple(image_size)}. Recalibrate; do not resize."
            )

    @cached_property
    def inverse(self):
        return np.linalg.inv(self.matrix)

    @cached_property
    def _undistort_maps(self):
        # Build the undistortion maps once per camera profile [1, Ch. 8, slide 21] [3].
        return cv2.initUndistortRectifyMap(
            self.camera_matrix,
            self.distortion,
            None,
            self.camera_matrix,
            self.image_size,
            cv2.CV_16SC2,
        )

    def undistort(self, frame):
        """Return the frame without lens distortion. Without intrinsics the input itself is returned."""
        self.validate_size((frame.shape[1], frame.shape[0]))
        if self.camera_matrix is None:
            return frame
        return cv2.remap(
            frame, *self._undistort_maps, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT
        )

    def to_world(self, points):
        return transform(points, self.matrix)

    def to_image(self, points):
        return transform(points, self.inverse)

    def as_dict(self):
        return dict(
            schema_version=1,
            created_utc=datetime.now(timezone.utc).isoformat(),
            image_size=list(self.image_size),
            points=self.points.tolist(),
            width_mm=self.width_mm,
            height_mm=self.height_mm,
            camera_matrix=None if self.camera_matrix is None else self.camera_matrix.tolist(),
            distortion=None if self.distortion is None else self.distortion.tolist(),
            calibration_id=self.calibration_id,
            synthetic=self.synthetic,
            camera_note=self.camera_note,
            coordinate_system="X right, Y up; origin bottom left",
        )

    def save(self, path):
        Path(path).write_text(json.dumps(self.as_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if d.get("schema_version") != 1:
            raise ValueError("Unsupported calibration schema.")
        return cls.create(
            d["image_size"],
            d["points"],
            d["width_mm"],
            d["height_mm"],
            camera_matrix=d.get("camera_matrix"),
            distortion=d.get("distortion"),
            calibration_id=d["calibration_id"],
            synthetic=d.get("synthetic", False),
            camera_note=d.get("camera_note", ""),
        )
