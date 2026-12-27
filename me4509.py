"""Launch the three-shape measurement station."""
from pathlib import Path
import argparse
from src.me_run import run_offline


def main():
    cli = argparse.ArgumentParser(description='ME4509 / iVCam')
    cli.add_argument('--demo', action='store_true', help='Run synthetic calibration and tracking without camera')
    cli.add_argument('--frames', type=int, default=120)
    cli.add_argument('--input', type=Path, help='Replay a local image or video')
    cli.add_argument('--profile', type=Path, help='ME4509 calibration JSON for replay')
    cli.add_argument('--thickness', type=float, default=15,
                     help='Block thickness in mm for side wall removal, 0 when the walls are white')
    cli.add_argument('--report', type=Path, help='Analyze one completed trials.csv')
    args = cli.parse_args()
    project = Path(__file__).resolve().parent
    if args.report:
        from src.me_trials import analyze
        print(analyze(args.report))
    elif args.demo or args.input:
        if args.demo and (args.input or args.profile):
            cli.error('Choose either a synthetic demo or a real input.')
        if args.frames < 1:
            cli.error('Positive frame count required.')
        print(run_offline(project, args.frames, args.input, args.profile, args.thickness))
    else:
        import tkinter as tk
        from src.me_station import Station
        root = tk.Tk()
        Station(root, project)
        root.mainloop()


if __name__ == '__main__':
    main()
