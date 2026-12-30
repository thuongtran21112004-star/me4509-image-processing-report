import csv
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from src.calibration import Calibration
from src.demo import profile, scene
from src.export import Recorder
from src.features import Features
from src.geometry import measure, smooth_axis, transform
from src.pipeline import Pipeline
from src.segmentation import Detection, Settings, detect
from src.tracking import Tracker, assignment


def rectangle(x=100, y=100, length=80, width=30, angle=0):
    # Build independent expected geometry from rotation of four signed corners.
    a = np.deg2rad(angle)
    rotation = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return (
        np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * [length / 2, width / 2]
    ) @ rotation.T + [x, y]


def detection(x, y=100):
    p = rectangle(x, y).astype(np.float32)
    return Detection(p.reshape(-1, 1, 2), measure(p), p, True, "")


class GeometryTests(unittest.TestCase):
    def test_lengths_and_axial_angles(self):
        for angle in [0, 1, 30, 89, 90, 91, 145, 179]:
            m = measure(rectangle(angle=angle))
            self.assertAlmostEqual(m.length, 80, places=3)
            self.assertAlmostEqual(m.width, 30, places=3)
            error = abs(m.angle - angle) % 180
            self.assertLess(min(error, 180 - error), 1e-3)

    def test_square_has_no_long_axis(self):
        self.assertIsNone(measure(rectangle(length=50, width=50, angle=32)).angle)

    def test_degenerate_rejected(self):
        with self.assertRaises(ValueError):
            measure([[1, 1], [2, 2], [3, 3]])

    def test_axial_smoothing_wraps(self):
        angle = smooth_axis(179, 1, 0.5)
        self.assertLess(min(angle, 180 - angle), 0.01)
        self.assertIsNone(smooth_axis(0, 90, 0.5))

    def test_horizon_rejected(self):
        with self.assertRaises(ValueError):
            transform([[0, 0]], [[1, 0, 0], [0, 1, 0], [0, 1, 0]])


class CalibrationTests(unittest.TestCase):
    def test_world_axes_and_roundtrip(self):
        c = Calibration.create((501, 401), [[0, 0], [500, 0], [500, 400], [0, 400]], 250, 200)
        np.testing.assert_allclose(
            c.to_world([[100, 80], [400, 300]]), [[50, 160], [200, 50]], atol=1e-4
        )
        np.testing.assert_allclose(
            c.to_image(c.to_world([[37, 65], [270, 330]])), [[37, 65], [270, 330]], atol=1e-4
        )

    def test_perspective_dimensions(self):
        c = profile()
        p = rectangle(x=210, y=130, length=120, width=50, angle=37)
        m = measure(c.to_world(c.to_image(p)))
        self.assertAlmostEqual(m.length, 120, places=3)
        self.assertAlmostEqual(m.width, 50, places=3)

    def test_invalid_order_and_size(self):
        for points in [
            [[10, 10], [900, 500], [900, 10], [10, 500]],
            [[10, 10], [20, 20], [30, 30], [40, 40]],
            [[10, 10], [1000, 10], [900, 500], [10, 500]],
        ]:
            with self.assertRaises(ValueError):
                Calibration.create((960, 640), points, 400, 260)
        with self.assertRaises(ValueError):
            profile().validate_size((640, 480))

    def test_profile_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            c = profile()
            c.save(path)
            restored = Calibration.load(path)
            np.testing.assert_allclose(restored.matrix, c.matrix)
            self.assertTrue(restored.synthetic)
            self.assertEqual(restored.calibration_id, c.calibration_id)


class SegmentationTests(unittest.TestCase):
    def test_demo_two_rectangles(self):
        frame, _ = scene(0)
        _, ds = detect(frame, profile())
        self.assertEqual(len([d for d in ds if d.valid]), 2)

    def test_blank_dark_and_light(self):
        for color, polarity in [(255, "dark"), (0, "light")]:
            _, ds = detect(
                np.full((200, 300, 3), color, np.uint8), settings=Settings(polarity=polarity)
            )
            self.assertEqual(ds, [])

    def test_border_is_invalid(self):
        f = np.full((200, 300, 3), 255, np.uint8)
        cv2.rectangle(f, (0, 50), (80, 110), (0, 0, 0), -1)
        _, ds = detect(f)
        self.assertEqual(len(ds), 1)
        self.assertEqual(ds[0].reason, "touches_roi")

    def test_non_rectangular_rejected(self):
        f = np.full((300, 300, 3), 255, np.uint8)
        cv2.fillConvexPoly(f, np.array([[80, 80], [200, 80], [140, 220]]), (0, 0, 0))
        _, ds = detect(f)
        self.assertEqual(ds[0].reason, "non_rectangular_or_merged")

    def test_light_objects(self):
        f = np.zeros((200, 300, 3), np.uint8)
        cv2.rectangle(f, (50, 60), (150, 100), (255, 255, 255), -1)
        _, ds = detect(f, settings=Settings(polarity="light"))
        self.assertEqual(len(ds), 1)
        self.assertTrue(ds[0].valid)


