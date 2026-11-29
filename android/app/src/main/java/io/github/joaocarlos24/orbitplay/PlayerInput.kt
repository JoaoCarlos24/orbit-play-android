package io.github.joaocarlos24.orbitplay

import android.annotation.SuppressLint
import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.view.InputDevice
import android.view.KeyEvent
import android.view.Surface
import android.view.WindowManager
import com.metallic.chiaki.lib.ControllerState
import org.json.JSONObject
import kotlin.math.abs

/** The microphone: 48 kHz mono from Android, sent as stereo 10 ms frames (orbit-jni.c encodes them). */
class Microphone {
    @Volatile private var running = false
    private var thread: Thread? = null

    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        if (running) return true
        val min = AudioRecord.getMinBufferSize(48000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val record = runCatching {
            AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, 48000, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(min, 480 * 2 * 4))
        }.getOrNull() ?: return false
        if (record.state != AudioRecord.STATE_INITIALIZED) { record.release(); return false }
        running = true
        record.startRecording()
        thread = Thread {
            val mono = ShortArray(480)
            val stereo = ShortArray(960)
            while (running) {
                var read = 0
                while (read < 480 && running) {
                    val n = record.read(mono, read, 480 - read)
                    if (n <= 0) break
                    read += n
                }
                if (read < 480) continue
                for (i in 0 until 480) { stereo[2 * i] = mono[i]; stereo[2 * i + 1] = mono[i] }
                OrbitNative.micFrame(stereo)
            }
            runCatching { record.stop() }
            record.release()
        }.apply { name = "orbit-mic"; start() }
        return true
    }

    /** Waits for the recording thread, so no frame reaches the encoder after micStop(). */
    fun stop() { running = false; thread?.let { runCatching { it.join(500) } }; thread = null }
}

/**
 * A Bluetooth or USB keyboard (and mouse buttons) with the layout from Controls (settings "keys"):
 * key names as app/orbit_play/controls.py writes them.
 */
class Keys(keys: JSONObject?) {
    private val owner = HashMap<String, String>()
    private val held = HashSet<String>()

    init {
        val map = keys ?: JSONObject()
        for (action in map.keys()) {
            val list = map.optJSONArray(action) ?: continue
            for (i in 0 until list.length()) owner[list.getString(i)] = action
        }
    }

    fun isKeyboard(event: KeyEvent): Boolean {
        val device = event.device ?: return false
        return device.keyboardType == InputDevice.KEYBOARD_TYPE_ALPHABETIC && !device.isVirtual &&
            event.source and InputDevice.SOURCE_GAMEPAD != InputDevice.SOURCE_GAMEPAD
    }

    /** The action a key press starts, or null. Commands (mic, sound…) are returned on key down only. */
    fun key(event: KeyEvent): String? {
        val name = name(event.keyCode) ?: return null
        val action = owner[name] ?: return null
        if (event.action == KeyEvent.ACTION_DOWN) { if (!held.add(action)) return null } else if (event.action == KeyEvent.ACTION_UP) held.remove(action)
        return if (event.action == KeyEvent.ACTION_DOWN) action else ""
    }

    fun mouse(button: String, down: Boolean): String? {
        val action = owner[button] ?: return null
        if (down) held.add(action) else held.remove(action)
        return if (down) action else ""
    }

    fun state(): ControllerState {
        val s = ControllerState()
        var bits = 0U
        for (action in held) bits = bits or Controllers.actionBit(action)
        s.buttons = bits
        if ("l2" in held) s.l2State = 255U
        if ("r2" in held) s.r2State = 255U
        fun axis(neg: String, pos: String): Short = when { neg in held && pos !in held -> -32767; pos in held && neg !in held -> 32767; else -> 0 }.toShort()
        s.leftX = axis("left_left", "left_right"); s.leftY = axis("left_up", "left_down")
        s.rightX = axis("right_left", "right_right"); s.rightY = axis("right_up", "right_down")
        return s
    }

