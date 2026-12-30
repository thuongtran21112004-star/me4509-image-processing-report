"""One unique directory per session; empty CSV values mean unavailable measurements."""

import csv
import json
import platform
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .pipeline import FIELDS


def save_image(path, image):
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise OSError("PNG encoding failed.")
    encoded.tofile(str(path))


class Recorder:
    def __init__(self, parent, source, fps, pipeline, video=False):
        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        self.directory = Path(parent) / self.run_id
        self.directory.mkdir(parents=True, exist_ok=False)
        self.file = (self.directory / "measurements.csv").open(
            "w", newline="", encoding="utf-8-sig"
        )
        self.writer = csv.DictWriter(self.file, FIELDS)
        self.writer.writeheader()
        self.video_requested, self.video, self.fps = video, None, fps
        self.frames, self.times = 0, []
        self.metadata = dict(
            run_id=self.run_id,
            source=source,
            export_fps=fps,
            video_timing="constant FPS; CSV timestamps are authoritative",
            started_utc=datetime.now(timezone.utc).isoformat(),
            python=platform.python_version(),
            opencv=cv2.__version__,
            numpy=np.__version__,
            settings=asdict(pipeline.settings),
            features=asdict(pipeline.features),
            synthetic=pipeline.synthetic,
            calibration=pipeline.calibration.as_dict() if pipeline.calibration else None,
            note="Synthetic inputs do not validate real-camera accuracy.",
        )
        self._metadata()

    def _metadata(self):
        (self.directory / "metadata.json").write_text(
            json.dumps(self.metadata, indent=2), encoding="utf-8"
        )

    def write(self, result):
        frame = result["image"]
        if self.video_requested and self.video is None:
            size = (frame.shape[1], frame.shape[0])
            self.video = cv2.VideoWriter(
                str(self.directory / "overlay.avi"), cv2.VideoWriter_fourcc(*"MJPG"), self.fps, size
            )
            if not self.video.isOpened():
                raise OSError("Cannot create MJPG AVI. Disable video export and retry.")
        if self.video is not None:
            self.video.write(frame)
        for row in result["rows"]:
            self.writer.writerow({**row, "run_id": self.run_id})
        self.file.flush()
        self.frames += 1
        self.times.append(result["processing_s"])
        if self.frames == 1:
            save_image(self.directory / "first_frame.png", frame)
            save_image(self.directory / "first_mask.png", result["mask"])
            self.metadata["image_size"] = [frame.shape[1], frame.shape[0]]

    def close(self):
        if self.file.closed:
            return
        self.file.close()
        if self.video is not None:
            self.video.release()
        self.metadata.update(
            frames=self.frames,
            ended_utc=datetime.now(timezone.utc).isoformat(),
            mean_processing_ms=float(np.mean(self.times) * 1000) if self.times else None,
        )
        self._metadata()
