package edu.ie415.vislam.recorder

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.SurfaceTexture
import android.hardware.camera2.CameraManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.KeyEvent
import android.view.Surface
import android.view.TextureView
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URI
import java.time.Instant
import java.util.Locale
import java.util.UUID
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class MainActivity : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private var recorder: Recorder? = null
    private var stopping = false
    private var transferring = false
    private var checkpoint = 0
    private var runs: List<File> = emptyList()
    private var exporting: File? = null
    private lateinit var preview: TextureView
    private lateinit var info: TextView
    private lateinit var status: TextView
    private lateinit var message: TextView
    private lateinit var record: Button
    private lateinit var mark: Button
    private lateinit var export: Button
    private lateinit var upload: Button
    private lateinit var runChoice: Spinner
    private lateinit var runName: EditText
    private lateinit var layoutId: EditText
    private lateinit var server: EditText
    private val root by lazy { (getExternalFilesDir("runs") ?: File(filesDir, "runs")).apply { mkdirs() } }
    private val manager by lazy { getSystemService(CameraManager::class.java) }

    private val refresh = object : Runnable {
        override fun run() {
            recorder?.let {
                status.text = "${if (stopping) "Finishing" else "Recording"}   ${it.elapsedText}   ·   $checkpoint checkpoints\n${it.status()}"
            }
            ui.postDelayed(this, 500)
        }
    }

    private fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()

    private fun text(content: String, size: Float) = TextView(this).apply {
        text = content
        textSize = size
        setTextColor(Color.rgb(20, 36, 54))
    }

    private fun button(label: String, clicked: () -> Unit) = Button(this).apply {
        text = label
        setOnClickListener { clicked() }
    }

    private fun field(label: String, value: String = "") = EditText(this).apply {
        hint = label
        contentDescription = label
        setSingleLine(true)
        setText(value)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(16), dp(10), dp(16), dp(10))
            setBackgroundColor(Color.rgb(239, 244, 249))
        }
        val left = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, 0, dp(18), 0)
        }
        left.addView(text("VISLAM Recorder", 23f))
        preview = TextureView(this).apply {
            contentDescription = "Camera preview while recording"
        }
        left.addView(preview, LinearLayout.LayoutParams(-1, 0, 1f))
        status = text("Camera preview starts with a recording.", 13f)
        left.addView(status)
        row.addView(left, LinearLayout.LayoutParams(0, -1, 1f))

        val controls = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        info = text("", 13f)
        controls.addView(info)
        runName = field("Session name", "Room walk")
        layoutId = field("Marker layout ID")
        controls.addView(runName)
        controls.addView(layoutId)
        val recording = LinearLayout(this)
        record = button("Start") { toggleRecording() }
        mark = button("Checkpoint") { addCheckpoint() }
        recording.addView(record, LinearLayout.LayoutParams(0, -2, 1f))
        recording.addView(mark, LinearLayout.LayoutParams(0, -2, 1f))
        controls.addView(recording)
        controls.addView(text("Saved recordings", 15f))
        runChoice = Spinner(this).apply { contentDescription = "Saved recordings" }
        controls.addView(runChoice)
        server = field("Laptop URL (for example http://192.168.1.10:8080)",
            getPreferences(MODE_PRIVATE).getString("server", "").orEmpty())
        controls.addView(server)
        val transfer = LinearLayout(this)
        export = button("Export ZIP") { selectExport() }
        upload = button("Upload ZIP") { upload() }
        transfer.addView(export, LinearLayout.LayoutParams(0, -2, 1f))
        transfer.addView(upload, LinearLayout.LayoutParams(0, -2, 1f))
        controls.addView(transfer)
        message = text("", 13f)
        controls.addView(message)
        val scroll = ScrollView(this).apply { addView(controls) }
        row.addView(scroll, LinearLayout.LayoutParams(0, -1, 1f))
        // Android 15 draws apps edge to edge when they target API 35: keep the controls clear of the
        // status bar, navigation bar and display cutout.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            row.setOnApplyWindowInsetsListener { view, insets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                view.setPadding(dp(16) + bars.left, dp(10) + bars.top, dp(16) + bars.right, dp(10) + bars.bottom)
                insets
            }
        }
        setContentView(row)
        updateRuns()
        ui.post(refresh)
        info.text = describeDevice()
    }

    private fun describeDevice(): String = try {
        val candidate = RecordingCamera.find(manager)
        val storage = root.usableSpace / (1024.0 * 1024 * 1024)
        val note = if (candidate.preferred) "" else
            "\nThis phone lacks a FULL camera with a shared clock. Recording works; meta.json notes the fallback."
        String.format(Locale.US, "%s\n%.1f GB free%s", candidate.summary, storage, note)
    } catch (error: Exception) {
        error.message ?: runCatching { RecordingCamera.report(manager).joinToString("\n") }
            .getOrDefault("Camera capabilities unavailable")
    }

    private fun toggleRecording() {
        if (recorder != null) {
            stopRecording()
            return
        }
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.CAMERA), 10)
            return
        }
        begin()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        if (requestCode == 10 && results.firstOrNull() == PackageManager.PERMISSION_GRANTED) begin()
        else if (requestCode == 10) message.text = "Allow camera access to record."
    }

    private fun begin() {
        if (recorder != null || transferring) return
        try {
            val name = runName.text.toString().trim()
            val layout = layoutId.text.toString().trim()
            require(name.isNotBlank()) { "Enter a session name." }
            val config = RecordingCamera.find(manager)
            val texture: SurfaceTexture = preview.surfaceTexture ?: error("Camera preview is still loading.")
            texture.setDefaultBufferSize(config.size.width, config.size.height)
            val folder = File(root, "run-${Instant.now().toEpochMilli()}-${UUID.randomUUID().toString().take(6)}")
            checkpoint = 0
            message.text = ""
            recorder = Recorder(this, manager, config, Surface(texture), folder, name, layout) { file, problem ->
                runOnUiThread {
                    recorder = null
                    stopping = false
                    status.text = if (file == null) "Camera preview is idle." else "Recording saved."
                    message.text = problem ?: "Saved ${file?.name.orEmpty()}"
                    updateRuns()
                    info.text = describeDevice()
                }
            }.also { it.start() }
            updateButtons()
        } catch (error: Exception) { message.text = error.message ?: "Could not start the recorder." }
    }

    private fun stopRecording() {
        val active = recorder ?: return
        if (stopping) return
        stopping = true
        active.stop()
        updateButtons()
    }

    private fun addCheckpoint() {
        recorder?.takeUnless { stopping }?.let {
            it.checkpoint((++checkpoint).toString())
            message.text = "Checkpoint $checkpoint logged"
        }
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (recorder != null && !stopping && keyCode in listOf(KeyEvent.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_VOLUME_DOWN)) {
            if (event.repeatCount == 0) addCheckpoint()
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    private fun updateRuns() {
        runs = root.listFiles()?.filter { it.isDirectory && File(it, "meta.json").isFile }
            ?.sortedByDescending { it.name }.orEmpty()
        val labels = runs.map { dir ->
            runCatching {
                val meta = JSONObject(File(dir, "meta.json").readText())
                val mb = dir.walkTopDown().filter { it.isFile }.sumOf { it.length() } / 1e6
                String.format(Locale.US, "%s  ·  %.1f s  ·  %.1f MB",
                    meta.getString("name"), meta.getDouble("duration_s"), mb)
            }.getOrDefault(dir.name)
        }
        runChoice.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item,
            labels.ifEmpty { listOf("No saved runs") })
        updateButtons()
    }

    private fun updateButtons() {
        record.text = if (recorder == null) "Start" else "Stop"
        record.isEnabled = !stopping && !transferring
        mark.isEnabled = recorder != null && !stopping
        export.isEnabled = recorder == null && !transferring && runs.isNotEmpty()
        upload.isEnabled = export.isEnabled
    }

    private fun selectExport() {
        val dir = runs.getOrNull(runChoice.selectedItemPosition) ?: return
        exporting = dir
        startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "application/zip"
            putExtra(Intent.EXTRA_TITLE, "${dir.name}.zip")
        }, 20)
    }

    @Suppress("DEPRECATION")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != 20) return
        val dir = exporting
        exporting = null
        val uri = data?.data
        if (resultCode != RESULT_OK || dir == null || uri == null) return
        transfer("Exporting recording…") {
            val stream = contentResolver.openOutputStream(uri) ?: error("Could not open the chosen destination.")
            stream.use { writeZip(dir, it) }
            "Exported recording ZIP."
        }
    }

    private fun writeZip(dir: File, stream: java.io.OutputStream) {
        ZipOutputStream(stream.buffered()).use { archive ->
            for (file in dir.walkTopDown().filter { it.isFile }) {
                archive.putNextEntry(ZipEntry(file.relativeTo(dir).invariantSeparatorsPath))
                file.inputStream().buffered().use { it.copyTo(archive) }
                archive.closeEntry()
            }
        }
    }

    private fun transfer(label: String, operation: () -> String) {
        transferring = true
        message.text = label
        updateButtons()
        Thread({
            val outcome = try { operation() } catch (error: Exception) { error.message ?: "Transfer failed." }
            runOnUiThread {
                transferring = false
                message.text = outcome
                updateButtons()
            }
        }, "vislam-transfer").start()
    }

    private fun upload() {
        val dir = runs.getOrNull(runChoice.selectedItemPosition) ?: return
        val address = server.text.toString().trim().trimEnd('/')
        val uri = runCatching { URI(address) }.getOrNull()
        if (uri == null || uri.scheme !in listOf("http", "https") || uri.host == null ||
            uri.userInfo != null || uri.path.isNotEmpty() || uri.query != null || uri.fragment != null) {
            message.text = "Enter the laptop origin, including http:// and its port."
            return
        }
        getPreferences(MODE_PRIVATE).edit().putString("server", address).apply()
        transfer("Preparing ZIP…") {
            val zip = File.createTempFile("vislam-", ".zip", cacheDir)
            try {
                zip.outputStream().use { writeZip(dir, it) }
                val connection = URI("$address/api/datasets").toURL().openConnection() as HttpURLConnection
                try {
                    val boundary = "vislam-${UUID.randomUUID()}"
                    val prefix = ("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; " +
                            "filename=\"${dir.name}.zip\"\r\nContent-Type: application/zip\r\n\r\n").toByteArray()
                    val suffix = "\r\n--$boundary--\r\n".toByteArray()
                    connection.requestMethod = "POST"
                    connection.instanceFollowRedirects = false
                    connection.doOutput = true
                    connection.connectTimeout = 10_000
                    connection.readTimeout = 120_000
                    connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                    connection.setFixedLengthStreamingMode(prefix.size + zip.length() + suffix.size)
                    connection.outputStream.buffered().use { out ->
                        out.write(prefix)
                        zip.inputStream().use { input ->
                            val buffer = ByteArray(64 * 1024)
                            var sent = 0L
                            var percent = -10
                            while (true) {
                                val size = input.read(buffer)
                                if (size < 0) break
                                out.write(buffer, 0, size)
                                sent += size
                                val current = (100 * sent / zip.length()).toInt()
                                if (current - percent >= 5 || current == 100) {
                                    percent = current
                                    runOnUiThread { message.text = "Uploading $current%" }
                                }
                            }
                        }
                        out.write(suffix)
                    }
                    val code = connection.responseCode
                    if (code !in 200..299) {
                        val error = connection.errorStream?.bufferedReader()?.use { it.readText() }
                        val detail = runCatching { JSONObject(error.orEmpty()).getString("detail") }.getOrNull()
                        error(detail ?: "Laptop rejected the upload (HTTP $code).")
                    }
                    "Uploaded. The recording is available in the laptop dashboard."
                } finally { connection.disconnect() }
            } finally { zip.delete() }
        }
    }

    override fun onPause() {
        stopRecording()
        super.onPause()
    }

    override fun onDestroy() {
        ui.removeCallbacks(refresh)
        super.onDestroy()
    }
}