class TrackingTests(unittest.TestCase):
    def test_global_assignment_and_forbidden_edges(self):
        self.assertEqual(set(assignment(np.array([[0.2, 0.3], [0.4, np.inf]]))), {(0, 1), (1, 0)})
        self.assertEqual(assignment(np.full((2, 3), np.inf)), ())

    def test_ids_confirmation_missing_and_expiry(self):
        t = Tracker(gate=25)
        for timestamp, x in [(0, 100), (0.04, 102), (0.11, 105)]:
            tracks = t.update([detection(x), detection(250)], timestamp)
            self.assertEqual([v.track_id for v in tracks], [1, 2])
        self.assertTrue(all(v.confirmed for v in tracks))
        tracks = t.update([], 0.2)
        self.assertEqual(len(tracks), 2)
        self.assertEqual(tracks[0].last_seen, 0.11)
        tracks = t.update([detection(109)], 0.3)
        self.assertEqual(tracks[0].track_id, 1)
        self.assertEqual(len(t.update([], 0.9)), 0)
        self.assertEqual(t.update([detection(100)], 1)[0].track_id, 3)

    def test_timestamp_and_gate(self):
        t = Tracker(gate=10)
        t.update([detection(10)], 0)
        self.assertEqual(len(t.update([detection(100)], 0.1)), 2)
        with self.assertRaises(ValueError):
            t.update([], 0.1)


class PipelineTests(unittest.TestCase):
    def test_pixels_do_not_become_mm(self):
        frame, _ = scene(0)
        rows = Pipeline(features=Features(True, True, True)).process(frame, 0, 0)["rows"]
        for row in rows:
            self.assertEqual(row["length_mm"], "")
            self.assertEqual(row["calibration_id"], "")
        self.assertTrue(any(r["length_px"] != "" for r in rows))

    def test_prediction_has_no_fresh_size_or_angle(self):
        p = Pipeline(profile(), features=Features(True, True, True))
        f, _ = scene(0)
        p.process(f, 0, 0)
        r = p.process(np.full_like(f, 240), 1, 0.1)
        self.assertEqual(len(r["rows"]), 2)
        for row in r["rows"]:
            self.assertEqual(row["status"], "predicted")
            self.assertEqual(row["length_mm"], "")
            self.assertEqual(row["axis_angle_deg"], "")
            self.assertEqual(row["smoothed_angle_deg"], "")

    def test_resolution_change_rejected(self):
        p = Pipeline()
        p.process(np.full((100, 200, 3), 255, np.uint8), 0, 0)
        with self.assertRaises(ValueError):
            p.process(np.full((200, 200, 3), 255, np.uint8), 1, 0.1)

    def test_export_csv_and_metadata(self):
        with tempfile.TemporaryDirectory(prefix="planarvision_") as directory:
            p = Pipeline(profile(), features=Features(True, True, True))
            frame, _ = scene(0)
            result = p.process(frame, 0, 0)
            recorder = Recorder(directory, {"kind": "demo"}, 30, p, video=True)
            try:
                recorder.write(result)
                recorder.write(p.process(np.full_like(frame, 240), 1, 0.1))
            finally:
                recorder.close()
            with (recorder.directory / "measurements.csv").open(
                encoding="utf-8-sig", newline=""
            ) as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[-1]["length_mm"], "")
            self.assertEqual(rows[-1]["status"], "predicted")
            data = json.loads((recorder.directory / "metadata.json").read_text())
            self.assertEqual(data["frames"], 2)
            cap = cv2.VideoCapture(str(recorder.directory / "overlay.avi"))
            try:
                self.assertTrue(cap.read()[0])
                self.assertTrue(cap.read()[0])
                self.assertFalse(cap.read()[0])
            finally:
                cap.release()


if __name__ == "__main__":
    unittest.main()
