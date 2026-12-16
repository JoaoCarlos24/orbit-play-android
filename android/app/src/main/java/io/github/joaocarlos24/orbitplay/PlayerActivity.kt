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
import android.view.InputDevice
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
    private lateinit var statsView: android.widget.TextView
    private lateinit var frame: FrameLayout
    private var settings = JSONObject()
    private var picture = "fit"
    private var wifiLock: android.net.wifi.WifiManager.WifiLock? = null
    private var route = "home"
    private var quit: Int? = null
    private var connected = false
    private var pad: Controllers.Pad? = null
    private var touch = ControllerState()
    private var ptr = 0L
    private var keys: Keys? = null
    private val mic = Microphone()
    private var micOn = false
    private var micStarted = false
    private var sound = true
    private var typing = false
    private var phoneAim: PhoneAim? = null
    private var padMotion: PadMotion? = null
    @Volatile private var motion: FloatArray? = null
    private var mouseX = 0f; private var mouseY = 0f
    private var mouseHeld = false
    private val decay = android.os.Handler(android.os.Looper.getMainLooper())

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        android.util.Log.i("OrbitPlay", "Orbit Play %s, build %d: %s started".format(BuildConfig.VERSION_NAME, BuildConfig.ORBIT_BUILD, "player"))
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        // Wi-Fi without power saving while streaming (low-latency mode on Android 10+, as game
        // streaming apps do): the radio no longer naps between packets, which shows as stutter.
        wifiLock = runCatching {
            @Suppress("DEPRECATION")
            val mode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) android.net.wifi.WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                       else android.net.wifi.WifiManager.WIFI_MODE_FULL_HIGH_PERF
            (applicationContext.getSystemService(WIFI_SERVICE) as android.net.wifi.WifiManager)
                .createWifiLock(mode, "OrbitPlay:stream").apply { setReferenceCounted(false); acquire() }
        }.getOrNull()
        // A steady clock speed instead of bursts and throttling, where the device offers it.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) runCatching { window.setSustainedPerformanceMode(true) }
        engine = EngineProcess.current
        val request = JSONObject(intent.getStringExtra("request") ?: "{}")
        settings = request.optJSONObject("settings") ?: JSONObject()
        route = request.optString("route", "home")
        picture = settings.optString("picture", "fit")
        pad = Controllers.Pad(settings.optJSONObject("pad"))
        keys = Keys(settings.optJSONObject("keys"))
        sound = settings.optBoolean("sound", true)

        frame = object : FrameLayout(this) {
            override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) { super.onLayout(changed, l, t, r, b); place() }
        }.apply { setBackgroundColor(Color.BLACK) }
        surface = SurfaceView(this)
        frame.addView(surface, FrameLayout.LayoutParams(0, 0, Gravity.CENTER))
        // Stats: a small opaque native label in a corner, drawn once, not a layer of the page.
        statsView = android.widget.TextView(this).apply {
            setBackgroundColor(Color.rgb(0x16, 0x0f, 0x19)); setTextColor(Color.rgb(0xf4, 0xeb, 0xd4))
            typeface = android.graphics.Typeface.MONOSPACE; textSize = 11f
            val pad = (6 * resources.displayMetrics.density).toInt(); setPadding(pad, pad / 2, pad, pad / 2)
            visibility = View.GONE; isClickable = false; isFocusable = false
        }
        frame.addView(statsView, FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM or Gravity.START))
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
            session = Session(info, null, false).also {
                it.eventCallback = ::event
                ptr = OrbitNative.pointer(it)
                OrbitNative.install(ptr, keyboard, sound)
                it.start()
            }
        } catch (error: Throwable) {
            Log.e("OrbitPlay", "The stream did not start", error)
            engine?.error("ORBIT_PLAY_ENGINE_ERROR"); quit = 1; finish(); return
        }
        pipParams()?.let { p -> runCatching { setPictureInPictureParams(p) } }
        engine?.player = this
        engine?.pendingInput?.forEach(::input)
        if (settings.optBoolean("motion_aim", false))
            phoneAim = PhoneAim(this, settings.optInt("motion_sensitivity", 5)) { runOnUiThread { send() } }.also { it.start() }
        startPadMotion()
        frame.setOnCapturedPointerListener { _, e -> captured(e) }
        surface.holder.addCallback(object : SurfaceHolder.Callback {
            // The decoder takes each surface once: a new size (picture format, mini player) keeps
            // the same surface, which MediaCodec scales by itself.
            override fun surfaceCreated(holder: SurfaceHolder) { attach(holder) }
            override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) { attach(holder) }
            // Never setSurface(null) while the stream runs: chiaki-ng's decoder then takes its codec
            // lock twice (set_surface, then kill_decoder) and the app's main thread waits forever,
            // which froze the whole app (blank screens) after leaving it during a stream. The
            // decoder keeps its codec; a new surface is swapped in by attach(), and shutdown()
            // frees everything when the player closes.
            override fun surfaceDestroyed(holder: SurfaceHolder) { attached = null }
        })
    }

    private var attached: android.view.Surface? = null
    private fun attach(holder: SurfaceHolder) {
        val target = holder.surface ?: return
        if (target === attached || !target.isValid) return
        attached = target
        runCatching { session?.setSurface(target) }.onFailure { Log.e("OrbitPlay", "Surface", it) }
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
        val state = touch or physical or (keys?.state() ?: ControllerState())
        // Aiming (the device's gyroscope, a mouse) adds to the right stick.
        fun add(a: Short, b: Short): Short = (a + b).coerceIn(-32767, 32767).toShort()
        phoneAim?.let { state.rightX = add(state.rightX, it.x); state.rightY = add(state.rightY, it.y) }
        if (mouseX != 0f || mouseY != 0f) { state.rightX = add(state.rightX, (mouseX * 32767).toInt().toShort()); state.rightY = add(state.rightY, (mouseY * 32767).toInt().toShort()) }
        motion?.let { m ->
            state.gyroX = m[0]; state.gyroY = m[1]; state.gyroZ = m[2]; state.accelX = m[3]; state.accelY = m[4]; state.accelZ = m[5]
            state.orientX = m[6]; state.orientY = m[7]; state.orientZ = m[8]; state.orientW = m[9]
        }
        session?.setControllerState(state)
    }

    /** The connected controller's own motion sensors (a DualSense's gyro), when Android offers them. */
    private fun startPadMotion() {
        padMotion?.stop(); padMotion = null; motion = null
        val device = Controllers.gamepad(this) ?: return
        padMotion = PadMotion(device) { values -> motion = values; runOnUiThread { send() } }.takeIf { it.start() }
    }

    // A DualSense's touchpad and a mouse reach an app only while it holds the pointer: then the
    // touchpad's fingers go to the PS5's touchpad and the mouse aims with the right stick.
    private val wantsPointer get() = settings.optBoolean("mouse_aim", false) || Controllers.describe(this).optBoolean("touchpad")
    private var pointerReleased = false

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && wantsPointer && !pointerReleased && Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) frame.requestPointerCapture()
    }

    private val padTouch = ControllerState()

    private fun captured(e: MotionEvent): Boolean {
        if (e.isFromSource(InputDevice.SOURCE_TOUCHPAD)) {
            val xr = e.device?.getMotionRange(MotionEvent.AXIS_X); val yr = e.device?.getMotionRange(MotionEvent.AXIS_Y)
            val touches = arrayOf(com.metallic.chiaki.lib.ControllerTouch(), com.metallic.chiaki.lib.ControllerTouch())
            val lifted = e.actionMasked == MotionEvent.ACTION_UP || e.actionMasked == MotionEvent.ACTION_CANCEL
            for (i in 0 until minOf(2, e.pointerCount)) {
                if (lifted || (e.actionMasked == MotionEvent.ACTION_POINTER_UP && e.actionIndex == i)) continue
                val x = ((e.getX(i) - (xr?.min ?: 0f)) / (xr?.range ?: 1920f)).coerceIn(0f, 1f)
                val y = ((e.getY(i) - (yr?.min ?: 0f)) / (yr?.range ?: 942f)).coerceIn(0f, 1f)
                touches[i] = com.metallic.chiaki.lib.ControllerTouch((x * 1919).toInt().toUShort(), (y * 941).toInt().toUShort(), (e.getPointerId(i) and 0x7f).toByte())
            }
            padTouch.touches = touches
            padTouch.buttons = if (e.buttonState and MotionEvent.BUTTON_PRIMARY != 0) ControllerState.BUTTON_TOUCHPAD else 0U
            touch = mergeTouch(touch)
            send(); return true
        }
        if (e.isFromSource(InputDevice.SOURCE_MOUSE_RELATIVE) || e.isFromSource(InputDevice.SOURCE_MOUSE)) {
            val buttons = e.buttonState
            for ((bit, name) in listOf(MotionEvent.BUTTON_PRIMARY to "MouseLeft", MotionEvent.BUTTON_SECONDARY to "MouseRight", MotionEvent.BUTTON_TERTIARY to "MouseMiddle")) {
                keys?.mouse(name, buttons and bit != 0)
            }
            if (settings.optBoolean("mouse_aim", false)) {
                val gain = 0.02f * settings.optInt("mouse_sensitivity", 5)
                mouseX = (e.x * gain).coerceIn(-1f, 1f); mouseY = (e.y * gain).coerceIn(-1f, 1f)
                decay.removeCallbacksAndMessages(null)
                decay.postDelayed({ mouseX = 0f; mouseY = 0f; send() }, 40)
            }
            send(); return true
        }
        return false
    }

    private fun mergeTouch(screen: ControllerState): ControllerState {
        val s = screen.copy()
        s.buttons = (screenButtons) or padTouch.buttons
        s.touches = arrayOf(if (screenTouches[0].id >= 0) screenTouches[0] else padTouch.touches[0],
                            if (screenTouches[1].id >= 0) screenTouches[1] else padTouch.touches[1])
        return s
    }
    private var screenButtons = 0U
    private var screenTouches = arrayOf(com.metallic.chiaki.lib.ControllerTouch(), com.metallic.chiaki.lib.ControllerTouch())

    @Volatile private var gone = false
    private fun js(code: String) = runOnUiThread { if (!gone) overlay.evaluateJavascript(code, null) }

    /** The PS5 asks for text: Android's keyboard in the player layer, or the PS5's own keyboard. */
    private val keyboard = object : OrbitNative.KeyboardListener {
        override fun onKeyboard(type: Int, text: String) {
            if (!settings.optBoolean("keyboard", true)) return
            val quoted = JSONObject.quote(text)
            when (type) {
                0 -> { typing = true; js("OrbitPlayer.askText(null, $quoted)") }
                2 -> { typing = false; js("OrbitPlayer.closeText && OrbitPlayer.closeText()") }
            }
        }
    }

    /** A menu command; one that fails is logged and never ends the stream. */
    private fun perform(name: String) {
        try { command(name) } catch (error: Throwable) { Log.e("OrbitPlay", "Player command $name failed", error) }
    }

    private fun command(name: String) {
        when (name) {
            "stop" -> finish()
            "picture" -> { picture = when (picture) { "fit" -> "fill"; "fill" -> "stretch"; else -> "fit" }; place(); js("OrbitPlayer.update(${JSONObject().put("picture", picture)})") }
            "fullscreen" -> immersive(settings.optBoolean("fullscreen", true).not().also { settings.put("fullscreen", it) })
            "mini" -> mini()
            "sound" -> { sound = !sound; OrbitNative.setSound(sound); js("OrbitPlayer.update(${JSONObject().put("sound", sound)})") }
            "mic" -> toggleMic()
            "stats" -> if (statsView.visibility == View.VISIBLE) statsView.visibility = View.GONE
                       else { statsView.text = stats(); statsView.visibility = View.VISIBLE }
            "ps5_keyboard" -> { typing = false; if (ptr != 0L) OrbitNative.keyboardReject(ptr) }
            "guide" -> js("OrbitPlayer.command && OrbitPlayer.command('guide')")
        }
    }

    /** The mini player: Android's picture-in-picture, the video only. */
    private fun pipParams(): PictureInPictureParams? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return null
        val b = PictureInPictureParams.Builder().setAspectRatio(Rational(16, 9))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) b.setAutoEnterEnabled(true).setSeamlessResizeEnabled(false)
        return b.build()
    }

    private fun mini() {
        val params = pipParams() ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N && isInPictureInPictureMode) return
        runCatching { enterPictureInPictureMode(params) }.onFailure { Log.e("OrbitPlay", "Mini player", it) }
    }

    // Home or the recents button during a stream: the stream keeps going in the mini player
    // (Android 12+ enters it by itself from the parameters set in onCreate).
    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        if (!isFinishing && session != null && Build.VERSION.SDK_INT in Build.VERSION_CODES.O until Build.VERSION_CODES.S) mini()
    }

    override fun onPictureInPictureModeChanged(inMini: Boolean, newConfig: android.content.res.Configuration) {
        super.onPictureInPictureModeChanged(inMini, newConfig)
        // The small window shows the video only; the controls come back with the full screen.
        overlay.visibility = if (inMini) View.INVISIBLE else View.VISIBLE
        if (inMini) statsView.visibility = View.GONE
        if (!inMini) { immersive(settings.optBoolean("fullscreen", true)); pushState() }
    }

    private fun stats(): String {
        val res = settings.optInt("resolution", 720); val fps = settings.optInt("fps", 60)
        val codec = if (settings.optString("codec") == "hevc") "HEVC" else "H.264"
        val via = getString(if (route == "away") R.string.route_away else R.string.route_home)
        return "${res}p · $fps fps · ${settings.optInt("bitrate", 10000) / 1000} Mbps\n$codec · MediaCodec\n$via\n" +
            (Controllers.describe(this).optString("name").ifEmpty { "—" })
    }

    private fun toggleMic() {
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), MIC); return
        }
        if (ptr == 0L) return
        micOn = !micOn
        if (micOn) {
            if (!micStarted) micStarted = OrbitNative.micStart(ptr)
            if (!micStarted || !mic.start()) { micOn = false; js("OrbitPlayer.update(${JSONObject().put("mic", false).put("notice", getString(R.string.mic_failed))})"); return }
        } else mic.stop()
        OrbitNative.micMute(ptr, !micOn)
        js("OrbitPlayer.update(${JSONObject().put("mic", micOn)})")
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == MIC && grantResults.firstOrNull() == android.content.pm.PackageManager.PERMISSION_GRANTED) toggleMic()
        else if (requestCode == MIC) js("OrbitPlayer.update(${JSONObject().put("notice", getString(R.string.mic_blocked))})")
    }

    private fun pushState() {
        if (gone) return
        val state = JSONObject().put("controller", Controllers.describe(this)).put("settings", settings)
        overlay.evaluateJavascript("window.OrbitPlayer && OrbitPlayer.update($state)", null)
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.keyCode == KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(event)
        if (pad?.key(event) == true) { send(); return true }
        val k = keys
        if (k != null && !typing && k.isKeyboard(event)) {
            if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) {
                if (event.keyCode == KeyEvent.KEYCODE_F1) { perform("guide"); return true }
                if (event.keyCode == KeyEvent.KEYCODE_F2 && Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    pointerReleased = !pointerReleased
                    if (pointerReleased) frame.releasePointerCapture() else frame.requestPointerCapture()
                    return true
                }
            }
            val action = k.key(event)
            if (action != null) {
                if (action in setOf("mic", "sound", "picture", "mini", "stats")) perform(action)
                send(); return true
            }
        }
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

    // A controller connected or removed during the stream: the player layer and the motion follow.
    private val devices = object : android.hardware.input.InputManager.InputDeviceListener {
        override fun onInputDeviceAdded(id: Int) { pushState(); startPadMotion() }
        override fun onInputDeviceRemoved(id: Int) { pushState(); startPadMotion() }
        override fun onInputDeviceChanged(id: Int) {}
    }
    override fun onStart() { super.onStart(); (getSystemService(INPUT_SERVICE) as android.hardware.input.InputManager).registerInputDeviceListener(devices, null) }

    /** As chiaki-ng's own player: stop and free the session before the surface goes away. */
    private fun shutdown() {
        stopping = true
        runCatching { wifiLock?.release() }; wifiLock = null
        mic.stop(); phoneAim?.stop(); padMotion?.stop()
        runCatching { (getSystemService(INPUT_SERVICE) as android.hardware.input.InputManager).unregisterInputDeviceListener(devices) }
        OrbitNative.uninstall()
        val ending = session ?: return
        session = null
        // chiaki-ng can hold its session lock for seconds while connecting; never wait for it on
        // the main thread (that was an ANR on Stop).
        Thread({
            runCatching { ending.stop() }
            runCatching { ending.dispose() }
            runCatching { OrbitNative.micStop() }
        }, "orbit-stop").start()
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
        decay.removeCallbacksAndMessages(null)
        // Each stream has its own page over the video: free it, or every stream would keep one.
        gone = true
        runCatching {
            overlay.removeJavascriptInterface("OrbitAndroid")
            frame.removeView(overlay)
            overlay.stopLoading(); overlay.destroy()
        }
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
            screenButtons = state.buttons
            screenTouches = state.touches
            runOnUiThread { touch = mergeTouch(state); send() }
        }

        @JavascriptInterface fun command(name: String) { runOnUiThread { this@PlayerActivity.perform(name) } }

        @JavascriptInterface fun text(value: String, done: Boolean) {
            if (ptr == 0L) return
            OrbitNative.keyboardText(ptr, value)
            if (done) { OrbitNative.keyboardAccept(ptr); typing = false }
        }

        @JavascriptInterface fun vibrate(ms: Int) {
            @Suppress("DEPRECATION")
            (getSystemService(VIBRATOR_SERVICE) as? android.os.Vibrator)?.vibrate(ms.toLong().coerceIn(1, 200))
        }

        /** Edit layout in the player: kept for this stream and saved as the Controls screen saves it. */
        @JavascriptInterface fun layout(json: String) {
            if (json.isEmpty()) return
            val layout = JSONObject(json)
            settings.put("touch_layout", layout)
            Thread {
                runCatching {
                    val c = java.net.URL(Orbit.origin + "/api/touch_layout").openConnection() as java.net.HttpURLConnection
                    c.requestMethod = "POST"; c.doOutput = true
                    c.setRequestProperty("Authorization", "Bearer " + Orbit.token)
                    c.setRequestProperty("Content-Type", "application/json")
                    c.outputStream.use { it.write(JSONObject().put("layout", layout).toString().toByteArray()) }
                    c.responseCode; c.disconnect()
                }
            }.start()
        }
    }
}

/** The local service's address and session token, shared by the app's screens. */
private const val MIC = 51

object Orbit {
    @Volatile var origin = ""
    @Volatile var token = ""
    @Volatile var activity: Activity? = null
}
