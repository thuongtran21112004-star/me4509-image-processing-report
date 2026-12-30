"""PlanarVision entry point. Run without arguments for the desktop interface."""

import argparse
from pathlib import Path

from src.calibration import Calibration
from src.capture import Source
from src.demo import profile
from src.export import Recorder, save_image
from src.features import Features
from src.pipeline import Pipeline
from src.segmentation import Settings

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(
        description="PlanarVision: planar object measurement and tracking"
    )
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--no-tracking", action="store_true", help="Disable IDs and trajectories")
    parser.add_argument(
        "--orientation", action="store_true", help="Enable the independent angle feature"
    )
    parser.add_argument(
        "--dimensions", action="store_true", help="Enable the independent length/width feature"
    )
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--demo", action="store_true")
    inputs.add_argument("--video")
    inputs.add_argument("--image")
    inputs.add_argument("--camera", type=int)
    parser.add_argument("--profile", help="Calibration JSON matching source and resolution")
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--output", default=str(ROOT / "results"))
    parser.add_argument("--record-video", action="store_true")
    parser.add_argument("--light", action="store_true", help="Light objects on dark background")
    parser.add_argument("--threshold", type=int, default=-1, help="-1=Otsu; otherwise 0..255")
    parser.add_argument("--min-area", type=float, default=400)
    args = parser.parse_args()
    if not args.headless:
        from src.gui import launch

        launch(ROOT, args)
        return
    if args.frames <= 0:
        parser.error("--frames must be positive")
    kind, value = (
        ("video", args.video)
        if args.video
        else (
            ("image", args.image)
            if args.image
            else (("camera", args.camera) if args.camera is not None else ("demo", None))
        )
    )
    features = Features(not args.no_tracking, args.orientation, args.dimensions)
    calibration = (
        Calibration.load(args.profile)
        if args.profile
        else (
            profile() if kind == "demo" and (features.orientation or features.dimensions) else None
        )
    )
    if kind != "demo" and calibration and calibration.synthetic:
        parser.error("Synthetic profiles cannot calibrate a real source.")
    source, recorder = None, None
    try:
        source = Source(kind, value)
        pipeline = Pipeline(
            calibration,
            Settings(
                polarity="light" if args.light else "dark",
                threshold=args.threshold,
                min_area=args.min_area,
            ),
            features=features,
            synthetic=kind == "demo",
        )
        result = None
        for _ in range(args.frames):
            item = source.read()
            if item is None:
                break
            index, timestamp, frame = item
            result = pipeline.process(frame, index, timestamp)
            if recorder is None:
                recorder = Recorder(
                    args.output,
                    dict(kind=kind, value=value),
                    source.fps,
                    pipeline,
                    args.record_video,
                )
            recorder.write(result)
        if result is None:
            raise ValueError("Source contains no readable frames.")
        save_image(recorder.directory / "last_frame.png", result["image"])
        print(f"Processed {recorder.frames} frames. Results: {recorder.directory}")
    finally:
        if source:
            source.close()
        if recorder:
            recorder.close()


if __name__ == "__main__":
    main()
