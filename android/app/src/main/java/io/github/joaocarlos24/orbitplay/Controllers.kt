package io.github.joaocarlos24.orbitplay

import android.content.Context
import android.hardware.input.InputManager
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import com.metallic.chiaki.lib.ControllerState
import org.json.JSONArray
import org.json.JSONObject

/**
 * Physical controllers through Android's InputDevice: which one is connected, what kind (a Sony
 * controller has its own touchpad; others get the screen as one), and its buttons and sticks
 * mapped to the PS5's, by position as Android reports them (south = cross, east = circle…).
 */
object Controllers {
    const val SONY = 0x054C
    const val MICROSOFT = 0x045E
    const val NINTENDO = 0x057E

    fun gamepad(context: Context): InputDevice? {
        val manager = context.getSystemService(Context.INPUT_SERVICE) as InputManager
        return manager.inputDeviceIds.asSequence().mapNotNull { manager.getInputDevice(it) }
            .filter { !it.isVirtual && (it.sources and InputDevice.SOURCE_GAMEPAD == InputDevice.SOURCE_GAMEPAD ||
                it.sources and InputDevice.SOURCE_JOYSTICK == InputDevice.SOURCE_JOYSTICK) }
            .sortedByDescending { it.vendorId == SONY }.firstOrNull()
    }

    fun kind(device: InputDevice?) = when (device?.vendorId) {
        null -> ""
        SONY -> if (device.productId in setOf(0x0CE6, 0x0DF2)) "ps5" else "ps4"
        MICROSOFT -> "xbox"
        NINTENDO -> "switch"
        else -> "other"
    }

    /** What the player page needs: connected, kind, and whether it has a touchpad of its own. */
    fun describe(context: Context): JSONObject {
        val device = gamepad(context)
        val kind = kind(device)
        return JSONObject().put("connected", device != null).put("kind", kind)
            .put("touchpad", kind == "ps5" || kind == "ps4").put("name", device?.name ?: "")
    }

    // The Controls screen's live view (orbit_play.android.AndroidProbe reads this).
    @Volatile var held: Set<String> = emptySet()
    @Volatile var sticks = arrayOf(floatArrayOf(0f, 0f), floatArrayOf(0f, 0f))
    @Volatile var triggers = floatArrayOf(0f, 0f)

