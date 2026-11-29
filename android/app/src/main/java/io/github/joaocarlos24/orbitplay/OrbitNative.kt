package io.github.joaocarlos24.orbitplay

import com.metallic.chiaki.lib.Session

/** Orbit Play's own functions in libchiaki-jni.so (android/native/orbit-jni.c). */
object OrbitNative {
    init { System.loadLibrary("chiaki-jni") }

    /** What the PS5's text entry tells the player: 0 open, 1 text changed, 2 closed by the PS5. */
    interface KeyboardListener { fun onKeyboard(type: Int, text: String) }

    @JvmStatic external fun install(ptr: Long, listener: KeyboardListener, sound: Boolean)
    @JvmStatic external fun uninstall()
    @JvmStatic external fun setSound(on: Boolean)
    @JvmStatic external fun keyboardText(ptr: Long, text: String)
    @JvmStatic external fun keyboardAccept(ptr: Long)
    @JvmStatic external fun keyboardReject(ptr: Long)
    @JvmStatic external fun micStart(ptr: Long): Boolean
    @JvmStatic external fun micMute(ptr: Long, muted: Boolean)
    @JvmStatic external fun micFrame(pcm: ShortArray)
    @JvmStatic external fun micStop()
    /** gyro rad/s, accel in g, timestamp µs → gyro, accel and orientation as the PS5 takes them. */
    @JvmStatic external fun motion(gx: Float, gy: Float, gz: Float, ax: Float, ay: Float, az: Float, timestampUs: Long): FloatArray

    /** chiaki-jni's session object, whose first member is the ChiakiSession. */
    fun pointer(session: Session): Long =
        Session::class.java.getDeclaredField("nativePtr").apply { isAccessible = true }.getLong(session)
}
