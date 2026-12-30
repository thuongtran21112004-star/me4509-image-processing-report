"""Regression cases for the black blocks and multi-directional shadows on paper."""

import unittest

import cv2
import numpy as np

from src.me_shapes import classify, segment
from src.segmentation import Settings


def paper_scene(shadow=96):
    paper = np.full((260, 420, 3), 210, np.uint8)
    for dx, dy, grey in ((12, 7, shadow), (-6, 9, 139), (0, 0, 18)):
        colour = (grey,) * 3
        cv2.rectangle(paper, (55 + dx, 36 + dy), (120 + dx, 86 + dy), colour, -1)
        cv2.rectangle(paper, (266 + dx, 38 + dy), (316 + dx, 88 + dy), colour, -1)
        cv2.circle(paper, (297 + dx, 183 + dy), 28, colour, -1)
        # A slightly chamfered tip produces extra polygon vertices.
        pts = np.array([[83, 142], [91, 142], [124, 200], [50, 200]], np.int32)
        cv2.fillConvexPoly(paper, pts + (dx, dy), colour)
    return paper


class ShadowTests(unittest.TestCase):
    def test_three_inset_tips_on_ivcam(self):
        # Simplified in-plane contour from the 640 x 480 camera. The three
        # polygon vertices alone omit about 18% of the block's silhouette.
        hull = np.array(
            [
                [62.01, 168.51],
                [54.22, 122.25],
                [56.78, 117.00],
                [61.75, 116.76],
                [103.55, 133.62],
                [99.57, 140.33],
                [63.84, 169.05],
            ],
            np.float32,
        )
        points = np.concatenate(
            [
                np.linspace(a, b, round(np.linalg.norm(a - b)), endpoint=False)
                for a, b in zip(hull, np.roll(hull, -1, axis=0))
            ]
        ).astype(np.float32)
        for deg in (0, 15, 40, 60, 90, 125):
            with self.subTest(deg=deg):
                matrix = cv2.getRotationMatrix2D((70, 140), deg, 1)
                p = cv2.transform(points[:, None], matrix)
                shape = classify(p, recover_corners=True)
                self.assertIsNotNone(shape)
                self.assertEqual(shape.label, "TG")
                self.assertAlmostEqual(shape.length, 57.4, delta=0.3)
                self.assertAlmostEqual(shape.width, 49.5, delta=0.4)
        # Affine distortion keeps the high fill ratio but breaks equal sides.
        self.assertIsNone(classify(points * [1.5, 1], recover_corners=True))

    def test_three_chamfers_and_regular_hexagon(self):
        theta = np.deg2rad([0, 120, 240])
        vertices = np.c_[np.cos(theta), np.sin(theta)] * 40

        def truncate(fraction):
            return np.array(
                [
                    v * (1 - fraction) + vertices[(i + j) % 3] * fraction
                    for i, v in enumerate(vertices)
                    for j in (-1, 1)
                ],
                np.float32,
            )

        short_bevels = classify(truncate(0.10), recover_corners=True)
        self.assertIsNotNone(short_bevels)
        self.assertEqual(short_bevels.label, "TG")
        self.assertIsNone(classify(truncate(1 / 3), recover_corners=True))

    def test_four_blocks_with_side_shadows(self):
        for gain in (0.7, 1, 1.15):
            with self.subTest(gain=gain):
                frame = cv2.convertScaleAbs(paper_scene(), alpha=gain)
                mask, found, bad = segment(frame, None, Settings())
                self.assertEqual(bad, [])
                self.assertCountEqual(
                    [d.measurement.label for d in found], ["TG", "CN", "TR", "CN"]
                )
                self.assertEqual(mask[60, 127], 0)
                self.assertEqual(mask[60, 60], 255)
                rect = max(
                    (d.measurement for d in found), key=lambda s: s.length if s.label == "CN" else 0
                )
                self.assertAlmostEqual(rect.length, 66, delta=1)
                self.assertAlmostEqual(rect.width, 51, delta=1)

    def test_empty_paper_shadow(self):
        frame = np.full((160, 260, 3), 205, np.uint8)
        frame[40:120, 60:185] = 102
        mask, found, bad = segment(frame, None, Settings())
        self.assertFalse(found or bad or mask.any())

    def test_manual_and_light_bypass(self):
        frame = paper_scene()
        for polarity, threshold in [("dark", 110), ("light", -1)]:
            image = frame if polarity == "dark" else 255 - frame

            def run(enabled):
                cfg = Settings(polarity=polarity, threshold=threshold, shadow_filter=enabled)
                return segment(image, None, cfg)[0]

            np.testing.assert_array_equal(run(True), run(False))

    def test_edge_contact_is_still_rejected(self):
        frame = np.full((160, 260, 3), 205, np.uint8)
        frame[2:72, 80:155] = 12
        _, found, bad = segment(frame, None, Settings())
        self.assertFalse(found)
        self.assertEqual([reason for _, reason in bad], ["touches_roi"])
