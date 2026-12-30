"""Reproduce Table 8 (report §6.4) from a 360-frame ME4509 demo CSV."""

import argparse
import csv
from math import cos, hypot, isfinite, sin
from pathlib import Path
from statistics import mean


def reference(frame):
    """Return X, Y, size field, size, angle and symmetry period from the scene model."""
    t = frame / 30
    return {
        "CN": (150 + 40 * sin(t), 147 + 16 * cos(t), "length", 50, -30 + 23 * t, 180),
        "TG": (215 + 28 * cos(t), 47, "a", 50, 27 - 27 * t, 120),
        "TR": (80, 51 + 13 * sin(t), "radius", 20, None, None),
    }


def evaluate(rows):
    # Check coverage before calculating errors. Missing detections would bias the mean.
    seen = set()
    ids = {}
    errors = {label: ([], [], []) for label in reference(0)}
    for row in rows:
        frame, label = int(row["frame"]), row["label"]
        if (row["synthetic"], row["status"], row["unit"]) != ("True", "measured", "mm"):
            raise ValueError("Expected measurements in mm from the synthetic demo.")
        if frame not in range(360) or label not in errors or (frame, label) in seen:
            raise ValueError(f"Unexpected or duplicate observation at frame {frame}: {label}")
        seen.add((frame, label))
        uid = row["id"]
        if not uid or ids.setdefault(label, uid) != uid or len(set(ids.values())) != len(ids):
            raise ValueError(f"Missing, reused or changed ID at frame {frame}: {label}")

        x, y, field, size, angle, period = reference(frame)[label]
        centers, sizes, angles = errors[label]
        centers.append(hypot(float(row["x"]) - x, float(row["y"]) - y))
        sizes.append(abs(float(row[field]) - size))
        if period:
            # Use the smallest angle difference allowed by rotational symmetry (§4.2).
            delta = float(row["angle_deg"]) - angle
            angles.append(abs((delta + period / 2) % period - period / 2))
        elif row["angle_deg"]:
            raise ValueError("A circle has no orientation.")

    if len(seen) != 360 * len(errors):
        raise ValueError("Expected 360 frames with three objects in every frame.")
    if not all(isfinite(v) for groups in errors.values() for values in groups for v in values):
        raise ValueError("The CSV contains a non-finite measurement.")
    return ids, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "csv_path", type=Path, help="measurements.csv from me4509.py --demo --frames 360"
    )
    args = parser.parse_args()
    try:
        with args.csv_path.open(encoding="utf-8-sig", newline="") as handle:
            ids, errors = evaluate(csv.DictReader(handle))
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.error(f"Invalid demo CSV: {exc}")

    print("360 frames | 1080 observations | synthetic data")
    print("Shape  ID   Center (mm)   Size (mm)   Angle (deg)")
    for label, (centers, sizes, angles) in errors.items():
        angle = f"{mean(angles):.5f}" if angles else "N/A"
        print(
            f"{label:5} {ids[label]:>3}   {mean(centers):11.5f}   {mean(sizes):9.5f}   {angle:>11}"
        )


if __name__ == "__main__":
    main()
