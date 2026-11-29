"""Validated playback preferences shared by the UI service and isolated engine."""
import sys

from .controls import default_keymap, default_pad, validate_keymap, validate_pad
from .helper import FlowError
from .i18n import tr

DEFAULTS = {"resolution": 720, "fps": 60, "bitrate": 10000, "reconnect": True,
            "codec": "h264", "hardware_decoding": True,
            "rumble": "normal", "triggers": True, "haptics": True, "sound": True, "picture": "fit",
            "keyboard": True, "remote_control": False, "power_off": False, "fullscreen": False,
            "mouse_aim": False, "mouse_sensitivity": 5, "keys": default_keymap(), "pad": default_pad(),
            # Android: the on-screen controller and aiming with the motion sensor.
            "touch": True, "touch_size": "medium", "touch_opacity": 50, "touch_vibrate": True, "touch_screen_pad": True,
            "touch_layout": {}, "motion_aim": False, "motion_sensitivity": 5}
CODECS = ("h264", "hevc")
RUMBLE = ("off", "weak", "normal", "strong")
# How the picture meets a window of another shape: all of it with black bars,
# filling the window with its edges cropped, or stretched to the window.
PICTURE = ("fit", "fill", "stretch")
TOUCH_SIZES = ("small", "medium", "large")
# The on-screen controller's parts that can be moved and resized in Edit layout.
TOUCH_PARTS = ("left_stick", "right_stick", "dpad", "face", "l1", "l2", "r1", "r2", "l3", "r3",
               "create", "options", "ps", "touchpad", "orbit")
RUMBLE_SCALE = {"off": 0.0, "weak": 0.5, "normal": 1.0, "strong": 2.0}
# Each platform's hardware video decoder in FFmpeg; the engine decodes in
# software when it is unavailable.
HARDWARE_DECODERS = {"android": "mediacodec", "darwin": "videotoolbox", "win32": "d3d11va", "linux": "vulkan"}


def defaults():
    return DEFAULTS | {"keys": default_keymap(), "pad": default_pad()}


def validate(value):
    if not isinstance(value, dict) or set(value) - set(DEFAULTS):
        raise FlowError("settings", tr("Invalid playback settings."))
    result = defaults() | value
    if (type(result["resolution"]) is not int or result["resolution"] not in (360, 540, 720, 1080)
            or type(result["fps"]) is not int or result["fps"] not in (30, 60)
            or type(result["bitrate"]) is not int or not 1000 <= result["bitrate"] <= 50000
            or type(result["reconnect"]) is not bool):
        raise FlowError("settings", tr("Choose 360–1080p, 30 or 60 fps, and 1–50 Mbps."))
    if result["codec"] not in CODECS or result["rumble"] not in RUMBLE:
        raise FlowError("settings", tr("Choose a supported video codec and rumble strength."))
    if result["picture"] not in PICTURE:
        raise FlowError("settings", tr("Choose fit, fill or stretch for the picture."))
    if any(type(result[name]) is not bool for name in ("hardware_decoding", "triggers", "haptics", "sound", "keyboard",
                                                  "remote_control", "mouse_aim", "power_off", "fullscreen")):
        raise FlowError("settings", tr("Invalid playback settings."))
    if type(result["mouse_sensitivity"]) is not int or not 1 <= result["mouse_sensitivity"] <= 10:
        raise FlowError("settings", tr("Choose a mouse sensitivity from 1 to 10."))
    if (type(result["touch"]) is not bool or type(result["touch_vibrate"]) is not bool
            or type(result["motion_aim"]) is not bool or type(result["touch_screen_pad"]) is not bool or result["touch_size"] not in TOUCH_SIZES):
        raise FlowError("settings", tr("Invalid playback settings."))
    if type(result["touch_opacity"]) is not int or not 20 <= result["touch_opacity"] <= 100:
        raise FlowError("settings", tr("Choose an opacity from 20 to 100%."))
    if type(result["motion_sensitivity"]) is not int or not 1 <= result["motion_sensitivity"] <= 10:
        raise FlowError("settings", tr("Choose a motion sensitivity from 1 to 10."))
    result["touch_layout"] = validate_touch_layout(result["touch_layout"])
    result["keys"] = validate_keymap(result["keys"])
    result["pad"] = validate_pad(result["pad"])
    return result


def validate_touch_layout(value):
    """Where Edit layout moved each part: its centre as a fraction of the screen (0–1) and
    its scale (0.5–2). A part left out stays where it comes."""
    if not isinstance(value, dict) or set(value) - set(TOUCH_PARTS):
        raise FlowError("settings", tr("Invalid playback settings."))
    result = {}
    for part, place in value.items():
        if (not isinstance(place, dict) or set(place) != {"x", "y", "scale"}
                or any(type(place[name]) not in (int, float) or isinstance(place[name], bool) for name in place)
                or not (0 <= place["x"] <= 1 and 0 <= place["y"] <= 1 and 0.5 <= place["scale"] <= 2)):
            raise FlowError("settings", tr("Invalid playback settings."))
        result[part] = {name: round(float(place[name]), 4) for name in ("x", "y", "scale")}
    return result


def hardware_decoder(platform=None):
    from .runtime import PLATFORM
    platform = platform or PLATFORM
    return next((name for prefix, name in HARDWARE_DECODERS.items() if platform.startswith(prefix)), "")


def native(value):
    from chiaki_py.lib import RumbleHapticsIntensity, Settings, VideoResolutionPreset, VideoFPSPreset
    from chiaki_py.lib.core.common import Codec
    value = validate(value)
    settings = Settings()
    resolution = getattr(VideoResolutionPreset, f'Resolution{value["resolution"]}p')
    codec = Codec.H265 if value["codec"] == "hevc" else Codec.H264
    # Apply both profiles so Chiaki's network classification cannot ignore the UI.
    for scope in ("local", "remote"):
        getattr(settings, f"set_resolution_{scope}_ps5")(resolution)
        getattr(settings, f"set_fps{scope}_ps5")(VideoFPSPreset(value["fps"]))
        getattr(settings, f"set_bitrate_{scope}_ps5")(value["bitrate"])
        getattr(settings, f"set_codec_{scope}_ps5")(codec)
    settings.set_hardware_decoder(hardware_decoder() if value["hardware_decoding"] else "")
    # Whether the engine turns the console's haptics into rumble when the
    # controller can't play them; the player scales every rumble itself.
    settings.set_rumble_haptics_intensity(RumbleHapticsIntensity.Off if value["rumble"] == "off"
                                          else RumbleHapticsIntensity.Normal)
    return settings
