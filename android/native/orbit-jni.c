// Orbit Play's additions to chiaki-ng's Android JNI library (linked into libchiaki-jni.so):
// the PS5's sound on and off, the microphone, the PS5's text entry and controller motion.
// chiaki-jni's session object starts with the ChiakiSession, so its pointer is used as one.
// SPDX-License-Identifier: AGPL-3.0-only
#include <jni.h>
#include <string.h>
#include <stdlib.h>
#include <stdbool.h>
#include <android/log.h>
#include <opus.h>
#include <chiaki/session.h>
#include <chiaki/audiosender.h>
#include <chiaki/orientation.h>
#include <chiaki/controller.h>
#include "chiaki-jni.h"

#define FCN(name) Java_io_github_joaocarlos24_orbitplay_OrbitNative_##name
#define TAG "OrbitPlay"

static ChiakiSession *current;
static ChiakiEventCallback chiaki_event_cb;
static void *chiaki_event_user;
static ChiakiAudioSink chiaki_audio_sink;
static volatile bool muted;
static jobject listener;
static jmethodID on_keyboard;

static void event_cb(ChiakiEvent *event, void *user)
{
	if(chiaki_event_cb)
		chiaki_event_cb(event, chiaki_event_user);
	int type = -1;
	switch(event->type)
	{
		case CHIAKI_EVENT_KEYBOARD_OPEN: type = 0; break;
		case CHIAKI_EVENT_KEYBOARD_TEXT_CHANGE: type = 1; break;
		case CHIAKI_EVENT_KEYBOARD_REMOTE_CLOSE: type = 2; break;
		default: return;
	}
	if(!listener)
		return;
	JNIEnv *env = attach_thread_jni();
	if(!env)
		return;
	const char *text = event->keyboard.text_str ? event->keyboard.text_str : "";
	jstring jtext = (*env)->NewStringUTF(env, text);
	(*env)->CallVoidMethod(env, listener, on_keyboard, (jint)type, jtext);
	(*env)->DeleteLocalRef(env, jtext);
	if((*env)->ExceptionCheck(env))
		(*env)->ExceptionClear(env);
}

static void audio_header_cb(ChiakiAudioHeader *header, void *user)
{
	if(chiaki_audio_sink.header_cb)
		chiaki_audio_sink.header_cb(header, chiaki_audio_sink.user);
}

static void audio_frame_cb(uint8_t *buf, size_t buf_size, void *user)
{
	// With the PS5's sound off the frames are not decoded at all, so nothing plays.
	if(!muted && chiaki_audio_sink.frame_cb)
		chiaki_audio_sink.frame_cb(buf, buf_size, chiaki_audio_sink.user);
}

JNIEXPORT void JNICALL FCN(install)(JNIEnv *env, jclass cls, jlong ptr, jobject java_listener, jboolean sound)
{
	ChiakiSession *session = (ChiakiSession *)ptr;
	current = session;
	muted = !sound;
	chiaki_event_cb = session->event_cb;
	chiaki_event_user = session->event_cb_user;
	session->event_cb = event_cb;
	session->event_cb_user = NULL;
	chiaki_audio_sink = session->audio_sink;
	ChiakiAudioSink sink = { .user = NULL, .header_cb = audio_header_cb, .frame_cb = audio_frame_cb };
	chiaki_session_set_audio_sink(session, &sink);
	if(listener)
		(*env)->DeleteGlobalRef(env, listener);
	listener = (*env)->NewGlobalRef(env, java_listener);
	jclass lc = (*env)->GetObjectClass(env, java_listener);
	on_keyboard = (*env)->GetMethodID(env, lc, "onKeyboard", "(ILjava/lang/String;)V");
}

JNIEXPORT void JNICALL FCN(uninstall)(JNIEnv *env, jclass cls)
{
	current = NULL;
	if(listener)
		(*env)->DeleteGlobalRef(env, listener);
	listener = NULL;
}

JNIEXPORT void JNICALL FCN(setSound)(JNIEnv *env, jclass cls, jboolean on)
{
	muted = !on;
}

JNIEXPORT void JNICALL FCN(keyboardText)(JNIEnv *env, jclass cls, jlong ptr, jstring text)
{
	const char *chars = (*env)->GetStringUTFChars(env, text, NULL);
	chiaki_session_keyboard_set_text((ChiakiSession *)ptr, chars);
	(*env)->ReleaseStringUTFChars(env, text, chars);
}

