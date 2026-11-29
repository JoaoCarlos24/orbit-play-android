package io.github.joaocarlos24.orbitplay

import android.annotation.SuppressLint
import android.app.Activity
import android.app.PictureInPictureParams
import android.content.pm.ActivityInfo
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.util.Log
import android.util.Rational
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import com.metallic.chiaki.lib.Codec
import com.metallic.chiaki.lib.ConnectInfo
import com.metallic.chiaki.lib.ConnectVideoProfile
import com.metallic.chiaki.lib.ConnectedEvent
import com.metallic.chiaki.lib.ControllerState
import com.metallic.chiaki.lib.LoginPinRequestEvent
import com.metallic.chiaki.lib.QuitEvent
import com.metallic.chiaki.lib.RumbleEvent
import com.metallic.chiaki.lib.Session
import com.metallic.chiaki.lib.VideoFPSPreset
import com.metallic.chiaki.lib.VideoResolutionPreset
import org.json.JSONObject

/**
 * The player: Chiaki's session decoding into a SurfaceView (MediaCodec), and Orbit Play's own
 * player layer (app/web/player.html) in a transparent WebView over it.
 */
class PlayerActivity : Activity() {
    private var engine: EngineProcess? = null
    private var session: Session? = null
    private lateinit var surface: SurfaceView
    private lateinit var overlay: WebView
    private lateinit var frame: FrameLayout
    private var settings = JSONObject()
    private var picture = "fit"
    private var quit: Int? = null
    private var connected = false
    private var pad: Controllers.Pad? = null
    private var touch = ControllerState()

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        engine = EngineProcess.current
        val request = JSONObject(intent.getStringExtra("request") ?: "{}")
        settings = request.optJSONObject("settings") ?: JSONObject()
        picture = settings.optString("picture", "fit")
        pad = Controllers.Pad(settings.optJSONObject("pad"))

