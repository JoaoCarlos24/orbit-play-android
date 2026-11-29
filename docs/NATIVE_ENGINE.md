# Native engine patch

Orbit Play builds `chiaki-py` **0.3.3+orbitplay.3** from upstream commit
`ddb263a7e720166f5e34601fb0a67bdd748ca285` (tag `v0.3.3`) with
[one patch](../app/patches/chiaki-py-0.3.3-orbitplay.patch):

- **Controller state.** It restores native controller initialization and
  initializes `input_block`. The upstream constructor left buttons, sticks,
  triggers, touch and motion state uninitialized; changing one button could send
  unrelated held inputs.
- **Controller feedback.** Upstream receives the console's rumble, adaptive
  trigger, intensity and haptics events but drops them. The patch reports rumble
  (`on_rumble`), trigger effects (`on_trigger_effects`) and the console's
  intensity setting (`on_dualsense_intensity`) to Python, which plays them through
  SDL. `connect_haptics()` plays haptics on a USB DualSense's four-channel audio
  device; otherwise they become rumble, as in chiaki-ng. A DualSense audio device
  set up as stereo is left alone, so haptics never reach its speaker.
- **Microphone.** `set_microphone_muted()` opens the system's default input on
  first use, Opus-encodes it on its own thread and sends it to the console.
- **Touchpad.** `start_touch()`, `set_touch()` and `stop_touch()` send finger
  positions, not just the touchpad click.
- **Event callbacks.** Python callbacks run after the event's lock is released,
  so another thread can unsubscribe while one runs, and a callback's exception is
  reported instead of unwinding through chiaki's threads. Subscriptions stay valid
  however many are added.

The existing public APIs are unchanged.

The [engine lock](../app/locks/engine.json) pins the source revision,
patch checksum, chiaki-ng revision and pybind11 revision. Build tools have their
own isolated environment. Nothing is compiled or downloaded during playback.

The same pinned source and patch are built on each platform; upstream's
prebuilt wheels cannot be used because they lack this fix. Each wheel bundles
its native libraries (delocate on macOS, auditwheel on Linux, delvewheel on
Windows) and is installed without dependencies, so upstream's CUDA extras for
Windows and Linux are never installed. Orbit Play uses the CPU frame path: the
platform's hardware decoder (VideoToolbox, D3D11VA or Vulkan) decodes when it can,
and frames are copied to system memory for display.

### macOS (Apple Silicon or Intel)

On a macOS 26+ build host, install native prerequisites:

```sh
brew install cmake ninja pkgconf protobuf openssl@3 fmt opus json-c miniupnpc \
  libevent speexdsp ffmpeg hidapi fftw little-cms2 vulkan-headers vulkan-loader sdl2
```

The engine requires real SDL2 (tested with 2.32.10). If the package manager supplies
`sdl2-compat`, build real SDL2 using the
[upstream macOS recipe](https://github.com/Rothen/chiaki-py/blob/v0.3.3/.github/workflows/build-macos.yml)
and set `ORBIT_PLAY_SDL2_PREFIX` to that SDL2 installation prefix. The setup script refuses the
compatibility shim rather than bundling it.

The app runs on macOS 15 and later. `tools/build-deps.py` and the setup script
build FFmpeg, SDL2, expat and the engine for macOS 15 (`MACOS_MINIMUM`), but
Homebrew's libraries and Python are built for the build Mac's own macOS.
Packaging (`app/tools/macos-compat.py`) therefore checks every native file in the
app against the macOS 15 SDK, which Command Line Tools and Xcode install as
`MacOSX15.sdk`, before marking it macOS 15; a file using anything that macOS
lacks stops the build.

Homebrew's `openssl@4` may be linked into its shared prefix; the setup script
builds against `openssl@3` regardless. Intel builds are deferred past the first
beta. [`app/packaging/macos/build-intel.sh`](../app/packaging/macos/build-intel.sh)
builds, tests and packages the Intel app under Rosetta, but it needs an x86_64
Homebrew in `/usr/local`, and Homebrew's installer no longer supports Intel or
Rosetta. Its dependencies need another source first, for example vcpkg as on
Windows.

### Linux (x64 or arm64)

Build in Docker with [`app/packaging/linux/Dockerfile`](../app/packaging/linux/Dockerfile),
which installs upstream's Ubuntu 24.04 package list and Python 3.14, then runs
`build.sh` to build the engine, test and package the AppImage. Docker's
`--platform linux/arm64` or `linux/amd64` selects the architecture.

### Windows (x64)

Use an x64 build environment: Visual Studio Build Tools with the C++ x64 tools,
LLVM (`clang-cl`), CMake, Ninja, Git, x64 Python 3.14 and
[vcpkg](https://github.com/microsoft/vcpkg) at `VCPKG_ROOT`, following
[upstream's Windows workflow](https://github.com/Rothen/chiaki-py/blob/v0.3.3/.github/workflows/build-windows.yml).
Run the setup from an x64 developer prompt. On Windows on ARM, the x64 tools and
Python run under emulation.

### Build

Run `make setup`, or rebuild only the engine in an existing environment:

```sh
app/.venv/bin/python app/tools/setup-engine.py
```

This verifies and patches the source, compiles the native module, builds a wheel
with the local version suffix, bundles its dynamic libraries,
installs it without changing other runtime dependencies, and runs the native
input regression. Build sources and wheels stay in ignored `.cache/` storage.
Packaging rejects the unpatched engine, and the relocated bundle checks the
patched version and that it can load without Homebrew or network access.

The regression constructs real native sessions using fake loopback registration
data but never starts a connection. With allocator poisoning enabled, the old
wheel produced phantom held buttons. The fixed wheel must start at zero, send
only Circle or Down when requested, and return to zero after release, focus-reset
or an extra release. Qt event handling has separate tests. Actual keyboard use,
physical controllers and extended gameplay still require console testing.

The patch is AGPL-3.0-only and travels in the combined project source archive.
Keep upstream licences, patched source revisions and native dependency notices
with any distribution; see [third-party notices](../app/THIRD_PARTY_NOTICES.md).
