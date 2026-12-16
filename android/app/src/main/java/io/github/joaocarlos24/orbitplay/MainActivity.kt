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
        android.util.Log.i("OrbitPlay", "Orbit Play %s, build %d: %s started".format(BuildConfig.VERSION_NAME, BuildConfig.ORBIT_BUILD, "app"))
        Orbit.activity = this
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

                // The page's renderer can be ended by Android while the player or the mini player
                // has the screen: start the screen again instead of leaving it blank.
                override fun onRenderProcessGone(view: WebView, detail: android.webkit.RenderProcessGoneDetail): Boolean {
                    Log.w(TAG, "The page's renderer ended; reloading")
                    runOnUiThread { recreate() }
                    return true
                }
            }
        }
        // Android 15 draws apps under the status and navigation bars: keep the page clear of them.
        web.setOnApplyWindowInsetsListener { view, insets ->
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                val bars = insets.getInsets(android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout())
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            } else {
                @Suppress("DEPRECATION")
                view.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop, insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
            }
            insets
        }
        setContentView(web)
        web.loadDataWithBaseURL(null, page("Orbit Play", "Iniciando… / Starting…"), "text/html", "utf-8", null)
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
            val py = Python.getInstance()
            // Python may already be running (PyApplication starts it with the app), and its
            // os.environ is read when it starts: set the folders there before orbit_play loads.
            val environ = py.getModule("os").get("environ")!!
            environ.callAttr("__setitem__", "ORBIT_PLAY_ROOT", root.absolutePath)
            environ.callAttr("__setitem__", "ORBIT_PLAY_PLATFORM", "android")
            environ.callAttr("__setitem__", "ORBIT_PLAY_LINK_NODE", applicationInfo.nativeLibraryDir + "/liborbit-link-node.so")
            val module = py.getModule("orbit_play.android")
            module.put("native", NativeBridge(applicationContext))
            val state = File(filesDir, "state").apply { mkdirs() }
            val languages = LocaleList.getDefault().toLanguageTags()
            val started = JSONObject(module.callAttr("start", state.absolutePath, languages).toString())
            origin = started.getString("url").trimEnd('/')
            token = started.getString("token")
            Orbit.origin = origin; Orbit.token = token
            // A new build brings new pages: never show the ones the WebView kept from the last.
            runOnUiThread { web.clearCache(true); web.loadUrl("$origin/") }
        } catch (error: Throwable) {
            Log.e(TAG, "The service did not start", error)
            runOnUiThread {
                web.loadDataWithBaseURL(null, page("Orbit Play não iniciou / could not start",
                    android.text.Html.escapeHtml(error.toString())), "text/html", "utf-8", null)
            }
        }
    }

    /** A plain page in the app's colours, while the service starts or when it could not. */
    private fun page(title: String, text: String) =
        "<meta name='viewport' content='width=device-width,initial-scale=1'>" +
        "<body style='margin:0;min-height:100vh;display:flex;flex-direction:column;justify-content:center;" +
        "align-items:center;background:#352334;color:#f4ebd4;font:17px sans-serif;padding:24px;text-align:center'>" +
        "<h1 style='color:#f0ef64;font:600 32px monospace;margin:0 0 16px'>$title</h1>" +
        "<p style='max-width:34em;line-height:1.5;word-break:break-word'>$text</p></body>"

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

    // A physical controller on the Controls screen: its live view (Controllers.state) follows it,
    // and the page still gets the keys to move through the menus.
    private val probe = Controllers.Pad(null)
    override fun dispatchKeyEvent(event: android.view.KeyEvent): Boolean { probe.key(event); return super.dispatchKeyEvent(event) }
    override fun dispatchGenericMotionEvent(event: android.view.MotionEvent): Boolean { probe.motion(event); return super.dispatchGenericMotionEvent(event) }

    // Android's back button and gesture: the page closes what is open first, and the app leaves
    // only when the page has nothing left to close.
    @Deprecated("Activity without AndroidX")
    override fun onBackPressed() {
        web.evaluateJavascript("window.orbitBack ? window.orbitBack() : false") { handled ->
            if (handled != "true") finish()
        }
    }

    // Back from the player or the mini player: the page must still be the interface, not the
    // blank background.
    // Out of sight the page stops asking the service for its state (see poll() in app.js).
    override fun onPause() { super.onPause(); watchdog.removeCallbacksAndMessages(null); web.onPause() }

    private val watchdog = android.os.Handler(android.os.Looper.getMainLooper())

    override fun onResume() {
        super.onResume()
        web.onResume()
        Orbit.activity = this
        if (origin.isEmpty()) return
        // The local service must still answer: Android may have frozen or cut it in the background.
        thread(name = "orbit-check") {
            if (answers(origin)) return@thread
            Log.w(TAG, "The local service did not answer; serving it again")
            runCatching {
                val started = JSONObject(Python.getInstance().getModule("orbit_play.android").callAttr("restart").toString())
                origin = started.getString("url").trimEnd('/'); token = started.getString("token")
                Orbit.origin = origin; Orbit.token = token
                runOnUiThread { web.loadUrl("$origin/") }
            }.onFailure { Log.e(TAG, "The service could not be served again", it) }
        }
        // The page must still be there; a renderer that never answers gets a new screen.
        var answered = false
        web.evaluateJavascript("(location.href.indexOf(" + JSONObject.quote(origin) + ") === 0 && !!document.querySelector('body *')) ? 'ok' : 'blank'") { result ->
            answered = true
            if (result != "\"ok\"") web.loadUrl("$origin/")
        }
        watchdog.removeCallbacksAndMessages(null)
        watchdog.postDelayed({ if (!answered && !isFinishing) { Log.w(TAG, "The page did not answer; recreating"); recreate() } }, 2500)
    }

    private fun answers(base: String): Boolean = runCatching {
        val c = java.net.URL("$base/").openConnection() as java.net.HttpURLConnection
        c.connectTimeout = 1500; c.readTimeout = 2500
        try { c.responseCode in 200..399 } finally { c.disconnect() }
    }.getOrDefault(false)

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
