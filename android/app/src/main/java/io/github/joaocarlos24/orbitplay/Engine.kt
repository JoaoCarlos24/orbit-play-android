package io.github.joaocarlos24.orbitplay

import android.content.Context
import android.content.Intent
import android.util.Base64
import android.util.Log
import com.metallic.chiaki.lib.ChiakiLog
import com.metallic.chiaki.lib.Regist
import com.metallic.chiaki.lib.RegistEventCanceled
import com.metallic.chiaki.lib.RegistEventFailed
import com.metallic.chiaki.lib.RegistEventSuccess
import com.metallic.chiaki.lib.RegistInfo
import com.metallic.chiaki.lib.Target
import org.json.JSONObject
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/**
 * The Android stand-in for the desktop's engine worker (app/orbit_play/engine.py). The service
 * drives it exactly as it drives that process (orbit_play/android.py wraps it in a Popen-like
 * object): one request line in, the same markers out, an exit code at the end.
 *   register: pairs with Chiaki's registration and prints the registration as JSON
 *   stream:   opens PlayerActivity, prints ORBIT_PLAY_CONNECTED / ORBIT_PLAY_LOGIN_PIN:n /
 *             ORBIT_PLAY_QUIT:n, and reads LOGIN_PIN:nnnn lines for the profile's passcode
 */
class EngineProcess(private val context: Context) {
    private val lines = LinkedBlockingQueue<String>()
    private val errors = StringBuilder()
    @Volatile private var code: Int? = null
    private var request: JSONObject? = null
    private var regist: Regist? = null
    @Volatile var player: PlayerActivity? = null

    fun write(text: String) {
        for (line in text.split('\n')) {
            if (line.isBlank()) continue
            if (request == null) start(JSONObject(line)) else player?.input(line.trim()) ?: pendingInput.add(line.trim())
        }
    }
    val pendingInput = mutableListOf<String>()

    /** The next output line, "" when none came within the wait, or null once the worker ended. */
    fun readLine(waitMs: Int): String? {
        val line = lines.poll(waitMs.toLong(), TimeUnit.MILLISECONDS)
        if (line == EOF) { lines.put(EOF); return null }
        return line ?: if (code != null && lines.isEmpty()) null else ""
    }

    fun errors(): String = synchronized(errors) { errors.toString() }
    fun exitCode(): Int = code ?: RUNNING
    fun terminate() {
        regist?.stop()
        player?.runOnUiThread { player?.finish() } ?: exit(-15)
    }

    fun emit(line: String) = lines.put(line)
    fun error(line: String) = synchronized(errors) { errors.append(line).append('\n') }
    fun exit(value: Int) {
        if (code != null) return
        code = value
        lines.put(EOF)
        if (current === this) current = null
    }

    private fun start(req: JSONObject) {
        request = req
        when (req.optString("action")) {
            "register" -> register(req)
            "stream" -> {
                current = this
                // Opened over the app's own screen, in its task, as the desktop opens its player window.
                val from = Orbit.activity ?: context
                val intent = Intent(from, PlayerActivity::class.java).putExtra("request", req.toString())
                if (from !is android.app.Activity) intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                from.startActivity(intent)
            }
            else -> { error("ORBIT_PLAY_ENGINE_ERROR"); exit(1) }
        }
    }

    private fun register(req: JSONObject) {
        try {
            val host = req.getString("host")
            val info = RegistInfo(Target.PS5_1, host, false, null,
                Base64.decode(req.getString("account_id"), Base64.DEFAULT), req.getString("pin").toInt())
            // Native log lines can hold registration material: keep only the two numeric fields
            // the service reads, as the desktop worker does.
            val log = ChiakiLog(ChiakiLog.Level.ERROR.value) { _, text ->
                Regex("Regist received HTTP code ([1-5][0-9]{2})").find(text)?.let { error("ORBIT_PLAY_REGISTRATION_HTTP:" + it.groupValues[1]) }
                Regex("Application Reason: 0x([0-9a-fA-F]{1,8})").find(text)?.let {
                    error("ORBIT_PLAY_REGISTRATION_REASON:" + it.groupValues[1].lowercase().padStart(8, '0'))
                }
            }
            regist = Regist(info, log) { event ->
                when (event) {
                    is RegistEventSuccess -> {
                        val h = event.host
                        emit(JSONObject()
                            .put("target", "PS5_1").put("host", host)
                            .put("regist_key", hex(h.rpRegistKey)).put("morning", hex(h.rpKey))
                            .put("rp_key_type", h.rpKeyType.toLong()).put("nickname", h.serverNickname)
                            .put("server_mac", hex(h.serverMac)).put("ap_ssid", h.apSsid).put("ap_bssid", h.apBssid)
                            .put("ap_key", h.apKey).put("ap_name", h.apName).toString())
                        exit(0)
                    }
                    is RegistEventFailed -> { error("ORBIT_PLAY_REGISTRATION_FAILED"); exit(1) }
                    is RegistEventCanceled -> { error("ORBIT_PLAY_REGISTRATION_FAILED"); exit(1) }
                }
                // Freed off the native thread that called back: freeing joins that thread.
                Thread { regist?.dispose() }.start()
            }
        } catch (error: Throwable) {
            Log.e("OrbitPlay", "Registration did not start", error)
            error("ORBIT_PLAY_ENGINE_ERROR"); exit(1)
        }
    }

    companion object {
        const val RUNNING = -999
        private const val EOF = "\u0000EOF"
        @Volatile var current: EngineProcess? = null
        fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }
        fun unhex(text: String) = ByteArray(text.length / 2) { text.substring(it * 2, it * 2 + 2).toInt(16).toByte() }
    }
}

/** What Python's orbit_play.android sees as `native`. */
class NativeBridge(private val context: Context) {
    fun open_engine(): EngineProcess = EngineProcess(context.applicationContext)
    fun controller_state(): String = Controllers.state(context).toString()
    fun rumble() = Controllers.rumble(context)
}