    fun state(context: Context): JSONObject {
        val device = gamepad(context)
        val kind = kind(device)
        val out = JSONObject().put("connected", device != null)
        if (device == null) return out
        val wireless = device.descriptor?.let { !it.contains("usb", ignoreCase = true) } ?: true
        out.put("name", device.name).put("kind", kind).put("connection", if (wireless) "wireless" else "usb")
            .put("rumble", vibrator(context, device) != null)
            .put("sticks", JSONArray().put(JSONArray().put(sticks[0][0]).put(sticks[0][1])).put(JSONArray().put(sticks[1][0]).put(sticks[1][1])))
            .put("triggers", JSONArray().put(triggers[0]).put(triggers[1]))
            .put("buttons", JSONArray(held.toList()))
        if (kind == "ps5" || kind == "ps4") out.put("labels", JSONObject().put("south", "✕").put("east", "○").put("west", "□").put("north", "△"))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val battery = device.batteryState
            if (battery.isPresent) out.put("battery", (battery.capacity * 100).toInt())
        }
        return out
    }

    private fun vibrator(context: Context, device: InputDevice?): Vibrator? {
        val own = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) device?.vibratorManager?.defaultVibrator
                  else @Suppress("DEPRECATION") device?.vibrator
        return own?.takeIf { it.hasVibrator() }
    }

    fun rumble(context: Context, strength: Float = 1f, ms: Long = 300) {
        val vibrator = vibrator(context, gamepad(context)) ?: return
        val amplitude = (255 * strength).toInt().coerceIn(1, 255)
        vibrator.vibrate(VibrationEffect.createOneShot(ms, amplitude))
    }

    /** Rumble from the PS5: left and right motors 0–255, scaled by the Rumble setting. */
    fun rumble(context: Context, left: Int, right: Int, scale: Float) {
        val level = (maxOf(left, right) * scale).toInt().coerceIn(0, 255)
        val device = gamepad(context)
        val vibrator = vibrator(context, device) ?: return
        if (level == 0) vibrator.cancel() else vibrator.vibrate(VibrationEffect.createOneShot(200, level.coerceAtLeast(1)))
    }

    // ---- Reading the controller during a stream.
    private val BUTTONS = mapOf(
        KeyEvent.KEYCODE_BUTTON_A to ("south" to ControllerState.BUTTON_CROSS),
        KeyEvent.KEYCODE_BUTTON_B to ("east" to ControllerState.BUTTON_MOON),
        KeyEvent.KEYCODE_BUTTON_X to ("west" to ControllerState.BUTTON_BOX),
        KeyEvent.KEYCODE_BUTTON_Y to ("north" to ControllerState.BUTTON_PYRAMID),
        KeyEvent.KEYCODE_BUTTON_L1 to ("left_shoulder" to ControllerState.BUTTON_L1),
        KeyEvent.KEYCODE_BUTTON_R1 to ("right_shoulder" to ControllerState.BUTTON_R1),
        KeyEvent.KEYCODE_BUTTON_THUMBL to ("left_stick" to ControllerState.BUTTON_L3),
        KeyEvent.KEYCODE_BUTTON_THUMBR to ("right_stick" to ControllerState.BUTTON_R3),
        KeyEvent.KEYCODE_BUTTON_START to ("start" to ControllerState.BUTTON_OPTIONS),
        KeyEvent.KEYCODE_BUTTON_SELECT to ("back" to ControllerState.BUTTON_SHARE),
        KeyEvent.KEYCODE_BUTTON_MODE to ("guide" to ControllerState.BUTTON_PS),
        KeyEvent.KEYCODE_DPAD_UP to ("dpad_up" to ControllerState.BUTTON_DPAD_UP),
        KeyEvent.KEYCODE_DPAD_DOWN to ("dpad_down" to ControllerState.BUTTON_DPAD_DOWN),
        KeyEvent.KEYCODE_DPAD_LEFT to ("dpad_left" to ControllerState.BUTTON_DPAD_LEFT),
        KeyEvent.KEYCODE_DPAD_RIGHT to ("dpad_right" to ControllerState.BUTTON_DPAD_RIGHT),
    )
    /** The PS5 input each controller button sends, from the Controls screen (settings "pad"). */
    private val ACTION_BITS = mapOf(
        "cross" to ControllerState.BUTTON_CROSS, "circle" to ControllerState.BUTTON_MOON,
        "square" to ControllerState.BUTTON_BOX, "triangle" to ControllerState.BUTTON_PYRAMID,
        "up" to ControllerState.BUTTON_DPAD_UP, "down" to ControllerState.BUTTON_DPAD_DOWN,
        "left" to ControllerState.BUTTON_DPAD_LEFT, "right" to ControllerState.BUTTON_DPAD_RIGHT,
        "l1" to ControllerState.BUTTON_L1, "r1" to ControllerState.BUTTON_R1,
        "l3" to ControllerState.BUTTON_L3, "r3" to ControllerState.BUTTON_R3,
        "options" to ControllerState.BUTTON_OPTIONS, "create" to ControllerState.BUTTON_SHARE,
        "ps" to ControllerState.BUTTON_PS, "touchpad" to ControllerState.BUTTON_TOUCHPAD,
    )
    fun actionBit(action: String?): UInt = ACTION_BITS[action] ?: 0U
    fun touchActionBits(names: Iterable<String>): UInt = names.fold(0U) { acc, n -> acc or actionBit(n) }

    class Pad(private val layout: JSONObject?) {
        val state = ControllerState()
        private val pressed = mutableSetOf<String>()

        private fun bitFor(button: String, default: UInt): UInt {
            val action = layout?.optString(button, "\u0000") ?: "\u0000"
            return if (action == "\u0000") default else actionBit(action)
        }

        fun key(event: KeyEvent): Boolean {
            val (name, bit) = BUTTONS[event.keyCode] ?: return false
            if (event.source and InputDevice.SOURCE_GAMEPAD != InputDevice.SOURCE_GAMEPAD &&
                event.source and InputDevice.SOURCE_DPAD != InputDevice.SOURCE_DPAD) return false
            if (event.action == KeyEvent.ACTION_DOWN) pressed += name else if (event.action == KeyEvent.ACTION_UP) pressed -= name
            rebuild(); return true
        }

        fun motion(event: MotionEvent): Boolean {
            if (event.source and InputDevice.SOURCE_JOYSTICK != InputDevice.SOURCE_JOYSTICK) return false
            fun axis(a: Int) = event.getAxisValue(a)
            val lx = axis(MotionEvent.AXIS_X); val ly = axis(MotionEvent.AXIS_Y)
            val rx = axis(MotionEvent.AXIS_Z); val ry = axis(MotionEvent.AXIS_RZ)
            val l2 = maxOf(axis(MotionEvent.AXIS_LTRIGGER), axis(MotionEvent.AXIS_BRAKE))
            val r2 = maxOf(axis(MotionEvent.AXIS_RTRIGGER), axis(MotionEvent.AXIS_GAS))
            state.leftX = (lx * 32767).toInt().toShort(); state.leftY = (ly * 32767).toInt().toShort()
            state.rightX = (rx * 32767).toInt().toShort(); state.rightY = (ry * 32767).toInt().toShort()
            state.l2State = (l2 * 255).toInt().coerceIn(0, 255).toUByte(); state.r2State = (r2 * 255).toInt().coerceIn(0, 255).toUByte()
            sticks = arrayOf(floatArrayOf(lx, ly), floatArrayOf(rx, ry)); triggers = floatArrayOf(l2, r2)
            // The hat is the d-pad on many controllers.
            val hx = axis(MotionEvent.AXIS_HAT_X); val hy = axis(MotionEvent.AXIS_HAT_Y)
            for ((name, on) in listOf("dpad_left" to (hx < -.5f), "dpad_right" to (hx > .5f), "dpad_up" to (hy < -.5f), "dpad_down" to (hy > .5f))) {
                if (on) pressed += "hat_$name" else pressed -= "hat_$name"
            }
            rebuild(); return true
        }

        private fun rebuild() {
            var bits = 0U
            for (name in pressed) {
                val base = name.removePrefix("hat_")
                val default = BUTTONS.values.firstOrNull { it.first == base }?.second ?: 0U
                bits = bits or bitFor(base, default)
            }
            state.buttons = bits
            held = pressed.map { it.removePrefix("hat_") }.toSet()
        }
    }
}
