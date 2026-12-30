"""Default milestone: tracking without calibration, orientation or dimension outputs."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np

from src.demo import profile, scene
from src.export import Recorder, save_image
from src.pipeline import Pipeline


def main():
    pipeline = Pipeline(synthetic=True)
    recorder = Recorder(
        Path(__file__).resolve().parents[1] / "results",
        {"kind": "tracking_validation"},
        30,
        pipeline,
        video=True,
    )
    ids, switches, misses, predicted = {}, 0, 0, 0
    truth_projection = profile()  # Evaluator only; the application receives no calibration.
    try:
        for i in range(360):
            frame, truth = scene(i)
            # Short complete occlusion: three frames, less than 0.5 s.
            hidden = 150 <= i < 153
            if hidden:
                frame[:] = 240
            result = pipeline.process(frame, i, i / 30)
            recorder.write(result)
            rows = result["rows"]
            observed = [r for r in rows if r["status"] == "tracked"]
            if hidden:
                predicted += sum(r["status"] == "predicted" for r in rows)
            else:
                for obj in truth:
                    uv = truth_projection.to_image([[obj["x"], obj["y"]]])[0]
                    expected = [uv[0], frame.shape[0] - 1 - uv[1]]
                    distances = [
                        np.hypot(r["x_px"] - expected[0], r["y_px"] - expected[1]) for r in observed
                    ]
                    if not distances or min(distances) > 10:
                        misses += 1
                        continue
                    r = observed.pop(int(np.argmin(distances)))
                    if obj["id"] in ids and ids[obj["id"]] != r["track_id"]:
                        switches += 1
                    ids[obj["id"]] = r["track_id"]
            for row in rows:
                if any(
                    row[k] != ""
                    for k in ("axis_angle_deg", "length_px", "width_px", "length_mm", "width_mm")
                ):
                    raise AssertionError("Disabled feature leaked output")
            if i in (0, 151, 359):
                save_image(recorder.directory / f"tracking_{i:04d}.png", result["image"])
        report = dict(
            scope="SYNTHETIC TRACKING ONLY; no calibration",
            frames=360,
            visible_object_frames=714,
            missing_visible_objects=misses,
            id_switches=switches,
            predicted_object_frames=predicted,
            features=dict(tracking=True, orientation=False, dimensions=False),
            mean_processing_ms=float(np.mean(recorder.times) * 1000),
            limitations="No real-camera validation; two separated objects, three-frame full occlusion. Ground-truth centers projected only by evaluator; matching gate 10 px.",
        )
        (recorder.directory / "tracking_validation.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, indent=2))
        print("Evidence:", recorder.directory)
        if misses or switches or predicted != 6:
            raise SystemExit("Tracking regression failed")
    finally:
        recorder.close()


if __name__ == "__main__":
    main()
