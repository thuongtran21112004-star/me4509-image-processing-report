"""Repeatable synthetic checks, explicitly separate from physical-camera validation."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np

from src.demo import profile, scene
from src.export import Recorder, save_image
from src.features import Features
from src.pipeline import Pipeline


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, default=360)
    parser.add_argument("--output", default=str(Path(__file__).resolve().parents[1] / "results"))
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames must be positive")
    p = Pipeline(profile(), features=Features(True, True, True))
    recorder = Recorder(args.output, {"kind": "synthetic_validation"}, 30, p, video=True)
    errors = {k: [] for k in ["length_mm", "width_mm", "center_mm", "angle_deg"]}
    ids, switches, missing = {}, 0, 0
    try:
        for i in range(args.frames):
            frame, truth = scene(i)
            result = p.process(frame, i, i / 30)
            recorder.write(result)
            measured = [r for r in result["rows"] if r["status"] == "measured"]
            for expected in truth:
                distances = [
                    np.hypot(r["x_mm"] - expected["x"], r["y_mm"] - expected["y"]) for r in measured
                ]
                if not distances or min(distances) > 10:
                    missing += 1
                    continue
                r = measured.pop(int(np.argmin(distances)))
                previous = ids.get(expected["id"], r["track_id"])
                switches += previous != r["track_id"]
                ids[expected["id"]] = r["track_id"]
                errors["length_mm"].append(abs(r["length_mm"] - expected["length"]))
                errors["width_mm"].append(abs(r["width_mm"] - expected["width"]))
                errors["center_mm"].append(min(distances))
                if r["axis_angle_deg"] != "":
                    d = abs(r["axis_angle_deg"] - expected["angle"]) % 180
                    errors["angle_deg"].append(min(d, 180 - d))
            if i in (0, args.frames // 2, args.frames - 1):
                save_image(recorder.directory / f"frame_{i:04d}.png", result["image"])
        report = dict(
            scope="SYNTHETIC ONLY: ideal plane, known dimensions, no lens distortion, two separated rectangles",
            frames=args.frames,
            expected_object_frames=args.frames * 2,
            missing_object_frames=missing,
            id_switches=int(switches),
            errors={
                k: dict(
                    mae=float(np.mean(v)), p95=float(np.percentile(v, 95)), maximum=float(np.max(v))
                )
                if v
                else None
                for k, v in errors.items()
            },
            mean_processing_ms=float(np.mean(recorder.times) * 1000),
            limitations="No camera, real lighting, occlusion, or end-to-end latency validation.",
        )
        (recorder.directory / "validation.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, indent=2))
        print("Evidence:", recorder.directory)
        if (
            missing
            or switches
            or any(
                report["errors"][k]["maximum"] > limit
                for k, limit in [
                    ("length_mm", 2),
                    ("width_mm", 2),
                    ("center_mm", 1),
                    ("angle_deg", 2),
                ]
            )
        ):
            raise SystemExit("Synthetic regression failed.")
    finally:
        recorder.close()


if __name__ == "__main__":
    main()
