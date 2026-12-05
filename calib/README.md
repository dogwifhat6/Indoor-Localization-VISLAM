# Calibrate the recording device

Use the same rear camera, resolution, fixed focus and stabilization settings for calibration and mapping. Record the camera ID and exposure and capture timing reported by the recorder.

## Camera

Record 30–50 varied views of a rigid ChArUco target. Enter the board's square grid dimensions and measured lengths in metres. Select an ArUco dictionary distinct from the room markers. [The printable board](IE415_ChArUco_7x5_40mm_30mm_DICT_5X5_100_A4.pdf) matches the command below (A4 landscape, print page 1 at 100 %).

```sh
vislam charuco runs/charuco/cam0/data runs/charuco-intrinsics.json \
  --squares 7 5 --square-m 0.040 --marker-m 0.030 --dictionary DICT_5X5_100
```

Review the per-view RMS and aim for less than 0.5 px overall. The result is an intrinsics check. For final camera–IMU calibration, use Kalibr's matching pinhole-radtan camera model and export its resulting chain.

## IMU and camera–IMU extrinsics

1. Collect a stationary IMU sequence for 2–3 hours in a stable temperature. Generate an Allan deviation curve and choose the regions with slopes near −1/2 (white noise) and +1/2 (bias random walk) on a log–log plot. The ranges below are examples. Use intervals supported by your measurements.

   ```sh
   vislam allan runs/static/imu0/data.csv runs/static-allan.json \
     --white-range 0.03 0.20 --walk-range 40 300
   ```

   Use the per-axis estimates to populate `imu.yaml`. Use a representative or conservative axis value and document any inflation for device temperature variability. [Kalibr IMU noise model](https://github.com/ethz-asl/kalibr/wiki/IMU-Noise-Model)

2. Record 60–90 seconds of an AprilGrid, exciting all axes and keeping the pattern visible. Use the measured board dimensions in the target file, starting from [aprilgrid.yaml](aprilgrid.yaml). [The printable AprilGrid](IE415_AprilGrid_6x6_35mm_t36h11_A3.pdf) matches it and needs A3 at 100 %. Export the unshifted camera and IMU files and create a ROS 1 calibration bag in your Kalibr environment.

   ```sh
   vislam kalibr-export runs/aprilgrid runs/kalibr-input
   kalibr_bagcreater --folder runs/kalibr-input --output-bag runs/aprilgrid.bag
   kalibr_calibrate_cameras --bag runs/aprilgrid.bag --target calib/aprilgrid.yaml \
     --models pinhole-radtan --topics /cam0/image_raw
   kalibr_calibrate_imu_camera --bag runs/aprilgrid.bag --target calib/aprilgrid.yaml \
     --cam runs/aprilgrid-camchain.yaml --imu runs/imu.yaml
   ```

   Adapt the output file names to those printed by Kalibr. [Kalibr bag layout](https://github.com/ethz-asl/kalibr/wiki/bag-format), [Camera–IMU calibration](https://github.com/ethz-asl/kalibr/wiki/camera-imu-calibration)

3. Convert the resulting camera–IMU chain and noise configuration to the replay format.

   ```sh
   vislam kalibr-import runs/aprilgrid-camchain-imucam.yaml runs/imu.yaml \
     runs/phone-run/calibration.json
   vislam inspect runs/phone-run
   ```

   Check the extrinsic rotation against the handset orientation and check the offset and IMU overlap. At surveyed target distances, validate marker pose range using the same black-square side length configured for the room. [Kalibr YAML conventions](https://github.com/ethz-asl/kalibr/wiki/yaml-formats)