JNIEXPORT void JNICALL FCN(keyboardAccept)(JNIEnv *env, jclass cls, jlong ptr)
{
	chiaki_session_keyboard_accept((ChiakiSession *)ptr);
}

JNIEXPORT void JNICALL FCN(keyboardReject)(JNIEnv *env, jclass cls, jlong ptr)
{
	chiaki_session_keyboard_reject((ChiakiSession *)ptr);
}

// ---- Microphone: 48 kHz stereo 10 ms frames, Opus at the constant 40 bytes a frame the sender
// expects, as chiaki-ng's own desktop player encodes it.
#define MIC_RATE 48000
#define MIC_FRAME 480
static OpusEncoder *encoder;
static ChiakiAudioSender *sender;

JNIEXPORT jboolean JNICALL FCN(micStart)(JNIEnv *env, jclass cls, jlong ptr)
{
	ChiakiSession *session = (ChiakiSession *)ptr;
	if(!encoder)
	{
		int error;
		encoder = opus_encoder_create(MIC_RATE, 2, OPUS_APPLICATION_RESTRICTED_LOWDELAY, &error);
		if(error != OPUS_OK) { encoder = NULL; return JNI_FALSE; }
		opus_encoder_ctl(encoder, OPUS_SET_BITRATE(40 * 8 * MIC_RATE / MIC_FRAME));
		opus_encoder_ctl(encoder, OPUS_SET_VBR(0));
		opus_encoder_ctl(encoder, OPUS_SET_SIGNAL(OPUS_SIGNAL_MUSIC));
		opus_encoder_ctl(encoder, OPUS_SET_PHASE_INVERSION_DISABLED(1));
	}
	if(!sender)
	{
		sender = chiaki_audio_sender_new(session->log, session);
		if(!sender) return JNI_FALSE;
		chiaki_session_connect_microphone(session);
	}
	return JNI_TRUE;
}

JNIEXPORT void JNICALL FCN(micMute)(JNIEnv *env, jclass cls, jlong ptr, jboolean mic_muted)
{
	chiaki_session_toggle_microphone((ChiakiSession *)ptr, mic_muted);
}

JNIEXPORT void JNICALL FCN(micFrame)(JNIEnv *env, jclass cls, jshortArray pcm)
{
	if(!encoder || !sender)
		return;
	jsize n = (*env)->GetArrayLength(env, pcm);
	if(n < MIC_FRAME * 2)
		return;
	jshort *samples = (*env)->GetShortArrayElements(env, pcm, NULL);
	uint8_t out[256];
	int r = opus_encode(encoder, samples, MIC_FRAME, out, sizeof(out));
	(*env)->ReleaseShortArrayElements(env, pcm, samples, JNI_ABORT);
	if(r > 0)
		chiaki_audio_sender_opus_data(sender, out, (size_t)r);
}

JNIEXPORT void JNICALL FCN(micStop)(JNIEnv *env, jclass cls)
{
	if(sender) { chiaki_audio_sender_free(sender); sender = NULL; }
	if(encoder) { opus_encoder_destroy(encoder); encoder = NULL; }
}

// ---- Controller motion: Chiaki's own orientation tracker, as its desktop player feeds it.
static ChiakiOrientationTracker tracker;
static ChiakiAccelNewZero accel_zero;
static bool tracker_ready;

JNIEXPORT jfloatArray JNICALL FCN(motion)(JNIEnv *env, jclass cls, jfloat gx, jfloat gy, jfloat gz,
		jfloat ax, jfloat ay, jfloat az, jlong timestamp_us)
{
	if(!tracker_ready)
	{
		chiaki_orientation_tracker_init(&tracker);
		chiaki_accel_new_zero_set_inactive(&accel_zero, true);
		tracker_ready = true;
	}
	chiaki_orientation_tracker_update(&tracker, gx, gy, gz, ax, ay, az, &accel_zero, false, (uint32_t)timestamp_us);
	ChiakiControllerState state;
	chiaki_controller_state_set_idle(&state);
	chiaki_orientation_tracker_apply_to_controller_state(&tracker, &state);
	jfloat values[10] = { state.gyro_x, state.gyro_y, state.gyro_z, state.accel_x, state.accel_y, state.accel_z,
		state.orient_x, state.orient_y, state.orient_z, state.orient_w };
	jfloatArray result = (*env)->NewFloatArray(env, 10);
	(*env)->SetFloatArrayRegion(env, result, 0, 10, values);
	return result;
}
