"""Tests use generated frames and temporary data only."""

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from src import me_trials as trials
from src.calibration import Calibration
from src.me_calib import (
    GRID,
    board_grid,
    camera_eye,
    find_board,
    fit_lens,
    make_plane,
    undistort,
    validate_profile,
)
from src.me_demo import demo_profile, fill, scene
from src.me_pipeline import Session
from src.me_run import run_offline
from src.me_shapes import PERIOD, classify, normalized


def make_board():
    raw = np.full((720, 1000, 3), 242, np.uint8)
    for y in range(7):
        for x in range(10):
            if not (x + y) % 2:
                raw[150 + 60 * y : 210 + 60 * y, 200 + 60 * x : 260 + 60 * x] = 10
    return raw


def wide_board():
    frame = np.full((480, 640, 3), 235, np.uint8)
    frame[:60] = frame[420:] = 0
    for y in range(8):
        for x in range(11):
            if (x + y) % 2:
                frame[120 + 30 * y : 150 + 30 * y, 155 + 30 * x : 185 + 30 * x] = 10
    return frame


def synthetic_views(grid=GRID):
    k = np.array([[930.0, 0, 500.0], [0, 935.0, 360.0], [0.0, 0.0, 1.0]])
    coords = np.c_[grid.astype(float) - grid[-1] / 2, np.zeros(len(grid))]
    result = []
    for i in range(16):
        r = np.array([0.25 * np.sin(i), 0.38 * np.cos(i), 0.18 * np.sin(3 * i)])
        t = np.array([51.0 * np.cos(2 * i), 30.0 * np.sin(2 * i), 365.0 + i * 5])
        pts, _ = cv2.projectPoints(coords, r, t, k, np.array([-0.08, 0.04, 0.0, 0.0, 0.0]))
        result.append(pts.astype(np.float32).reshape(-1, 2))
    return result


SHAPES = {
    "CN": np.array([[-25, -15], [25, -15], [25, 15], [-25, 15.0]]),
    "TG": np.array([[2, 0], [-1, 3**0.5], [-1, -(3**0.5)]]) * 25 / 3**0.5,
    "TR": 20
    * np.c_[
        np.cos(np.linspace(0, 2 * np.pi, 240, endpoint=False)),
        np.sin(np.linspace(0, 2 * np.pi, 240, endpoint=False)),
    ],
}
TRUE = {"CN": 50, "TG": 50, "TR": 20}


def camera_over_plane(height, tilt):
    """1280 x 720 pinhole camera aimed at the centre of a 300 x 200 mm plane."""
    f = 3.2 * height
    k = np.array([[f, 0, 640.0], [0, f, 360.0], [0, 0, 1.0]])
    base = np.diag([1.0, -1.0, -1.0])
    r = cv2.Rodrigues(np.array([*tilt, 0.0]))[0] @ base
    t = np.array([0.0, 0.0, height]) - r @ np.array([150.0, 100.0, 0.0])

    def project(xy, z):
        points = np.c_[np.asarray(xy, float), np.full(len(xy), float(z))]
        return cv2.projectPoints(points, cv2.Rodrigues(r)[0], t, k, None)[0].reshape(-1, 2)

    corners = project([[0, 200], [300, 200], [300, 0], [0, 0]], 0)
    c = Calibration.create((1280, 720), corners, 300, 200, camera_matrix=k, distortion=np.zeros(5))
    return c, project, -r.T @ t


