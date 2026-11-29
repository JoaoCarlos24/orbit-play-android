package io.github.joaocarlos24.orbitplay

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.LocaleList
import android.system.Os
import android.util.Base64
import android.util.Log
import android.view.View
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/**
 * The app's main screen: Orbit Play's own interface (app/web) in a WebView, talking to Orbit
 * Play's own local service (app/orbit_play), which runs in this process on embedded Python.
 */
class MainActivity : Activity() {
    private lateinit var web: WebView
    private var origin = ""
    @Volatile private var token = ""
    private var pendingSave: ByteArray? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS)
        web = WebView(this).apply {
            setBackgroundColor(Color.parseColor("#352334"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false
            settings.userAgentString = settings.userAgentString + " OrbitPlayAndroid/" + BuildConfig.ORBIT_VERSION
            addJavascriptInterface(Bridge(), "OrbitAndroid")
            webViewClient = object : WebViewClient() {
                // The interface stays on the local service; any other link opens in the browser.
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    val url = request.url.toString()
                    if (origin.isNotEmpty() && url.startsWith(origin)) return false
                    runCatching { startActivity(Intent(Intent.ACTION_VIEW, request.url)) }
                    return true
                }
            }
        }
        setContentView(web)
        if (BuildConfig.DEBUG) WebView.setWebContentsDebuggingEnabled(true)
        thread(name = "orbit-service") { startService() }
    }

    /** Extract the interface, catalogues and helper once per build, then start the service. */
    private fun startService() {
        try {
            val root = File(filesDir, "orbit")
            val stamp = assets.open("orbit/STAMP").bufferedReader().readText()
            val stampFile = File(root, "STAMP")
            if (!stampFile.isFile || stampFile.readText() != stamp) {
                root.deleteRecursively()
                copyAssets("orbit", root)
            }
            Os.setenv("ORBIT_PLAY_ROOT", root.absolutePath, true)
            Os.setenv("ORBIT_PLAY_PLATFORM", "android", true)
            if (!Python.isStarted()) Python.start(AndroidPlatform(this))
            val module = Python.getInstance().getModule("orbit_play.android")
            val state = File(filesDir, "state").apply { mkdirs() }
            val languages = LocaleList.getDefault().toLanguageTags()
            val started = JSONObject(module.callAttr("start", state.absolutePath, languages).toString())
            origin = started.getString("url").trimEnd('/')
            token = started.getString("token")
            runOnUiThread { web.loadUrl("$origin/") }
        } catch (error: Throwable) {
            Log.e(TAG, "The service did not start", error)
            runOnUiThread {
                web.loadData("<body style='background:#352334;color:#f4ebd4;font:18px sans-serif;padding:24px'>" +
                    "Orbit Play could not start: " + android.text.Html.escapeHtml(error.toString()) + "</body>", "text/html", "utf-8")
            }
        }
    }

    private fun copyAssets(path: String, target: File) {
        val children = assets.list(path) ?: emptyArray()
        if (children.isEmpty()) {
            target.parentFile?.mkdirs()
            assets.open(path).use { input -> target.outputStream().use { input.copyTo(it) } }
            return
        }
        target.mkdirs()
        for (child in children) copyAssets("$path/$child", File(target, child))
    }

    // Android's back button and gesture: the page closes what is open first, and the app leaves
    // only when the page has nothing left to close.
    @Deprecated("Activity without AndroidX")
    override fun onBackPressed() {
        web.evaluateJavascript("window.orbitBack ? window.orbitBack() : false") { handled ->
            if (handled != "true") finish()
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(true)
        }
    }

    @Deprecated("Activity without AndroidX")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != SAVE) return
        val bytes = pendingSave
        pendingSave = null
        val uri: Uri = data?.data ?: return
        if (resultCode != RESULT_OK || bytes == null) return
        runCatching { contentResolver.openOutputStream(uri)?.use { it.write(bytes) } }
            .onFailure { Log.e(TAG, "Not saved", it) }
    }

    /** What the page can ask of the app (window.OrbitAndroid). */
    inner class Bridge {
        @JavascriptInterface fun token(): String = token

        /** The system's Save to… sheet for a file the page made (diagnostics, the PS5 helper). */
        @JavascriptInterface fun saveFile(name: String, mime: String, base64: String): Boolean {
            val bytes = runCatching { Base64.decode(base64, Base64.DEFAULT) }.getOrNull() ?: return false
            runOnUiThread {
                pendingSave = bytes
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = mime.ifEmpty { "application/octet-stream" }
                    putExtra(Intent.EXTRA_TITLE, name)
                }
                @Suppress("DEPRECATION") startActivityForResult(intent, SAVE)
            }
            return true
        }

        @JavascriptInterface fun vibrate(ms: Int) {
            @Suppress("DEPRECATION")
            (getSystemService(VIBRATOR_SERVICE) as? android.os.Vibrator)?.vibrate(ms.toLong().coerceIn(1, 200))
        }
    }

    companion object {
        private const val TAG = "OrbitPlay"
        private const val SAVE = 41
    }
}
