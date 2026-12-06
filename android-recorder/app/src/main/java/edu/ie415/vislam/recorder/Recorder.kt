package edu.ie415.vislam.recorder

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.ImageFormat
import android.graphics.Rect
import android.graphics.YuvImage
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.CaptureResult
import android.hardware.camera2.TotalCaptureResult
import android.media.ImageReader
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.util.Range
import android.util.Size
import android.view.Surface
import org.json.JSONObject
import java.io.File
import java.util.Locale
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import kotlin.math.abs

/**
 * The rear camera used for recording.
 *
 * The preferred camera is Camera2 FULL or LEVEL_3 with a REALTIME timestamp source: its frame timestamps share
 * the IMU clock and it accepts manual exposure and focus. Many phones report LIMITED or an UNKNOWN timestamp
 * source instead. Those cameras are still used, ranked below the preferred ones: [Recorder] converts UNKNOWN
 * timestamps to the IMU clock and uses auto exposure when manual sensor control is missing. meta.json records
 * which of these applied.
 */
data class RecordingCamera(
    val id: String,
    val size: Size,
    val exposureNs: Long,
    val frameDurationNs: Long,
    val iso: Int,
    val focusDiopters: Float,
    val level: Int,
    val realtimeClock: Boolean,
    val manualSensor: Boolean,
    val afOff: Boolean,
    val fpsRange: Range<Int>?,
) {
    val requestedFps get() = if (manualSensor || fpsRange == null) 1e9 / frameDurationNs else fpsRange.upper.toDouble()
    val levelName get() = levelName(level)
    val preferred get() = realtimeClock && manualSensor &&
        (level == CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_FULL ||
            level == CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_3)

    /** One line for the on-screen device summary. */
    val summary get() = String.format(Locale.US, "Camera %s   ·   %d × %d   ·   %s   ·   %s clock   ·   %s exposure",
        id, size.width, size.height, levelName, if (realtimeClock) "REALTIME" else "converted", if (manualSensor) "manual" else "auto")

    companion object {
        fun levelName(level: Int?) = when (level) {
            CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_LEGACY -> "LEGACY"
            CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_LIMITED -> "LIMITED"
            CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_FULL -> "FULL"
            CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_3 -> "LEVEL_3"
            CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_EXTERNAL -> "EXTERNAL"
            else -> "level $level"
        }

        private fun rank(c: RecordingCamera) = listOf(
            c.realtimeClock, c.manualSensor,
            c.level == CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_FULL ||
                c.level == CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_3,
            c.level != CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_LEGACY,
        ).count { it }

        /** The usable rear camera, or null with the reason for every camera in [report]. */
        private fun inspect(manager: CameraManager, id: String, report: MutableList<String>): RecordingCamera? {
            val c = manager.getCameraCharacteristics(id)
            val level = c.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL)
            val facing = when (c.get(CameraCharacteristics.LENS_FACING)) {
                CameraCharacteristics.LENS_FACING_BACK -> "rear"
                CameraCharacteristics.LENS_FACING_FRONT -> "front"
                else -> "external"
            }
            val realtime = c.get(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE) ==
                CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME
            val caps = c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES)?.toSet().orEmpty()
            val manual = CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR in caps
            val line = "Camera $id: $facing, ${levelName(level)}, ${if (realtime) "REALTIME" else "UNKNOWN"} clock, " +
                "${if (manual) "manual" else "no manual"} sensor"
            fun reject(reason: String): RecordingCamera? { report.add("$line — not used: $reason"); return null }
            if (facing != "rear") return reject("not a rear camera")
            val map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP) ?: return reject("no stream map")
            val sizes = map.getOutputSizes(ImageFormat.YUV_420_888).orEmpty()
                .filter { it.width >= 640 && it.height >= 360 && it.width <= 1280 && it.height <= 960 }
            val size = sizes.minByOrNull { abs(it.width - 1280) + abs(it.height - 720) }
                ?: return reject("no YUV size between 640 × 360 and 1280 × 960")
            val exposure = c.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE)
            val iso = c.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE)
            val useManual = manual && exposure != null && iso != null
            val minDuration = map.getOutputMinFrameDuration(ImageFormat.YUV_420_888, size)
            val minFocus = c.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE) ?: 0f
            val afModes = c.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES)?.toSet().orEmpty()
            // Without manual frame duration, ask auto exposure for a steady 30 fps (or the closest fixed range).
            val fps = c.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES).orEmpty()
                .filter { it.upper <= 30 }
                .maxWithOrNull(compareBy<Range<Int>> { it.upper }.thenBy { it.lower })
            report.add("$line — usable")
            return RecordingCamera(id, size, exposure?.clamp(8_000_000) ?: 8_000_000, maxOf(33_333_333, minDuration),
                iso?.clamp(650) ?: 0, 0.5f.coerceAtMost(minFocus), level ?: -1, realtime, useManual,
                CaptureRequest.CONTROL_AF_MODE_OFF in afModes && minFocus > 0f, fps)
        }

        /** Every camera with the reason it is or isn't used. */
        fun report(manager: CameraManager): List<String> = mutableListOf<String>().also { report ->
            manager.cameraIdList.forEach { id -> runCatching { inspect(manager, id, report) }
                .onFailure { report.add("Camera $id: ${it.message}") } }
        }

        fun find(manager: CameraManager): RecordingCamera {
            val report = mutableListOf<String>()
            val cameras = manager.cameraIdList.mapNotNull { id -> runCatching { inspect(manager, id, report) }.getOrNull() }
            return cameras.maxByOrNull(::rank)
                ?: error("No usable rear camera.\n" + report.joinToString("\n"))
        }
    }
}

