import queue
import threading
import unittest
from unittest.mock import Mock, patch

from src.me_station import capture_loop


class CameraTimeTest(unittest.TestCase):
    def test_two_frames_with_same_clock_tick(self):
        out, stop = queue.Queue(), threading.Event()
        camera = Mock()
        camera.get.return_value = 30
        frames = iter(["first", "duplicate", "next"])

        def read():
            frame = next(frames)
            if frame == "next":
                stop.set()
            return True, frame

        camera.read.side_effect = read
        with (
            patch("src.me_station.open_camera", return_value=camera),
            patch("src.me_station.time.perf_counter", side_effect=[10, 10.01, 10.01, 10.04]),
        ):
            capture_loop(out, stop, "camera", 0, "DirectShow", "Auto", None)
        frames_out = [out.get_nowait() for _ in range(out.qsize())]
        self.assertEqual([kind for kind, _ in frames_out], ["frame", "frame"])
        self.assertEqual([item[2] for _, item in frames_out], ["first", "next"])
        self.assertLess(frames_out[0][1][1], frames_out[1][1][1])
        camera.release.assert_called_once()