    companion object {
        fun name(code: Int): String? = when (code) {
            in KeyEvent.KEYCODE_A..KeyEvent.KEYCODE_Z -> ('A' + (code - KeyEvent.KEYCODE_A)).toString()
            in KeyEvent.KEYCODE_0..KeyEvent.KEYCODE_9 -> ('0' + (code - KeyEvent.KEYCODE_0)).toString()
            KeyEvent.KEYCODE_DPAD_UP -> "Up"; KeyEvent.KEYCODE_DPAD_DOWN -> "Down"
            KeyEvent.KEYCODE_DPAD_LEFT -> "Left"; KeyEvent.KEYCODE_DPAD_RIGHT -> "Right"
            KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER -> "Enter"; KeyEvent.KEYCODE_SPACE -> "Space"
            KeyEvent.KEYCODE_ESCAPE -> "Escape"; KeyEvent.KEYCODE_DEL -> "Backspace"; KeyEvent.KEYCODE_TAB -> "Tab"
            KeyEvent.KEYCODE_SHIFT_LEFT, KeyEvent.KEYCODE_SHIFT_RIGHT -> "Shift"
            KeyEvent.KEYCODE_COMMA -> "Comma"; KeyEvent.KEYCODE_PERIOD -> "Period"; KeyEvent.KEYCODE_SLASH -> "Slash"
            KeyEvent.KEYCODE_SEMICOLON -> "Semicolon"; KeyEvent.KEYCODE_APOSTROPHE -> "Quote"
            KeyEvent.KEYCODE_LEFT_BRACKET -> "BracketLeft"; KeyEvent.KEYCODE_RIGHT_BRACKET -> "BracketRight"
            KeyEvent.KEYCODE_MINUS -> "Minus"; KeyEvent.KEYCODE_EQUALS -> "Equal"; KeyEvent.KEYCODE_BACKSLASH -> "Backslash"
            KeyEvent.KEYCODE_GRAVE -> "Backquote"; KeyEvent.KEYCODE_INSERT -> "Insert"; KeyEvent.KEYCODE_FORWARD_DEL -> "Delete"
            KeyEvent.KEYCODE_MOVE_HOME -> "Home"; KeyEvent.KEYCODE_MOVE_END -> "End"
            KeyEvent.KEYCODE_PAGE_UP -> "PageUp"; KeyEvent.KEYCODE_PAGE_DOWN -> "PageDown"
            in KeyEvent.KEYCODE_F3..KeyEvent.KEYCODE_F12 -> "F" + (3 + code - KeyEvent.KEYCODE_F3)
            KeyEvent.KEYCODE_F1 -> "F1"; KeyEvent.KEYCODE_F2 -> "F2"
            else -> null
        }
    }
}

/** Aiming with the device's own gyroscope (Controls → Aim with the motion sensor): turning it moves the right stick. */
class PhoneAim(private val context: Context, sensitivity: Int, private val changed: () -> Unit) : SensorEventListener {
    private val manager = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
    private val gain = 0.22f * sensitivity
    @Volatile var x: Short = 0; @Volatile var y: Short = 0

    fun start() { manager.getDefaultSensor(Sensor.TYPE_GYROSCOPE)?.let { manager.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME) } }
    fun stop() { manager.unregisterListener(this); x = 0; y = 0 }

    override fun onSensorChanged(event: SensorEvent) {
        @Suppress("DEPRECATION")
        val rotation = (context.getSystemService(Context.WINDOW_SERVICE) as WindowManager).defaultDisplay.rotation
        val (gx, gy) = event.values[0] to event.values[1]
        // Turning left/right is a rotation about the screen's vertical axis, tilting up/down about
        // its horizontal one; which device axes those are depends on how it is held.
        val (yaw, pitch) = when (rotation) {
            Surface.ROTATION_90 -> -gx to gy
            Surface.ROTATION_270 -> gx to -gy
            else -> -event.values[1] to event.values[0]
        }
        fun stick(v: Float): Short { val s = (-v * gain).coerceIn(-1f, 1f); return if (abs(s) < 0.03f) 0 else (s * 32767).toInt().toShort() }
        x = stick(yaw); y = stick(-pitch)
        changed()
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
}

/** A DualSense's (or DualShock 4's) own motion sensors (Android 12+), fed to the PS5 as its motion. */
class PadMotion(private val device: InputDevice, private val changed: (FloatArray) -> Unit) : SensorEventListener {
    private var gyro = floatArrayOf(0f, 0f, 0f)
    private var accel = floatArrayOf(0f, 9.81f, 0f)

    fun start(): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) return false
        val manager = device.sensorManager
        val g = manager.getDefaultSensor(Sensor.TYPE_GYROSCOPE) ?: return false
        manager.registerListener(this, g, SensorManager.SENSOR_DELAY_GAME)
        manager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)?.let { manager.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME) }
        return true
    }

    fun stop() { if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) device.sensorManager.unregisterListener(this) }

    override fun onSensorChanged(event: SensorEvent) {
        if (event.sensor.type == Sensor.TYPE_GYROSCOPE) gyro = event.values.copyOf(3) else { accel = event.values.copyOf(3); return }
        val g = 9.80665f
        changed(OrbitNative.motion(gyro[0], gyro[1], gyro[2], accel[0] / g, accel[1] / g, accel[2] / g, event.timestamp / 1000))
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
}
