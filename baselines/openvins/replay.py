"""Configure monocular OpenVINS from a recording's pinhole-radtan calibration."""

import argparse
import json
import math
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

DEFAULT_NOISE = {"gyroscope_noise_density": 0.006, "gyroscope_random_walk": 0.0015,
                 "accelerometer_noise_density": 0.025, "accelerometer_random_walk": 0.012}
I3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]


def configs(directory, calibration, template, dynamic, frequency):
    k = calibration["K"]
    distortion = calibration["distortion"]
    if len(distortion) < 4 or any(abs(x) > 1e-9 for x in distortion[4:]):
        raise ValueError("OpenVINS radtan supports k1,k2,p1,p2. Use Kalibr pinhole-radtan intrinsics.")
    settings = {
        "use_stereo": "false", "max_cameras": "1", "use_aruco": "false",
        "calib_cam_intrinsics": "false", "calib_cam_extrinsics": "false",
        "calib_cam_timeoffset": "false", "try_zupt": "true" if not dynamic else "false",
        "zupt_only_at_beginning": "true", "init_dyn_use": "true" if dynamic else "false",
        "track_frequency": f"{frequency:.4f}", "num_opencv_threads": "1",
        "relative_config_imu": '"imu.yaml"', "relative_config_imucam": '"camera.yaml"',
    }
    estimator = template.read_text(encoding="utf-8")
    for key, value in settings.items():
        estimator, count = re.subn(rf"^{key}:.*$", f"{key}: {value}", estimator, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"Unexpected OpenVINS template key {key}")
    (directory / "estimator.yaml").write_text(estimator, encoding="utf-8")
    cam = {"camera_model": "pinhole", "distortion_model": "radtan",
           "intrinsics": [k[0][0], k[1][1], k[0][2], k[1][2]], "distortion_coeffs": distortion[:4],
           "resolution": calibration["resolution"], "T_imu_cam": calibration["T_body_cam"],
           "timeshift_cam_imu": calibration["camera_to_imu_offset_s"], "rostopic": "/cam0/image_raw"}
    noise = {**DEFAULT_NOISE, **calibration.get("imu", {})}
    imu = {**noise, "rostopic": "/imu0", "model": "calibrated", "Tw": I3, "Ta": I3,
           "R_IMUtoGYRO": I3, "R_IMUtoACC": I3, "Tg": [[0] * 3 for _ in range(3)]}
    for filename, key, fields in (("camera.yaml", "cam0", cam), ("imu.yaml", "imu0", imu)):
        body = "\n".join(f"  {name}: {json.dumps(value, allow_nan=False)}" for name, value in fields.items())
        (directory / filename).write_text(f"%YAML:1.0\n{key}:\n{body}\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dynamic-init", action="store_true")
    parser.add_argument("--track-hz", type=float, default=30.0)
    parser.add_argument("--binary", type=Path, default=Path("/opt/openvins/build/vislam_openvins"))
    parser.add_argument("--template", type=Path,
                        default=Path("/opt/openvins/config/euroc_mav/estimator_config.yaml"))
    args = parser.parse_args()

    run = args.recording
    if not (run / "cam0/data.csv").exists() and (run / "mav0/cam0/data.csv").exists():
        run = run / "mav0"
    destination = args.output or run / "odom.tum"
    try:
        if destination.exists():
            raise ValueError(f"{destination} already exists. Choose a new output with --output.")
        if not math.isfinite(args.track_hz) or args.track_hz <= 0:
            raise ValueError("--track-hz must be a positive finite frequency")
        calibration = json.loads((args.calibration or run / "calibration.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix=".openvins-", dir=destination.parent) as staging:
            folder = Path(staging)
            configs(folder, calibration, args.template, args.dynamic_init, args.track_hz)
            subprocess.run([args.binary, run, folder / "estimator.yaml", folder / "odom.tum"], check=True)
            os.replace(folder / "odom.tum", destination)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"OpenVINS replay failed · {error}\n")
    print(f"Trajectory saved to {destination}")


if __name__ == "__main__":
    main()