class Recorder(
    context: Context,
    private val cameraManager: CameraManager,
    private val settings: RecordingCamera,
    private val preview: Surface,
    private val folder: File,
    private val name: String,
    private val layout: String,
    private val finished: (File?, String?) -> Unit,
) : SensorEventListener {
    private data class Sample(val t: Long, val xyz: FloatArray)
    private val sensorManager = context.getSystemService(SensorManager::class.java)
    private val accel = sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER_UNCALIBRATED)
    private val gyro = sensorManager.getDefaultSensor(Sensor.TYPE_GYROSCOPE_UNCALIBRATED)
    private val acceleration = ArrayList<Sample>()
    private val rotation = ArrayList<Sample>()
    private val cameraTimes = ArrayList<Long>()
    private val events = ArrayList<Pair<Long, String>>()
    private val imageDir = File(folder, "cam0/data")
    private val hardware = HandlerThread("vislam-sensors").apply { start() }
    private val handler = Handler(hardware.looper)
    private val imageWriter = ThreadPoolExecutor(1, 1, 0L, TimeUnit.MILLISECONDS, ArrayBlockingQueue(8))
    private val stopping = AtomicBoolean()
    private val dropped = AtomicInteger()
    private val imageCount = AtomicInteger()
    private val gyroCount = AtomicInteger()
    private val start = SystemClock.elapsedRealtimeNanos()
    @Volatile private var firstFrame = 0L
    @Volatile private var lastFrame = 0L
    @Volatile private var firstGyro = 0L
    @Volatile private var lastGyro = 0L
    @Volatile private var measuredExposure = settings.exposureNs
    @Volatile private var measuredFocus = settings.focusDiopters
    @Volatile private var clockOffsetNs: Long? = null
    @Volatile private var clockConversion = "none"
    private var reader: ImageReader? = null
    private var camera: CameraDevice? = null
    private var session: CameraCaptureSession? = null

    val elapsedSeconds get() = (SystemClock.elapsedRealtimeNanos() - start) / 1e9
    val elapsedText get() = "%.1f s".format(java.util.Locale.US, elapsedSeconds)

    @SuppressLint("MissingPermission")
    fun start() {
        handler.post {
            try {
                check(accel != null && gyro != null) { "Uncalibrated accelerometer and gyroscope are required." }
                check(imageDir.mkdirs() && File(folder, "imu0").mkdirs()) { "Could not create the recording directory." }
                check(sensorManager.registerListener(this, accel, 5000, 0, handler)
                    && sensorManager.registerListener(this, gyro, 5000, 0, handler)) { "Could not start the uncalibrated IMU." }
                val size = settings.size
                val imageReader = ImageReader.newInstance(size.width, size.height, ImageFormat.YUV_420_888, 5)
                reader = imageReader
                imageReader.setOnImageAvailableListener({ source -> onImage(source) }, handler)
                cameraManager.openCamera(settings.id, object : CameraDevice.StateCallback() {
                    override fun onOpened(device: CameraDevice) {
                        if (stopping.get()) { device.close(); return }
                        camera = device
                        configure(device, imageReader.surface)
                    }
                    override fun onDisconnected(device: CameraDevice) {
                        device.close()
                        stop("Camera disconnected. Any viable partial run is retained.")
                    }
                    override fun onError(device: CameraDevice, error: Int) {
                        device.close()
                        stop("Camera error $error. Any viable partial run is retained.")
                    }
                }, handler)
            } catch (error: Exception) {
                stop(error.message ?: "Could not open the camera")
            }
        }
    }

    @Suppress("DEPRECATION")
    private fun configure(device: CameraDevice, image: Surface) {
        try {
            device.createCaptureSession(listOf(preview, image), object : CameraCaptureSession.StateCallback() {
                override fun onConfigured(current: CameraCaptureSession) {
                    if (stopping.get()) { current.close(); return }
                    session = current
                    try {
                        val request = device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                            addTarget(preview)
                            addTarget(image)
                            if (settings.manualSensor) {
                                set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_OFF)
                                set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_OFF)
                                set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF)
                                set(CaptureRequest.LENS_FOCUS_DISTANCE, settings.focusDiopters)
                                set(CaptureRequest.SENSOR_EXPOSURE_TIME, settings.exposureNs)
                                set(CaptureRequest.SENSOR_SENSITIVITY, settings.iso)
                                set(CaptureRequest.SENSOR_FRAME_DURATION, settings.frameDurationNs)
                            } else {
                                // No manual sensor control: auto exposure at a fixed frame rate, focus held fixed
                                // where the lens allows it (calibration assumes one focus distance).
                                set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO)
                                set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON)
                                settings.fpsRange?.let { set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, it) }
                                if (settings.afOff) {
                                    set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF)
                                    set(CaptureRequest.LENS_FOCUS_DISTANCE, settings.focusDiopters)
                                } else {
                                    set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO)
                                }
                            }
                            set(CaptureRequest.LENS_OPTICAL_STABILIZATION_MODE,
                                CaptureRequest.LENS_OPTICAL_STABILIZATION_MODE_OFF)
                            set(CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE,
                                CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE_OFF)
                        }.build()
                        current.setRepeatingRequest(request, object : CameraCaptureSession.CaptureCallback() {
                            override fun onCaptureCompleted(s: CameraCaptureSession, r: CaptureRequest, result: TotalCaptureResult) {
                                result.get(CaptureResult.SENSOR_EXPOSURE_TIME)?.let { measuredExposure = it }
                                result.get(CaptureResult.LENS_FOCUS_DISTANCE)?.let { measuredFocus = it }
                            }
                        }, handler)
                    } catch (error: Exception) { stop(error.message ?: "Could not configure capture") }
                }
                override fun onConfigureFailed(current: CameraCaptureSession) {
                    stop("Camera rejected the preview and recorder output combination.")
                }
            }, handler)
        } catch (error: Exception) { stop(error.message ?: "Could not create the capture session") }
    }

    private fun onImage(source: ImageReader) {
        try {
            source.acquireNextImage()?.use { image ->
                if (stopping.get()) return
                if (imageWriter.queue.remainingCapacity() == 0) {
                    dropped.incrementAndGet()
                    return
                }
                val stamp = image.timestamp + clockOffset(image.timestamp)
                val w = image.width
                val h = image.height
                // Image timestamps are the capture's SENSOR_TIMESTAMP. Preserve sensor pixel orientation.
                val plane = image.planes[0]
                val bytes = ByteArray(w * h * 3 / 2)
                bytes.fill(128.toByte(), w * h)
                if (plane.pixelStride == 1) {
                    for (row in 0 until h) {
                        plane.buffer.position(row * plane.rowStride)
                        plane.buffer.get(bytes, row * w, w)
                    }
                } else {
                    for (row in 0 until h) for (col in 0 until w)
                        bytes[row * w + col] = plane.buffer.get(row * plane.rowStride + col * plane.pixelStride)
                }
                imageWriter.execute {
                    try {
                        if (stamp <= lastFrame) { dropped.incrementAndGet(); return@execute }
                        File(imageDir, "$stamp.jpg").outputStream().buffered().use { output ->
                            check(YuvImage(bytes, ImageFormat.NV21, w, h, null)
                                .compressToJpeg(Rect(0, 0, w, h), 92, output)) { "JPEG encoding failed." }
                        }
                        cameraTimes.add(stamp)
                        if (firstFrame == 0L) firstFrame = stamp
                        lastFrame = stamp
                        imageCount.incrementAndGet()
                    } catch (error: Exception) { stop(error.message ?: "Could not save camera frame") }
                }
            }
        } catch (error: Exception) { if (!stopping.get()) stop(error.message ?: "Could not read camera frame") }
    }

    /**
     * Offset that moves camera timestamps onto the IMU clock (elapsedRealtimeNanos), fixed at the first frame.
     *
     * REALTIME cameras need none. An UNKNOWN source is usually CLOCK_MONOTONIC (System.nanoTime), which differs
     * from elapsedRealtime only by time spent asleep, so the offset between the two clocks is exact. If the
     * timestamp matches neither clock, the offset is estimated from the frame's arrival time; that estimate
     * includes readout latency (tens of ms) and must be refined by camera–IMU calibration.
     */
    private fun clockOffset(sensorTime: Long): Long {
        clockOffsetNs?.let { return it }
        if (settings.realtimeClock) return 0L.also { clockOffsetNs = it; clockConversion = "none" }
        val realtime = SystemClock.elapsedRealtimeNanos()
        val monotonic = System.nanoTime()
        val (offset, conversion) = when {
            abs(sensorTime - realtime) < 500_000_000L -> 0L to "none (timestamps already match elapsedRealtime)"
            abs(sensorTime - monotonic) < 500_000_000L -> (realtime - monotonic) to "monotonic clock to elapsedRealtime"
            else -> (realtime - sensorTime) to "estimated from frame arrival time"
        }
        clockConversion = conversion
        clockOffsetNs = offset
        return offset
    }

    override fun onSensorChanged(event: SensorEvent) {
        if (stopping.get()) return
        val samples = if (event.sensor.type == Sensor.TYPE_GYROSCOPE_UNCALIBRATED) rotation else acceleration
        if (samples.lastOrNull()?.t?.let { it >= event.timestamp } == true) return
        samples.add(Sample(event.timestamp, event.values.copyOf(3)))
        if (samples === rotation) {
            if (firstGyro == 0L) firstGyro = event.timestamp
            lastGyro = event.timestamp
            gyroCount.incrementAndGet()
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit

    fun checkpoint(label: String) {
        val time = SystemClock.elapsedRealtimeNanos()
        handler.post {
            events.add(time to label)
        }
    }

    private fun rate(n: Int, first: Long, last: Long): Double =
        if (last > first && n > 1) (n - 1) * 1e9 / (last - first) else 0.0

    fun status(): String = with(java.util.Locale.US) {
        String.format(this, "%.1f Hz camera   ·   %.1f Hz gyro   ·   %.1f ms shutter   ·   %.2f D focus\nREALTIME shared clock   ·   %d saved frames   ·   %d writer drops",
            rate(imageCount.get(), firstFrame, lastFrame), rate(gyroCount.get(), firstGyro, lastGyro),
            measuredExposure / 1e6, measuredFocus, imageCount.get(), dropped.get())
    }

    fun stop(problem: String? = null) {
        if (!stopping.compareAndSet(false, true)) return
        handler.post {
            runCatching { session?.stopRepeating() }
            runCatching { session?.close() }
            runCatching { camera?.close() }
            runCatching { reader?.close() }
            runCatching { sensorManager.unregisterListener(this) }
            preview.release()
            imageWriter.shutdown()
            Thread({
                try {
                    check(imageWriter.awaitTermination(45, TimeUnit.SECONDS)) { "Image writer did not finish." }
                    finishFiles()
                    finished(folder, problem)
                } catch (error: Exception) {
                    finished(null, error.message ?: problem ?: "Could not finish the recording.")
                } finally { hardware.quitSafely() }
            }, "vislam-finalize").start()
        }
    }

    private fun finishFiles() {
        check(cameraTimes.size >= 2 && rotation.size >= 2 && acceleration.size >= 2) {
            "Recording contains too few camera or IMU samples. Record for a few seconds."
        }
        File(folder, "cam0/data.csv").bufferedWriter().use { out ->
            out.write("#timestamp [ns],filename\n")
            cameraTimes.forEach { out.write("$it,$it.jpg\n") }
        }
        var j = 1
        var written = 0
        var first = 0L
        var last = 0L
        File(folder, "imu0/data.csv").bufferedWriter().use { out ->
            out.write("#timestamp [ns],gx,gy,gz,ax,ay,az\n")
            for (g in rotation) {
                if (g.t < acceleration.first().t || g.t > acceleration.last().t) continue
                while (acceleration[j].t < g.t) j++
                val a = acceleration[j - 1]
                val b = acceleration[j]
                if (b.t - a.t > 30_000_000L) continue
                val part = (g.t - a.t).toDouble() / (b.t - a.t)
                val xyz = (0..2).map { k -> (a.xyz[k] + part * (b.xyz[k] - a.xyz[k])).toFloat() }
                out.write("${g.t},${g.xyz.joinToString(",")},${xyz.joinToString(",")}\n")
                if (written++ == 0) first = g.t
                last = g.t
            }
        }
        check(written >= 2) { "The uncalibrated accelerometer and gyro did not overlap." }
        File(folder, "events.csv").bufferedWriter().use { out ->
            out.write("#timestamp [ns],checkpoint_id\n")
            events.forEach { (t, id) -> out.write("$t,$id\n") }
        }
        // Only an exact clock conversion counts as a shared clock; an arrival-time estimate makes the
        // laptop warn that camera and IMU timestamps are not on one clock.
        val sharedClock = settings.realtimeClock || !clockConversion.startsWith("estimated")
        val meta = JSONObject().put("name", name).put("layout_id", layout).put("device", Build.MODEL)
            .put("android_sdk", Build.VERSION.SDK_INT)
            .put("camera_id", settings.id).put("camera_hardware_level", settings.level)
            .put("camera_hardware_level_name", settings.levelName)
            .put("timestamp_source", if (sharedClock) "REALTIME" else "UNKNOWN (arrival-time estimate)")
            .put("camera_timestamp_source", if (settings.realtimeClock) "REALTIME" else "UNKNOWN")
            .put("camera_timestamp_conversion", clockConversion)
            .put("camera_clock_offset_ns", clockOffsetNs ?: 0L)
            .put("exposure_mode", if (settings.manualSensor) "manual" else "auto")
            .put("focus_mode", if (settings.manualSensor || settings.afOff) "fixed" else "continuous autofocus")
            .put("synthetic", false)
            .put("width", settings.size.width).put("height", settings.size.height)
            .put("fps", settings.requestedFps).put("observed_fps", rate(cameraTimes.size, firstFrame, lastFrame))
            .put("imu_hz", 200).put("observed_imu_hz", rate(written, first, last))
            .put("duration_s", (lastFrame - firstFrame) / 1e9).put("manual_exposure_ns", measuredExposure)
            .put("iso_requested", settings.iso).put("focus_diopters", measuredFocus)
            .put("checkpoint_count", events.size).put("image_writer_drops", dropped.get())
            .put("imu_merge", "Uncalibrated accelerometer linearly interpolated to uncalibrated gyro timestamps")
        File(folder, "meta.json").writeText(meta.toString(2))
    }
}
