# Recording and replay workflow

## Verification sequence

Agree on a layout ID, room axes, marker IDs and checkpoint IDs before collecting data.

1. **Software check.** Reproduce 346 frames, eight landmarks, two loop closures and all four estimators on the synthetic fixture. Run the result checker and regression tests.
2. **First physical loop.** Collect a calibrated recording with surveyed anchors and timed checkpoints. Run OpenVINS, process the applicable estimators and record tracking gaps.
3. **Independent replay.** Repeat processing from the saved recording and configuration. Export the report and CSV files. Label each result with its recording, calibration, room layout and software commit.

## Native Python

With Python 3.11 on macOS or Linux, install the project and generate a recording and report.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install .
vislam demo runs/room-loop
vislam serve
```

## Alternate replays

Open [the local dashboard](http://127.0.0.1:8080/). Use **Run synthetic demo** or **Recordings** to upload a ZIP. Select estimators, enter a comma-separated marker subset, or attach calibration, survey, odometry and saved-map files. For Docker phone uploads, follow the [LAN connection steps](deployment.md#phone-connection). A native server can use `vislam serve --host 0.0.0.0`.

```sh
# Revisit the room with a different trajectory and use the first run's saved map.
vislam generate runs/revisit --variant revisit
vislam process runs/revisit runs/relocalized --estimators E1 M --mode saved \
  --saved-map runs/room-loop/result/map.json --html

# Repeat E0/E1 using the same recording with fewer accepted IDs.
vislam process runs/room-loop/recording runs/density-4 --estimators E0 E1 \
  --mode survey --ids 0 1 3 5
vislam process runs/room-loop/recording runs/density-2 --estimators E0 E1 \
  --mode survey --ids 0 1
```

Pass `--variant dim` to the generator for a low-light fixture. Use `--seed` to repeat a synthetic condition. For a physical study, collect repeated recordings and compare X1–X6 on those recordings.

## Record and process on Android

1. Open `android-recorder/` in Android Studio. To build from the command line, use JDK 17, Gradle 8.9, Android SDK 35, and SDK Build Tools 34.0.0. Run `gradle :app:assembleDebug` from that directory.
2. Use an Android 9+ device with uncalibrated accel and gyro sensors. A rear Camera2 FULL or LEVEL_3 camera reporting REALTIME is best. Other rear cameras also record: an UNKNOWN timestamp source is converted to the IMU clock, and a camera without manual sensor control uses auto exposure. `meta.json` records which applied (`camera_timestamp_conversion`, `exposure_mode`, `focus_mode`). An arrival-time clock estimate is marked as not shared, so the laptop warns, and Kalibr must calibrate the time offset. Set a session name and a layout ID. Keep the phone stationary for the first 2–3 seconds with an anchor visible, then move. Tap **Checkpoint** or use a volume key on each surveyed point.
3. Use **Export ZIP** for file transfer or **Upload ZIP** to send the run to the dashboard on the same network. The app records luma frames with stabilization off, locked focus, and a short manual exposure. It requests 30 fps at 1280 × 720 and 200 Hz IMU. The selected camera size and measured rates are in the run metadata.
4. Calibrate with the exact camera and recording settings. Supply `calibration.json`, the surveyed `room.json`, and an OpenVINS body trajectory for E0/E1. E2 uses the recorded IMU directly. M needs surveyed or saved marker poses. The Android app previews the camera and reports timing and storage. ArUco IDs are detected during laptop replay.

The debug APK builds and its signature verifies. Phone capture, physical calibration, and room measurements require a hardware session.

## Dataset format

A ZIP can contain the files at its root or wrap one recording folder. The reader also accepts a nested `mav0/` directory.

```text
recording/
  cam0/data.csv              # timestamp_ns,filename
  cam0/data/<timestamp>.jpg  # PNG also supported
  imu0/data.csv              # timestamp_ns,gx,gy,gz,ax,ay,az
  events.csv                 # timestamp_ns,checkpoint_id (optional)
  meta.json                  # name, layout_id, fps, imu_hz, timestamp_source
  calibration.json           # optional on upload, required on process
  room.json                  # optional, used for surveyed anchors and ground truth
  odom.tum                   # optional, required for E0 and E1
  groundtruth.tum            # optional dense reference poses
