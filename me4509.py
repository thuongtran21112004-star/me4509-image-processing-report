"""Launch the three-shape measurement station."""

import argparse
from pathlib import Path

from src.me_run import run_offline


def main():
    cli = argparse.ArgumentParser(description="ME4509 / iVCam")
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument(
        "--calib",
        type=int,
        nargs="?",
        const=0,
        metavar="INDEX",
        help="Open the calibration tab with DirectShow at 640x480 (camera index 0 by default)",
    )
    modes.add_argument(
        "--demo", action="store_true", help="Run synthetic calibration and tracking without camera"
    )
    cli.add_argument("--frames", type=int, default=120)
    modes.add_argument("--input", type=Path, help="Replay a local image or video")
    cli.add_argument("--profile", type=Path, help="ME4509 calibration JSON for replay")
    cli.add_argument(
        "--thickness",
        type=float,
        default=15,
        help="Block thickness in mm for side wall removal, 0 when the walls are white",
    )
    modes.add_argument("--report", type=Path, help="Analyze one completed trials.csv")
    args = cli.parse_args()
    project = Path(__file__).resolve().parent
    if args.calib is not None:
        if args.calib < 0:
            cli.error("Camera index must be non-negative.")
        if args.profile:
            cli.error("Load a profile from the calibration tab, or use --profile with --input.")
    if args.report:
        from src.me_trials import analyze

        print(analyze(args.report))
    elif args.demo or args.input:
        if args.demo and args.profile:
            cli.error("Choose either a synthetic demo or a real input.")
        if args.frames < 1:
            cli.error("Positive frame count required.")
        print(run_offline(project, args.frames, args.input, args.profile, args.thickness))
    else:
        import tkinter as tk

        from src.me_station import Station

        root = tk.Tk()
        station = Station(root, project)
        if args.calib is not None:
            station.start_calibration(args.calib)
        root.mainloop()


if __name__ == "__main__":
    main()
