# Runtime, Android and design handoff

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

Android requires APK signing for installation. The debug build signs the APK using the developer's local debug key. Build artifacts and signing keys are excluded from source control. The delivered patches are plain diffs with no author email headers or signature trailers.

## Hosting review

The source contains a Docker deployment configuration. It has no Vercel project binding or automatic website publication. During preparation, the Vercel project lookup returned a team-access error, so account deployment state could not be verified.

The exported report is a self-contained static HTML file. It can be reviewed locally, attached to a GitHub release, or later hosted as a static site. For a static site, place the generated HTML at the site's `index.html` and serve that directory. Its embedded results support playback and downloads. Uploading new recordings requires the running backend.

Hosting the complete processing service on Vercel would require adapting its persistent disk storage and in-process job queue. Large recordings would need direct object-storage uploads. Vercel documents request-size limits, including an opt-in larger-body beta. The current pipeline accepts archives up to 1.25 GB, so hosting requires an explicit upload design. [Vercel Function limits](https://vercel.com/docs/functions/limitations) · [Upload size guidance](https://vercel.com/docs/errors/function_payload_too_large)

## Figma handoff

The Figma account connection was verified. The dashboard improvements are implemented in the local source. A destination design file was not provided. For a later design review, choose a Figma file with edit access and capture the locally running page into it.

Review these screens at 1440 px and 390 px widths: empty state, overview with plan and 3D views, diagnostics, evaluation, upload form and processing state. The interface uses Inter with system fallbacks, a light neutral background, a dark green navigation bar and green actions. Estimator traces retain distinct comparison colors. Controls include visible keyboard focus, a skip link, playback state, a labelled dialog, reduced-motion support and progress feedback.

The source files remain the reference for implemented behavior. Design screenshots are useful for reviewing spacing, contrast, control placement and mobile wrapping.
