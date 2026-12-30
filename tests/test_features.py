from itertools import product
from unittest import TestCase
from unittest.mock import patch

import cv2
import numpy as np

from src.capture import Source
from src.demo import scene
from src.features import Features
from src.pipeline import Pipeline


class FeatureTests(TestCase):
    def test_default_is_tracking_without_calibration_or_geometry_output(self):
        p = Pipeline()
        self.assertEqual(p.features, Features(True, False, False))
        self.assertIsNone(p.orientation)
        for i in range(5):
            frame, _ = scene(i)
            result = p.process(frame, i, i / 30)
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual({r["track_id"] for r in result["rows"]}, {1, 2})
        for r in result["rows"]:
            self.assertEqual(r["status"], "tracked")
            self.assertTrue(r["confirmed"])
            self.assertEqual(r["calibration_id"], "")
            self.assertNotEqual(r["x_px"], "")
            for key in [
                "axis_angle_deg",
                "smoothed_angle_deg",
                "length_mm",
                "width_mm",
                "length_px",
                "width_px",
            ]:
                self.assertEqual(r[key], "")

    def test_all_eight_feature_combinations_are_independent(self):
        for tracking, orientation, dimensions in product((False, True), repeat=3):
            with self.subTest(tracking=tracking, orientation=orientation, dimensions=dimensions):
                p = Pipeline(features=Features(tracking, orientation, dimensions))
                frame, _ = scene(0)
                r = p.process(frame, 0, 0)["rows"][0]
                self.assertEqual(r["track_id"] != "", tracking)
                self.assertEqual(r["axis_angle_deg"] != "", orientation)
                self.assertEqual(r["length_px"] != "", dimensions)
                self.assertEqual(r["width_px"] != "", dimensions)
                self.assertEqual(p.tracker is not None, tracking)
                self.assertEqual(p.orientation is not None, orientation)
                if not tracking:
                    self.assertEqual(r["confirmed"], "")

    def test_tracking_missing_and_return_preserves_id(self):
        p = Pipeline()
        f, _ = scene(0)
        p.process(f, 0, 0)
        predicted = p.process(np.full_like(f, 240), 1, 0.1)["rows"]
        self.assertTrue(all(r["status"] == "predicted" for r in predicted))
        r = p.process(f, 2, 0.2)["rows"]
        self.assertEqual({v["track_id"] for v in r}, {1, 2})
        self.assertTrue(all(v["status"] == "tracked" for v in r))

    def test_orientation_is_not_called_in_tracking_only_mode(self):
        with (
            patch(
                "src.orientation.axis_angle", side_effect=AssertionError("Orientation must be off")
            ),
            patch(
                "src.geometry.axis_angle",
                side_effect=AssertionError("Geometry must not request orientation"),
            ),
        ):
            frame, _ = scene(0)
            rows = Pipeline().process(frame, 0, 0)["rows"]
            self.assertEqual(len(rows), 2)

    def test_camera_timestamp_is_actual_time_not_nominal_fps(self):
        source = Source("demo")
        source.kind = "camera"
        source.started = 10
        source.last_timestamp = 0.01

        class FakeCamera:
            def read(self):
                return True, np.zeros((20, 20, 3), np.uint8)

        source.cap = FakeCamera()
        with patch("src.capture.time.perf_counter", return_value=10.02):
            _, stamp, _ = source.read()
        self.assertAlmostEqual(stamp, 0.02)

    def test_five_separated_objects_keep_ids(self):
        pipeline = Pipeline()
        for i in range(30):
            frame = np.full((480, 800, 3), 240, np.uint8)
            for j in range(5):
                x, y = 45 + j * 145 + i, 110 + (j % 2) * 170
                cv2.rectangle(frame, (x, y), (x + 70, y + 35), (30, 30, 30), -1)
            rows = pipeline.process(frame, i, i / 30)["rows"]
            self.assertEqual({r["track_id"] for r in rows}, {1, 2, 3, 4, 5})
            self.assertTrue(all(r["status"] == "tracked" for r in rows))
