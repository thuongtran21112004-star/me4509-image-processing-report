"""Optional Tk smoke test for a desktop session. Never opens a physical camera."""

import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


class FakePhone:
    def __init__(self, frame):
        self.frame = frame
        self.released = False

    def get(self, prop):
        return 24

    def read(self):
        time.sleep(0.04)
        return True, self.frame.copy()

    def release(self):
        self.released = True


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "tests"))
    from test_me4509 import make_board, synthetic_views, wide_board

    from src.calibration import Calibration
    from src.me_calib import camera_eye, validate_profile
    from src.me_demo import scene
    from src.me_station import Station

    root = tk.Tk()
    root.withdraw()
    phone = FakePhone(make_board())

    def wait_for(condition):
        deadline = time.monotonic() + 25
        while not condition():
            root.update()
            time.sleep(0.01)
            if time.monotonic() > deadline:
                raise AssertionError(app.msg.get())

    with (
        tempfile.TemporaryDirectory() as folder,
        patch("src.me_station.open_camera", return_value=phone),
        patch("src.me_station.messagebox.askyesno", return_value=True),
    ):
        app = Station(root, Path(folder))
        try:
            app.start("camera")
            wait_for(lambda: app.result is not None)
            app.check_board()
            assert app.board.get() == "10 × 7" and not app.views
            app.grab()
            assert len(app.views) == 1
            app.views = synthetic_views()
            app.solve()
            assert app.lens["rms_px"] < 0.05
            app.apply_lens(
                dict(
                    image_size=[1000, 720],
                    camera_matrix=[[950, 0, 500], [0, 950, 360], [0, 0, 1]],
                    distortion=[0.0, 0.0, 0.0, 0.0, 0.0],
                )
            )
            app.auto_plane()
            profile = next((Path(folder) / "calibration").glob("plane_*/profile.json"))
            c = validate_profile(Calibration.load(profile), (1000, 720), "0/Auto")
            assert np.isclose(c.width_mm, 300)
            app.clear_profile()
            with patch("src.me_station.filedialog.askopenfilename", return_value=str(profile)):
                app.load_profile()
            assert app.cal.calibration_id == c.calibration_id
            for cx, cy in [(500, 360), (230, 190), (770, 190), (230, 530), (770, 530)]:
                app.begin("check")
                ox, oy, sx, sy = app.display
                for x in (cx - 150, cx + 150):
                    app.click(type("Event", (), dict(x=ox + sx * x, y=oy + sy * cy))())
            assert len(app.checks) == 5
            assert app.session.eye is not None
            phone.frame = scene(c, 0, eye=camera_eye(c, 15))
            wait_for(
                lambda: (
                    len(app.result["rows"]) == 3
                    and all(r["status"] == "measured" for r in app.result["rows"])
                )
            )
            app.toggle_record()
            wait_for(lambda: app.recorder.frames >= 5)
            app.finish_record()
            app.snapshot()
            app.new_trials()
            with patch("src.me_station.simpledialog.askstring", return_value=""):
                app.capture_trial()
            assert (app.trial_file.parent / "CN-P1-1" / "objects.csv").exists()
            phone.frame = wide_board()
            app.start_calibration(2)
            wait_for(lambda: app.result is not None and app.size == (640, 480))
            assert app.tabs.index("current") == 1
            assert app.identity == "2/DirectShow" and app.res.get() == "640x480"
            assert app.board.get() == "11 × 8" and not app.views
            # Force the smaller choice to exercise auto-detection of the complete board.
            app.board.set("10 × 7")
            app.check_board()
            assert app.board.get() == "11 × 8" and not app.views and app.view_folder is None
            assert "70" in app.msg.get() and "70" in app.plane_button.cget("text")
            app.pitch.set("19,5")
            app.grab()
            assert len(app.views[0]) == 70 and app.board_box.instate(["disabled"])
            app.auto_plane()
            assert app.cal.width_mm == 300 and app.cal.camera_matrix is None
            app.reset_views()
            assert app.board_box.instate(["readonly"]) and not app.pitch_entry.instate(["disabled"])
            print(
                "PASS: camera fixture, board capture, lens fit, H, reload, 5 scale checks, tracking, CSV, snapshot, trial"
            )
        finally:
            app.close()
        assert phone.released


if __name__ == "__main__":
    main()