```

Camera and IMU timestamps stay in nanoseconds. An Android frame timestamp is the hardware start of exposure. The calibrated offset converts that camera time to IMU time as `t_imu = t_cam + camera_to_imu_offset_s`. The app interpolates uncalibrated acceleration to uncalibrated gyro timestamps. Gyro is in rad/s and accel is in m/s².

TUM files use **IMU-clock seconds** followed by `tx ty tz qx qy qz qw` for the **body pose**. `odom.tum` is a metric Z-up odometry frame. `groundtruth.tum` is in the surveyed room frame. A room point with two coordinates yields a horizontal checkpoint error.

[The example calibration](../examples/calibration.json) and [example room](../examples/room.json) are for the simulator. In room coordinates, Z points up. `T_body_cam` maps camera coordinates into IMU/body coordinates. `T_world_marker` maps printed marker coordinates into room coordinates. The marker centre is the origin, with +X right in the print, +Y up, and +Z out of the front face. Markers flagged `anchor: true` get survey priors. Other surveyed poses are held out from E1/E2 and used for marker-map evaluation. Use one marker size for the whole layout and measure the black square. [The printable marker sheet](../markers/IE415_ArUco_Markers_DICT_4X4_50_18cm.pdf) has IDs 0–7 from `DICT_4X4_50` with an 18 cm black square, one per A4 page. Print at 100 % and check the 10 cm bar before mounting.

For landmark-only mapping, select `--mode landmark`. The first usable landmark sets the local origin and gravity sets the vertical axis. Saved maps retain this frame. Room-reference metrics need room-aligned estimates. If no dense ground truth is provided, timed surveyed checkpoints can still be scored. E0 needs sufficient initial motion and reference samples within the first 2 m to estimate its alignment.

## Record calibration

The [calibration workflow](../calib/README.md) covers ChArUco, Allan deviation, and Kalibr conversion. Verify the timing with:

```sh
vislam inspect runs/phone-run --calibration runs/phone-run/calibration.json
```

## Run real OpenVINS odometry

Export OpenVINS odometry with the supplied Ubuntu 22.04 container or supply your own TUM export. The runner uses OpenVINS v2.7 in a ROS-free process. It streams the files directly in IMU/camera timestamp order, configures the monocular MSCKF from the calibration, disables the ArUco tracker, and writes IMU-clock body poses. This avoids a ROS bag conversion for offline replay.

```sh
# Place your calibrated recording in runs/phone-run.
docker compose run --build --rm openvins /runs/phone-run
vislam process runs/phone-run runs/phone-results --mode survey --html
```

A native build of this runner exported 316 OpenVINS poses from the 346-frame synthetic loop, and E0/E1 both processed that export. This smoke test used the rendered images and simulated IMU. Its measurements are in [examples/openvins-synthetic-metrics.csv](../examples/openvins-synthetic-metrics.csv). You can replay the included export with:

```sh
vislam process runs/room-loop/recording runs/openvins-sample --estimators E0 E1 \
  --odometry examples/openvins-synthetic.tum --html
```

You can pass `--dynamic-init` for a run with sufficient initial motion or `--track-hz` for a different camera rate. For a recording with an existing `odom.tum`, the runner requires a new `--output` path. Use `vislam process --odometry PATH` to select it.

## Estimation and results

- **E0** imports metric VIO poses. With a reference, its primary alignment fits a rigid yaw and translation using the first 2 m of horizontal motion. The table includes a held-out RMSE after the first 2 m and a separate full-run alignment diagnostic.
- **E1** selects keyframes by motion, elapsed time, and marker visibility. GTSAM batch LM combines VIO-relative pose factors with distortion-aware corner factors, a gravity direction prior, and survey or saved-map priors. Each marker ID refers to one shared SE(3) landmark. Dense output interpolates graph corrections over the baseline poses.
- **E2** uses GTSAM IMU preintegration and a bias random walk. The graph uses raw IMU and corners. Approved marker poses initialize the trajectory and fix its global frame. Dense output interpolates between IMU/marker keyframes.
- **M** solves calibrated PnP independently on frames with known marker poses. It leaves gaps where it has no pose.

Observed corners use analytic Pose3 Jacobians and Huber loss. For existing markers the 8-DOF innovation gate projects an approximate seed pose/marker covariance into image space and tests it at 99%. Relative VIO noise is modeled from elapsed time, translation, and rotation because a trajectory export does not contain cross-correlated relative-pose covariance. The exported landmark covariance is a local GTSAM marginal in `rx ry rz tx ty tz` order. A marker sighting after 1.5 s or more away from that ID is counted as a loop closure.

The result directory includes `trajectory_*.tum`, `map.json`, `metrics.csv`, `checkpoints.csv`, `marker-errors.csv`, `observations_*.csv`, and a structured `results.json`. Dense-reference results include absolute trajectory and 1 s relative pose errors. Surveyed or saved landmarks can provide the initial absolute pose for saved-map relocalization. The diagnostic pane shows the first gate-accepted fix and, when dense truth exists, its position error.

## References

- IE415 *Visual–Inertial SLAM with Fiducial Landmark Anchors*, system design document supplied with the task.
- [OpenVINS v2.7 upstream source](https://github.com/rpng/open_vins/tree/v2.7)
- [GTSAM custom factors](https://borglab.github.io/gtsam/customfactor/) and [IMU preintegration](https://borglab.github.io/gtsam/preintegratedimumeasurements/)
- [OpenCV ArUco detection](https://docs.opencv.org/4.x/d5/dae/tutorial_aruco_detection.html) and [ChArUco detection](https://docs.opencv.org/4.12.0/df/d4a/tutorial_charuco_detection.html)
- [Android Camera2 exposure timestamps](https://developer.android.com/reference/android/hardware/camera2/CaptureResult#SENSOR_TIMESTAMP) and [SensorEvent timestamps](https://developer.android.com/reference/android/hardware/SensorEvent#timestamp)
