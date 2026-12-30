"""Check launch modes without opening a window or accessing a camera."""

import io
import unittest
from unittest.mock import patch

import me4509


class TestStationLaunch(unittest.TestCase):
    def test_default_launch_does_not_open_a_camera(self):
        with (
            patch("sys.argv", ["me4509.py"]),
            patch("tkinter.Tk") as root,
            patch("src.me_station.Station") as station,
        ):
            me4509.main()
            station.return_value.start_calibration.assert_not_called()
            root.return_value.mainloop.assert_called_once_with()

    def test_calib_defaults_to_zero_and_accepts_an_index(self):
        for args, expected in [([], 0), (["2"], 2)]:
            with (
                self.subTest(index=expected),
                patch("sys.argv", ["me4509.py", "--calib", *args]),
                patch("tkinter.Tk"),
                patch("src.me_station.Station") as station,
            ):
                me4509.main()
                station.return_value.start_calibration.assert_called_once_with(expected)

    def test_invalid_camera_options_fail_before_startup(self):
        for args in [
            ["-1"],
            ["--demo"],
            ["--input", "data.jpg"],
            ["--profile", "plane.json"],
            ["--report", "trials.csv"],
        ]:
            with (
                self.subTest(args=args),
                patch("sys.argv", ["me4509.py", "--calib", *args]),
                patch("sys.stderr", new_callable=io.StringIO),
                patch("tkinter.Tk") as root,
            ):
                with self.assertRaises(SystemExit) as error:
                    me4509.main()
                self.assertEqual(error.exception.code, 2)
                root.assert_not_called()