        frame = object : FrameLayout(this) {
            override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) { super.onLayout(changed, l, t, r, b); place() }
        }.apply { setBackgroundColor(Color.BLACK) }
        surface = SurfaceView(this)
        frame.addView(surface, FrameLayout.LayoutParams(0, 0, Gravity.CENTER))
        overlay = WebView(this).apply {
            setBackgroundColor(Color.TRANSPARENT)
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.userAgentString = settings.userAgentString + " OrbitPlayAndroid/" + BuildConfig.ORBIT_VERSION
            addJavascriptInterface(Bridge(), "OrbitAndroid")
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(view: WebView, url: String) { pushState() }
            }
            clearCache(true)
            loadUrl(Orbit.origin + "/player.html?platform=android")
        }
        frame.addView(overlay, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        setContentView(frame)
        immersive(settings.optBoolean("fullscreen", true))

        try {
            val registration = request.getJSONObject("registration")
            val resolution = when (settings.optInt("resolution", 720)) {
                360 -> VideoResolutionPreset.RES_360P; 540 -> VideoResolutionPreset.RES_540P
                1080 -> VideoResolutionPreset.RES_1080P; else -> VideoResolutionPreset.RES_720P }
            val fps = if (settings.optInt("fps", 60) == 30) VideoFPSPreset.FPS_30 else VideoFPSPreset.FPS_60
            val codec = if (settings.optString("codec") == "hevc") Codec.CODEC_H265 else Codec.CODEC_H264
            val profile = ConnectVideoProfile.preset(resolution, fps, codec).copy(bitrate = settings.optInt("bitrate", 10000))
            val info = ConnectInfo(true, registration.getString("host"), EngineProcess.unhex(registration.getString("regist_key")),
                EngineProcess.unhex(registration.getString("morning")), profile)
            session = Session(info, null, false).also { it.eventCallback = ::event; it.start() }
        } catch (error: Throwable) {
            Log.e("OrbitPlay", "The stream did not start", error)
            engine?.error("ORBIT_PLAY_ENGINE_ERROR"); quit = 1; finish(); return
        }
        engine?.player = this
        engine?.pendingInput?.forEach(::input)
        surface.holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(holder: SurfaceHolder) {}
            override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) { session?.setSurface(holder.surface) }
            override fun surfaceDestroyed(holder: SurfaceHolder) { session?.setSurface(null) }
        })
    }

    /** fit: the whole 16:9 picture with bars; fill: cropped to the screen; stretch: the screen's shape. */
    private fun place() {
        val w = frame.width; val h = frame.height
        if (w == 0 || h == 0) return
        val (pw, ph) = when (picture) {
            "stretch" -> w to h
            "fill" -> if (w * 9 > h * 16) w to w * 9 / 16 else h * 16 / 9 to h
            else -> if (w * 9 > h * 16) h * 16 / 9 to h else w to w * 9 / 16
        }
        val lp = surface.layoutParams as FrameLayout.LayoutParams
        if (lp.width != pw || lp.height != ph) { lp.width = pw; lp.height = ph; surface.post { surface.layoutParams = lp } }
    }

    private fun immersive(on: Boolean) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.insetsController?.let {
                if (on) { it.hide(WindowInsets.Type.systemBars()); it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE }
                else it.show(WindowInsets.Type.systemBars())
            }
        } else @Suppress("DEPRECATION") {
            window.decorView.systemUiVisibility = if (on) View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY else 0
        }
    }

    @Volatile private var stopping = false

    private fun event(event: com.metallic.chiaki.lib.Event) {
        if (stopping) return
        when (event) {
            is ConnectedEvent -> { connected = true; engine?.emit("ORBIT_PLAY_CONNECTED") }
            is LoginPinRequestEvent -> engine?.emit("ORBIT_PLAY_LOGIN_PIN:" + if (event.pinIncorrect) "1" else "0")
            is QuitEvent -> {
                quit = maxOf(2, event.reason.value)
                engine?.emit("ORBIT_PLAY_QUIT:" + event.reason.value)
                runOnUiThread { finish() }
            }
            is RumbleEvent -> {
                val scale = when (settings.optString("rumble", "normal")) { "off" -> 0f; "weak" -> .5f; "strong" -> 1f; else -> .8f }
                Controllers.rumble(this, event.left.toInt(), event.right.toInt(), scale)
            }
        }
    }

    /** Lines the service writes to the worker during a stream. */
    fun input(line: String) {
        Regex("LOGIN_PIN:([0-9]{4})").matchEntire(line)?.let { session?.setLoginPin(it.groupValues[1]) }
    }

    private fun send() {
        if (stopping) return
        val physical = pad?.state ?: ControllerState()
        session?.setControllerState(touch or physical)
    }

    private fun pushState() {
        val state = JSONObject().put("controller", Controllers.describe(this)).put("settings", settings)
        overlay.evaluateJavascript("window.OrbitPlayer && OrbitPlayer.update($state)", null)
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.keyCode == KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(event)
        if (pad?.key(event) == true) { send(); return true }
        return super.dispatchKeyEvent(event)
    }

    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean {
        if (pad?.motion(event) == true) { send(); return true }
        return super.dispatchGenericMotionEvent(event)
    }

    @Deprecated("Activity without AndroidX")
    override fun onBackPressed() {
        overlay.evaluateJavascript("window.OrbitPlayer ? OrbitPlayer.back() : false") { handled ->
            if (handled != "true") finish()
        }
    }

    override fun onResume() { super.onResume(); pushState() }

    /** As chiaki-ng's own player: stop and free the session before the surface goes away. */
    private fun shutdown() {
        stopping = true
        val ending = session ?: return
        session = null
        runCatching { ending.stop() }
        runCatching { ending.dispose() }
    }

    override fun onPause() {
        super.onPause()
        if (isFinishing) shutdown()
    }

    // Leaving the player (home, recents, another app) ends the stream, as closing the desktop's
    // player window does; the mini player (picture-in-picture) keeps it.
    override fun onStop() {
        super.onStop()
        if (!isFinishing && !isChangingConfigurations && !(Build.VERSION.SDK_INT >= Build.VERSION_CODES.N && isInPictureInPictureMode)) finish()
    }

    override fun onDestroy() {
        shutdown()
        engine?.player = null
        // As the desktop worker: 0 when the person closed the player, 2 when the PS5 ended it.
        engine?.exit(when (quit) { null -> 0; 1 -> 1; else -> 2 })
        super.onDestroy()
    }

    /** What the player layer can ask of the app (see app/web/player.js). */
    inner class Bridge {
        @JavascriptInterface fun token(): String = Orbit.token

        @JavascriptInterface fun controller(json: String) {
            val s = JSONObject(json)
            val state = ControllerState()
            val buttons = s.optJSONArray("buttons")
            val names = (0 until (buttons?.length() ?: 0)).map { buttons!!.getString(it) }
            state.buttons = Controllers.touchActionBits(names.filter { it != "l2" && it != "r2" })
            state.l2State = (s.optDouble("l2", 0.0) * 255).toInt().coerceIn(0, 255).toUByte()
            state.r2State = (s.optDouble("r2", 0.0) * 255).toInt().coerceIn(0, 255).toUByte()
            s.optJSONArray("left")?.let { state.leftX = (it.getDouble(0) * 32767).toInt().toShort(); state.leftY = (it.getDouble(1) * 32767).toInt().toShort() }
            s.optJSONArray("right")?.let { state.rightX = (it.getDouble(0) * 32767).toInt().toShort(); state.rightY = (it.getDouble(1) * 32767).toInt().toShort() }
            val touches = s.optJSONArray("touches")
            for (i in 0 until minOf(2, touches?.length() ?: 0)) {
                val t = touches!!.getJSONObject(i)
                state.touches[i].x = t.getInt("x").toUShort(); state.touches[i].y = t.getInt("y").toUShort()
                state.touches[i].id = (t.getInt("id") and 0x7f).toByte()
            }
            touch = state
            runOnUiThread { send() }
        }

        @JavascriptInterface fun command(name: String) {
            runOnUiThread {
                when (name) {
                    "stop" -> finish()
                    "picture" -> { picture = when (picture) { "fit" -> "fill"; "fill" -> "stretch"; else -> "fit" }; place() }
                    "fullscreen" -> immersive(settings.optBoolean("fullscreen", true).not().also { settings.put("fullscreen", it) })
                    "mini" -> if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                        enterPictureInPictureMode(PictureInPictureParams.Builder().setAspectRatio(Rational(16, 9)).build())
                }
            }
        }

        @JavascriptInterface fun text(value: String, done: Boolean) {}

        @JavascriptInterface fun vibrate(ms: Int) {
            @Suppress("DEPRECATION")
            (getSystemService(VIBRATOR_SERVICE) as? android.os.Vibrator)?.vibrate(ms.toLong().coerceIn(1, 200))
        }

        @JavascriptInterface fun layout(json: String) {}
    }
}

/** The local service's address and session token, shared by the app's screens. */
object Orbit {
    @Volatile var origin = ""
    @Volatile var token = ""
    @Volatile var activity: Activity? = null
}
