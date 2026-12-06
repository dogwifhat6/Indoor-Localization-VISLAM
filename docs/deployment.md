# Runtime and Android setup

The application uses FastAPI to serve HTML, CSS and JavaScript plus the upload and processing API. GTSAM and OpenCV run in a background worker. Recordings and results persist on a local volume. `docker-compose.yml` runs this complete application locally and includes an optional OpenVINS replay service.

## Phone connection

For phone upload, start the dashboard on a trusted shared Wi-Fi network with the host binding enabled.

```sh
VISLAM_BIND_ADDRESS=0.0.0.0 docker compose up --build --wait dashboard
```

Find the laptop's Wi-Fi IP address in system network settings. Open `http://LAPTOP-IP:8080/` on the phone, then enter that same origin in the recorder's **Laptop URL** field. Record, stop, and tap **Upload ZIP**. The run appears in **Recordings** on the laptop. File export and browser upload are also supported. A restrictive firewall or Wi-Fi client isolation can prevent access.

The binding defaults to loopback for local use. The current API is intended for a trusted local session and has no login system. Public operation would need authenticated uploads and resource controls.

## Android build

Open `android-recorder/` in Android Studio. Use JDK 17, Gradle 8.9 and the Android SDK specified by the build files. Run `gradle :app:assembleDebug` from that directory. The APK appears in `app/build/outputs/apk/debug/`. Record device model, actual frame size, timestamp source and observed rates during hardware verification.

Android requires APK signing for installation. The debug build signs the APK using the developer's local debug key. Build artifacts and signing keys are excluded from source control.

## Offline report

Each processed run exports a self-contained `dashboard.html` that can be opened locally for playback and result review. Uploading and processing a new recording requires the running dashboard service.
