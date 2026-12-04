"""Command-line entry point for offline VISLAM."""

import argparse
import json
import sys
from pathlib import Path

from .calibration import allan_deviation, calibrate_charuco, export_kalibr, import_kalibr
from .dataset import Dataset, read_json
from .pipeline import LABELS, WEB_DIR, process
from .synthetic import generate


def export_dashboard(results, output):
    from plotly.offline import get_plotlyjs

    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    css = (WEB_DIR / "style.css").read_text(encoding="utf-8")
    app_js = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    data = json.dumps(results, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = html.replace('<link rel="stylesheet" href="/assets/style.css">', f"<style>\n{css}\n</style>")
    html = html.replace('<script src="/plotly.js" defer></script>', "")
    bundle = (get_plotlyjs() + "\n" + app_js).replace("</script", "<\\/script")
    html = html.replace('<script src="/assets/app.js" defer></script>', "")
    scripts = f'<script type="application/json" id="embedded-run">{data}</script>\n<script>{bundle}</script>'
    html = html.replace("</body>", scripts + "\n</body>")
    Path(output).write_text(html, encoding="utf-8")


def print_summary(result):
    print("\nEstimator    ATE RMSE (m)    Endpoint drift (m)    Coverage")
    for name, row in result["tracks"].items():
        metrics = row["metrics"]
        fmt = lambda value: f"{value:.3f}" if value is not None else "—"
        print(f"{name:<12} {fmt(metrics['ate_rmse_m']):>12} {fmt(metrics['endpoint_drift_m']):>21}"
              f" {metrics['coverage_pct']:>10.1f}%")
    for name, reason in result["unavailable"].items():
        print(f"{name} unavailable — {reason}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="vislam", description="Offline ArUco-aided visual–inertial mapping")
    subs = parser.add_subparsers(dest="command", required=True)
    demo = subs.add_parser("demo", help="Generate, replay and export a synthetic room run")
    demo.add_argument("destination", type=Path)
    demo.add_argument("--seed", type=int, default=415)
    demo.add_argument("--variant", choices=["loop", "revisit", "dim"], default="loop")
    generate_run = subs.add_parser("generate", help="Generate synthetic camera and IMU data")
    generate_run.add_argument("destination", type=Path)
    generate_run.add_argument("--seed", type=int, default=415)
    generate_run.add_argument("--variant", choices=["loop", "revisit", "dim"], default="loop")
    run = subs.add_parser("process", help="Replay a recording and export estimates")
    run.add_argument("dataset", type=Path)
    run.add_argument("destination", type=Path)
    run.add_argument("--estimators", choices=LABELS, nargs="+", default=list(LABELS))
    run.add_argument("--mode", choices=["auto", "survey", "landmark", "saved"], default="auto")
    run.add_argument("--ids", type=int, nargs="+")
    for flag in ("calibration", "room", "odometry", "saved-map"):
        run.add_argument(f"--{flag}", type=Path)
    run.add_argument("--html", action="store_true", help="Also render an offline browser report")
    check = subs.add_parser("inspect", help="Inspect raw dataset timing and synchronization")
    check.add_argument("dataset", type=Path)
    check.add_argument("--calibration", type=Path)
    server = subs.add_parser("serve", help="Start the laptop upload and replay dashboard")
    server.add_argument("--workspace", default=Path(".vislam"), type=Path)
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", default=8080, type=int)
    report = subs.add_parser("dashboard", help="Export a standalone browser report from results.json")
    report.add_argument("results", type=Path)
    report.add_argument("output", type=Path)
    charuco = subs.add_parser("charuco", help="Calibrate pinhole intrinsics from ChArUco images")
    charuco.add_argument("images", type=Path)
    charuco.add_argument("output", type=Path)
    charuco.add_argument("--squares", nargs=2, type=int, required=True)
    charuco.add_argument("--square-m", type=float, required=True)
    charuco.add_argument("--marker-m", type=float, required=True)
    charuco.add_argument("--dictionary", default="DICT_5X5_100")
    allan = subs.add_parser("allan", help="Estimate overlapping Allan deviation for all six IMU axes")
    allan.add_argument("imu_csv", type=Path)
    allan.add_argument("output", type=Path)
    allan.add_argument("--white-range", type=float, nargs=2)
    allan.add_argument("--walk-range", type=float, nargs=2)
    kalibr = subs.add_parser("kalibr-import", help="Convert Kalibr camera/IMU calibration to calibration.json")
    kalibr.add_argument("camchain", type=Path)
    kalibr.add_argument("imu_config", type=Path)
    kalibr.add_argument("output", type=Path)
    bag = subs.add_parser("kalibr-export", help="Prepare an unshifted recording for kalibr_bagcreater")
    bag.add_argument("dataset", type=Path)
    bag.add_argument("destination", type=Path)
    args = parser.parse_args(argv)

    try:
        match args.command:
            case "demo" | "generate":
                if args.destination.exists():
                    raise ValueError("Choose a new destination for the synthetic run")
                dataset = args.destination / "recording" if args.command == "demo" else args.destination
                generate(dataset, args.seed, args.variant)
                if args.command == "demo":
                    result = process(dataset, args.destination / "result")
                    export_dashboard(result, args.destination / "dashboard.html")
                    print_summary(result)
            case "process":
                result = process(args.dataset, args.destination, estimators=args.estimators, mode=args.mode,
                                 ids=args.ids, saved_map=args.saved_map, calibration=args.calibration,
                                 room=args.room, odometry=args.odometry)
                print_summary(result)
                if args.html:
                    export_dashboard(result, args.destination / "dashboard.html")
            case "inspect":
                dataset = Dataset.load(args.dataset, args.calibration, inputs=False)
                print(json.dumps(dataset.sync_report(), indent=2))
            case "serve":
                import uvicorn
                from .server import create_app
                uvicorn.run(create_app(args.workspace), host=args.host, port=args.port)
            case "dashboard":
                export_dashboard(read_json(args.results), args.output)
            case "charuco":
                rms = calibrate_charuco(args.images, tuple(args.squares), args.square_m, args.marker_m,
                                        args.dictionary, args.output)
                print(f"ChArUco reprojection RMS {rms:.3f} px")
            case "allan":
                allan_deviation(args.imu_csv, args.output, args.white_range, args.walk_range)
            case "kalibr-import":
                import_kalibr(args.camchain, args.imu_config, args.output)
            case "kalibr-export":
                export_kalibr(Dataset.load(args.dataset, inputs=False), args.destination)
    except (ValueError, KeyError, IndexError, OSError, RuntimeError) as error:
        print(f"VISLAM: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
