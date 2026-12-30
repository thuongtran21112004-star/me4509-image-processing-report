"""Estimate lens intrinsics from chessboard photos, with per-view reprojection errors."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np


def main():
    p = argparse.ArgumentParser(description="Calibrate camera using chessboard INNER corners")
    p.add_argument("--images", required=True, help="Folder containing chessboard photos")
    p.add_argument("--cols", type=int, required=True, help="Inner corners across")
    p.add_argument("--rows", type=int, required=True, help="Inner corners down")
    p.add_argument("--square-mm", type=float, required=True)
    p.add_argument("--output", default="calibration/intrinsics.json")
    args = p.parse_args()
    if min(args.cols, args.rows) < 3 or not np.isfinite(args.square_mm) or args.square_mm <= 0:
        p.error("Use >=3 inner corners in each direction and positive square size.")
    world = np.zeros((args.cols * args.rows, 3), np.float32)
    world[:, :2] = np.mgrid[0 : args.cols, 0 : args.rows].T.reshape(-1, 2) * args.square_mm
    obj, img, names, rejected, size = [], [], [], [], None
    for path in sorted(Path(args.images).iterdir()):
        if path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"):
            continue
        image = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_GRAYSCALE)
        if image is None:
            rejected.append(dict(file=str(path), reason="unreadable"))
            continue
        current_size = (image.shape[1], image.shape[0])
        if size is not None and size != current_size:
            p.error("All calibration photos must have identical resolution.")
        size = current_size
        ok, corners = cv2.findChessboardCorners(image, (args.cols, args.rows))
        if not ok:
            rejected.append(dict(file=str(path), reason="corners_not_found"))
            continue
        corners = cv2.cornerSubPix(
            image,
            corners,
            (11, 11),
            (-1, -1),
            (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001),
        )
        obj.append(world.copy())
        img.append(corners)
        names.append(str(path))
    if len(obj) < 10:
        p.error(f"Only {len(obj)} usable images. Supply at least 10; recommend 15–25 varied views.")
    rms, k, dist, rvecs, tvecs = cv2.calibrateCamera(obj, img, size, None, None)
    errors = []
    for name, wp, ip, r, t in zip(names, obj, img, rvecs, tvecs):
        projected, _ = cv2.projectPoints(wp, r, t, k, dist)
        errors.append(
            dict(file=name, rms_px=float(np.sqrt(np.mean(np.sum((ip - projected) ** 2, axis=2)))))
        )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        p.error("Output exists. Choose a new output filename to preserve prior calibration.")
    output.write_text(
        json.dumps(
            dict(
                schema_version=1,
                created_utc=datetime.now(timezone.utc).isoformat(),
                image_size=list(size),
                camera_matrix=k.tolist(),
                distortion=dist.tolist(),
                rms_px=float(rms),
                views=errors,
                rejected=rejected,
                board=dict(cols=args.cols, rows=args.rows, square_mm=args.square_mm),
                warning="Reprojection error is not physical measurement accuracy; validate independently.",
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved {output}; {len(obj)} views; reprojection RMS={rms:.4f} px")


if __name__ == "__main__":
    main()