class CalibrationTests(unittest.TestCase):
    def test_70_corners_and_measured_pitch(self):
        pattern = (10, 7)
        frame = wide_board()
        self.assertEqual(find_board(frame, pattern).shape, (70, 2))
        c, _, err = make_plane(frame, None, 300, 200, pattern=pattern, pitch=19.5)
        self.assertLess(err, 0.05)
        np.testing.assert_allclose(
            c.to_world([[319.5, 239.5], [469.5, 239.5], [319.5, 179.5]]),
            [[150, 100], [247.5, 100], [150, 139]],
            atol=0.05,
        )
        views = synthetic_views(board_grid(pattern, 19.5))
        lens = fit_lens(views, (1000, 720), pattern, 19.5)
        self.assertEqual(lens["board"], dict(cols=10, rows=7, square_mm=19.5))
        self.assertAlmostEqual(lens["camera_matrix"][0][0], 930, delta=0.5)
        with self.assertRaises(ValueError):
            fit_lens(views[:-1] + [synthetic_views()[0]], (1000, 720), pattern, 19.5)
        for pitch in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                board_grid(pattern, pitch)

    def test_board_world_and_profile(self):
        frame = make_board()
        self.assertEqual(find_board(frame).shape, (54, 2))
        c, _, rms = make_plane(frame, None, 300, 200, "ivcam:1/Auto")
        self.assertLess(rms, 0.1)
        np.testing.assert_allclose(
            c.to_world([[499.5, 359.5], [799.5, 359.5], [499.5, 59.5]]),
            [[150, 100], [250, 100], [150, 200]],
            atol=0.05,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            c.save(path)
            loaded = Calibration.load(path)
            validate_profile(loaded, (1000, 720), "1/Auto")
            np.testing.assert_allclose(loaded.matrix, c.matrix)
            with self.assertRaises(ValueError):
                validate_profile(loaded, (1000, 720), "0/Auto")
            with self.assertRaises(ValueError):
                validate_profile(loaded, (640, 480))
        with self.assertRaises(ValueError):
            make_plane(frame, None, 500, 500)
        with self.assertRaises(ValueError):
            validate_profile(demo_profile(), (1000, 720))

    def test_intrinsics_and_resolution(self):
        views = synthetic_views()
        with self.assertRaises(ValueError):
            fit_lens(views[:4], (1000, 720))
        data = fit_lens(views, (1000, 720))
        self.assertLess(data["rms_px"], 0.05)
        self.assertAlmostEqual(data["camera_matrix"][0][0], 930, delta=0.5)
        self.assertEqual(undistort(make_board(), data).shape, (720, 1000, 3))
        with self.assertRaises(ValueError):
            undistort(np.zeros((64, 48, 3), np.uint8), data)

    def test_manual_and_bad_board(self):
        with self.assertRaises(ValueError):
            find_board(np.full((220, 320, 3), 210, np.uint8))
        raw = make_board()
        c, _, rms = make_plane(
            raw, None, 300, 200, manual=[[50, 60], [950, 60], [950, 660], [50, 660]]
        )
        self.assertIsNone(rms)
        np.testing.assert_allclose(
            c.to_world([[50, 660], [950, 60]]), [[0, 0], [300, 200]], atol=0.01
        )


class VisionTests(unittest.TestCase):
    def test_full_scene_moving(self):
        c = demo_profile()
        session = Session(c)
        ids = {}
        for i in range(0, 360, 5):
            rows = session.process(scene(c, i), i, i / 30)["rows"]
            self.assertEqual(len(rows), 3)
            self.assertEqual({r["label"] for r in rows}, set(trials.NAMES))
            for r in rows:
                label = r["label"]
                self.assertEqual(r["id"], ids.setdefault(label, r["id"]))
                self.assertEqual(r["status"], "measured")
                self.assertAlmostEqual(r[trials.REFERENCE[label]], TRUE[label], delta=0.2)
                if label == "TR":
                    self.assertEqual(r["angle_deg"], "")
                    self.assertAlmostEqual(r["radius"] * 2, r["diameter"], delta=0.001)
                else:
                    expected = {"CN": -30 + 23 * i / 30, "TG": 27 - 27 * i / 30}[label]
                    self.assertLess(abs(normalized(r["angle_deg"] - expected, PERIOD[label])), 1)
                if label == "TG":
                    self.assertAlmostEqual(r["x"], 215 + 28 * np.cos(i / 30), delta=0.5)
                    self.assertAlmostEqual(r["h"], 43.301, delta=0.2)

    def test_missing_and_expiry(self):
        c = demo_profile()
        p = Session(c)
        for i in range(4):
            first = p.process(scene(c, i), i, i / 30)["rows"][0]
        self.assertTrue(first["confirmed"])
        lost = p.process(scene(c, 4, "CN"), 4, 0.14)["rows"][0]
        self.assertEqual(lost["status"], "predicted")
        self.assertEqual(lost["length"], "")
        self.assertEqual(lost["angle_deg"], "")
        self.assertEqual(lost["area"], "")
        back = p.process(scene(c, 5), 5, 0.18)["rows"][0]
        self.assertEqual(back["id"], first["id"])
        p.process(scene(c, 30, "CN"), 30, 1)
        new = p.process(scene(c, 31), 31, 1.04)["rows"][0]
        self.assertNotEqual(new["id"], first["id"])

    def test_unknown_edge_and_pixel(self):
        frame = np.full((400, 600, 3), 248, np.uint8)
        cv2.circle(frame, (0, 90), 54, (10, 10, 10), -1)
        cv2.rectangle(frame, (220, 120), (300, 200), (10, 10, 10), -1)
        cv2.ellipse(frame, (440, 250), (70, 44), 0, 0, 360, (10, 10, 10), -1)
        rows = Session(tracking=False).process(frame, 0, 0)["rows"]
        self.assertEqual({r["reason"] for r in rows}, {"other", "touches_roi", ""})
        self.assertTrue(all(r["unit"] == "px" and r["id"] == "" for r in rows))
        self.assertEqual(rows[0]["label"], "CN")
        self.assertIsNone(classify([[0, 0], [5, 0], [1, 1]]))
        self.assertEqual(abs(normalized(44 - (-44), 90)), 2)

    def check_placements(self, c, draw, limits, **options):
        """All 30 planned placements: label, size, centre and angle."""
        for label, vertices in SHAPES.items():
            for xy in [(150, 100), (50, 150), (250, 150), (50, 50), (250, 50)]:
                for theta in (0, 30):
                    with self.subTest(label=label, xy=xy, theta=theta):
                        u = np.radians(theta)
                        top = (
                            vertices @ np.array([[np.cos(u), np.sin(u)], [-np.sin(u), np.cos(u)]])
                            + xy
                        )
                        frame = np.full((720, 1280, 3), 240, np.uint8)
                        fill(frame, draw(top), (30, 30, 30))
                        rows = Session(c, **options).process(
                            cv2.GaussianBlur(frame, (0, 0), 0.6), 0, 0
                        )["rows"]
                        self.assertEqual([r["label"] for r in rows], [label])
                        r = rows[0]
                        self.assertLess(abs(r[trials.REFERENCE[label]] - TRUE[label]), limits[0])
                        self.assertLess(np.hypot(r["x"] - xy[0], r["y"] - xy[1]), limits[1])
                        if label == "TR":
                            self.assertEqual(r["angle_deg"], "")
                        else:
                            self.assertLess(
                                abs(normalized(r["angle_deg"] - theta, PERIOD[label])), limits[2]
                            )

    def test_30_flat_placements(self):
        c = Calibration.create(
            (1280, 720), [[190, 60], [1090, 60], [1090, 660], [190, 660]], 300, 200
        )
        self.assertIsNone(Session(c).eye)
        self.check_placements(c, c.to_image, (0.15, 0.1, 0.3))

    def test_30_placements_with_side_walls(self):
        # The solid is projected by OpenCV, independently of the correction being tested.
        for height, tilt in [(300, (0, 0)), (300, (0.12, -0.08)), (600, (-0.1, 0.1))]:
            with self.subTest(height=height, tilt=tilt):
                c, project, lens = camera_over_plane(height, tilt)
                foot, k = camera_eye(c, 15)
                np.testing.assert_allclose(foot, lens[:2], atol=0.05)
                self.assertAlmostEqual(k, lens[2] / (lens[2] + 15), places=4)

                def solid(top):
                    return np.vstack([project(top, 0), project(top, -15)])

                self.check_placements(c, solid, (0.3, 0.3, 0.5))
                # White walls leave only the top face: thickness 0 must not alter it.
                self.assertIsNone(Session(c, thickness=0).eye)

    def test_side_wall_needs_lens(self):
        self.assertIsNone(camera_eye(demo_profile(), 15))

    def test_square_is_a_rectangle(self):
        s = classify(np.array([[-20, -20], [20, -20], [20, 20], [-20, 20]]) + [60, 60])
        self.assertEqual(s.label, "CN")
        self.assertAlmostEqual(s.length, 40, delta=0.01)
        self.assertNotIn("V", trials.NAMES)

    def test_video_replay_and_templates(self):
        with tempfile.TemporaryDirectory() as base:
            folder = run_offline(Path(base), 6)
            other = run_offline(Path(base), 4, folder / "overlay.avi")
            self.assertTrue((other / "last" / "image.png").is_file())
            trial = Path(base) / "trials.csv"
            trials.template(trial)
            self.assertEqual(len(trials.read(trial)), 30)
            c = demo_profile()
            with self.assertRaises(ValueError):
                trials.capture(trial, Session(c).process(scene(c, 0), 0, 0))
            blank = np.full((50, 50, 3), 240, np.uint8)
            sample = dict(
                raw=blank,
                clean=blank,
                mask=blank,
                image=blank,
                rows=[
                    dict(
                        label="CN",
                        status="measured",
                        synthetic=False,
                        unit="mm",
                        calibration_id="test",
                        length=39.8,
                        x=12,
                        y=16,
                        angle_deg=-44,
                    )
                ],
            )
            trials.capture(trial, sample, dict(size_ref=40, x_ref=12, y_ref=15.5, angle_ref=134))
            sample["rows"][0]["status"] = "predicted"
            trials.capture(trial, sample)
            result = trials.analyze(trial)
            self.assertEqual(result["correct"], 1)
            self.assertEqual(result["completed"], 2)
            self.assertIsNone(result["accuracy"])
            self.assertEqual(result["metrics"]["center_mm"]["mean"], 0.5)
            self.assertEqual(result["metrics"]["angle_deg"]["mean"], 2)
            self.assertAlmostEqual(result["metrics"]["size_mm"]["mean"], 0.2)
