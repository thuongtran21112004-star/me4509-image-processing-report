"""Read a camera or file and save one CSV row per object and frame (report §5.5)."""

import csv
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import cv2

from .calibration import Calibration
from .capture import Source
from .export import save_image
from .me_calib import validate_profile, write_json
from .me_demo import demo_profile, scene
from .me_pipeline import FIELDS, Session


def new_folder(parent, tag):
    folder = Path(parent) / (
        tag + datetime.now().strftime("_%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:5]
    )
    folder.mkdir(parents=True)
    return folder


def save_set(path, result):
    path.mkdir(parents=True, exist_ok=True)
    for key in ("raw", "clean", "mask", "image"):
        save_image(path / (key + ".png"), result[key])
    with (path / "objects.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(result["rows"])


class Recording:
    def __init__(self, parent, session, source, size, fps=30, video=False):
        self.folder = new_folder(parent, "ME4509")
        self.movie = None
        self.frames = 0
        self.metadata = dict(
            source=str(source),
            frame_size=list(size),
            fps=fps,
            tracking=session.tracking,
            segmentation=asdict(session.settings),
            calibration=session.cal.as_dict() if session.cal else None,
            units=session.unit,
            area_unit=session.unit + "^2",
            synthetic=bool(session.cal and session.cal.synthetic),
            thickness_mm=session.thickness,
            side_wall_removed=session.eye is not None,
        )
        write_json(self.folder / "metadata.json", self.metadata)
        if video:
            self.movie = cv2.VideoWriter(
                str(self.folder / "overlay.avi"), cv2.VideoWriter_fourcc(*"MJPG"), fps, size
            )
            if not self.movie.isOpened():
                self.movie.release()
                raise OSError("Không tạo được AVI. Thử ghi CSV riêng.")
        self.file = (self.folder / "measurements.csv").open("w", newline="", encoding="utf-8-sig")
        self.writer = csv.DictWriter(self.file, FIELDS)
        self.writer.writeheader()

    def write(self, result):
        if not self.frames:
            save_set(self.folder / "first", result)
        if self.movie:
            self.movie.write(result["image"])
        self.writer.writerows(result["rows"])
        self.file.flush()
        self.frames += 1

    def close(self):
        if self.movie:
            self.movie.release()
        self.file.close()
        write_json(self.folder / "metadata.json", dict(self.metadata, frames=self.frames))


def open_camera(index, backend, size):
    api = {"Auto": cv2.CAP_ANY, "DirectShow": cv2.CAP_DSHOW, "MSMF": cv2.CAP_MSMF}[backend]
    cap = cv2.VideoCapture(index, api)
    try:
        if not cap.isOpened():
            raise ValueError(
                f"Không mở được camera {index}. Kiểm tra iVCam, chỉ số hoặc thử DirectShow."
            )
        if size != "Auto":
            w, h = map(int, size.split("x"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        return cap
    except Exception:
        cap.release()
        raise


def file_source(path):
    kind = (
        "image"
        if Path(path).suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif")
        else "video"
    )
    return Source(kind, path)


def run_offline(project, frames, path=None, profile=None, thickness=15.0):
    cal = Calibration.load(profile) if profile else (demo_profile() if path is None else None)
    source = file_source(path) if path else None
    session = Session(cal, thickness=thickness)
    record = None
    try:
        for i in range(frames):
            if source:
                item = source.read()
                if item is None:
                    break
                _, t, raw = item
                if cal:
                    validate_profile(cal, raw.shape[1::-1])
            else:
                t, raw = i / 30, scene(cal, i)
            result = session.process(raw, i, t)
            if record is None:
                record = Recording(
                    project / "results",
                    session,
                    path or "synthetic",
                    raw.shape[1::-1],
                    source.fps if source else 30,
                    video=not source or source.kind == "video",
                )
            record.write(result)
        if record is None:
            raise ValueError("Không có khung hình để xử lý.")
        save_set(record.folder / "last", result)
        return record.folder
    finally:
        if source:
            source.close()
        if record:
            record.close()
