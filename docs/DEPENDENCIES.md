# Dependency licences and corresponding source

Covers the beta gates "complete dependency licence review, including native
libraries inside wheels" and "complete corresponding-source inventory for
bundled third-party native libraries".

## How it is tracked

- **Per-library list:** `app/tools/native-inventory.py` runs during every
  platform build (`tools/package.py`) and writes
  `app/locks/native-<platform>.json`: each bundled native library with its
  package, exact version, licence, the files it ships and its exact source
  (download URL and checksum, or repository and commit), plus every Python
  package with its licence. Sources come from Homebrew on macOS, the Ubuntu
  source archive on Linux (`apt-get source --print-uris`), vcpkg's SBOM on
  Windows, and the pinned locks for the engine, FFmpeg and SDL.
- **Licence texts:** the same step copies each library's licence files into the
  app's `notices/native/<library>/`, next to the Python packages' licences.
- **Corresponding source:** `tools/source-bundle.py` reads the inventories of the
  platforms in a release and downloads, verifies and packs the exact source of
  every GPL, LGPL and AGPL component into
  `orbit-play-<version>-third-party-source.tar`, with `SOURCES.json` listing each
  file's SHA-256 and origin. `make release` adds it to every release.
  Where a licence offers a choice (for example `BSD-3-Clause OR GPL-2`), the
  permissive terms are used and no source is needed.
  `python3 tools/source-bundle.py <version> /dev/null --list` shows the
  components that need source; it lists 28 across all platforms.

## Licence position

- The app is **AGPL-3.0-only** because it links the AGPL-3.0-only `chiaki-py`
  and chiaki-ng engine. The PS5 helper is **GPL-3.0-or-later**. Orbit Link's
  engine and node are **GPL-3.0-or-later** and its server **AGPL-3.0-or-later**;
  `link/tools/notices.sh` lists its crates in `link/THIRD_PARTY_NOTICES.md`.
- GPL-2.0-or-later, GPL-3.0-or-later, LGPL and permissive (MIT, BSD, Apache-2.0,
  Zlib) components below can be combined with it. AGPL-3.0 section 13 permits
  combination with GPL-3.0 work; each part keeps its own licence.
- No GPL-2.0-only, proprietary or "non-free" FFmpeg components were found.
- Every release must offer the complete corresponding source of the GPL and LGPL
  components it ships, at the exact versions shipped, alongside the binaries.

## Native libraries in the macOS engine wheel (Apple Silicon)

`chiaki-py` 0.3.3+orbitplay.3 is built from pinned source (see
[native engine](NATIVE_ENGINE.md)). FFmpeg and SDL2 are built from pinned source
by `app/tools/build-deps.py` (see `app/locks/deps.json`); the rest are Homebrew
libraries. delocate copies all of them into the wheel: 102 libraries from these
packages. Homebrew versions are the installed versions used for the build.

| Homebrew package | Version | Licence | Libraries | Used for |
| --- | --- | --- | --- | --- |
| `abseil` | 20260817.0 | Apache-2.0 | 79 | protobuf runtime |
| FFmpeg, decode-only (`build-deps.py`) | 8.1.3 | LGPL-2.1-or-later | 4 | H.264/HEVC decoding, with VideoToolbox |
| `fftw` | 3.3.11 | GPL-2.0-or-later AND BSD-2-Clause | 1 | audio (haptics) processing |
| `fmt` | 12.1.0 | MIT | 1 | formatting |
| `gettext` | 1.0 | GPL-3.0-or-later AND LGPL-2.1-or-later | 1 | libintl (via libidn2) |
| `hidapi` | 0.15.0 | GPL-3.0-only OR BSD-3-Clause OR HIDAPI | 1 | controller HID access |
| `json-c` | 0.19 | MIT | 1 | JSON |
| `little-cms2` | 2.19.1 | MIT | 1 | colour management |
| `libevent` | 2.1.13 | BSD-3-Clause | 1 | networking |
| `libidn2` | 2.3.8 | (GPL-2.0-or-later OR LGPL-3.0-or-later) AND (Unicode-TOU AND Unicode-DFS-2016) AND GPL-3.0-or-later AND LGPL-2.1-or-later AND FSFAP-no-warranty-disclaimer | 1 | international domain names (via libcurl) |
| `libnghttp2` | 1.69.0 | MIT | 1 | HTTP/2 (via libcurl) |
| `libssh2` | 1.11.1_1 | BSD-3-Clause | 1 | SSH (via libcurl, unused) |
| `libunistring` | 1.4.2 | GPL-2.0-or-later OR LGPL-3.0-or-later | 1 | Unicode (via libidn2) |
| `miniupnpc` | 2.3.3 | BSD-3-Clause | 1 | UPnP |
| `openssl@3.6` | 3.6.5 | Apache-2.0 | 2 | TLS and crypto |
| `opus` | 1.6.1 | BSD-3-Clause | 1 | audio codec |
| `protobuf` | 36.2 | BSD-3-Clause | 2 | Remote Play protocol messages |
| SDL2 (`build-deps.py`) | 2.32.10 | Zlib | 1 | SDL2 (chiaki-ng) |
| `vulkan-loader` | 1.4.357.0 | Apache-2.0 | 1 | Vulkan loader |

## Other platforms

- **Linux (x64 and arm64):** built in Ubuntu 24.04 Docker images; auditwheel
  bundles 59 libraries per architecture into the wheel: the decode-only FFmpeg
  (avcodec, avformat, avutil, swscale) plus Ubuntu packages, including X11/xcb,
  OpenSSL, Opus, SDL2, protobuf and Vulkan. FFmpeg's Vulkan video decoder is
  compiled against pinned [Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers)
  1.4.321 (Apache-2.0 OR MIT, header-only; Ubuntu's are older than FFmpeg 8.1
  needs), so no further library ships. The AppImage relies on the
  distribution's GL, fontconfig, NSS and X11 basics, and on its GPU driver for
  hardware decoding.
- **Windows x64:** built in a Windows VM with vcpkg's release-only triplet, which
  links most dependencies statically. delvewheel bundles 15 DLLs: the decode-only
  FFmpeg (avcodec, avutil, swscale), libplacebo, SDL2, OpenSSL, Opus, libevent,
  fmt, json-c, libssh2, miniupnpc, Vulkan loader, zlib and Microsoft's C++ runtime
  (`msvcp140`, redistributable under Visual Studio's licence terms).
- **Intel Mac:** deferred past the first beta, so no inventory yet.

PyQt6, Qt WebEngine and the other Python packages are listed with their licences
in each build's `notices/dependencies.json`. PyQt6 is GPL-3.0 (or commercial),
compatible with the app's AGPL-3.0. SDL3 for controllers comes from the PySDL3
release pinned in `app/locks/` (Zlib).

## Findings

1. **Resolved: FFmpeg no longer pulls in encoders.** Homebrew's FFmpeg was a
   GPL-3.0-or-later build with x264, x265, SVT-AV1, LAME, dav1d and libvpx. The
   engine now uses a pinned decode-only FFmpeg (H.264/HEVC decoders, no encoders,
   LGPL) on macOS, Linux and Windows. On macOS that removed seven libraries.
2. **Source must match installed versions, not current formulae.** Several
   installed versions differ from Homebrew's current source URL (for example
   dav1d 1.5.3 installed while the formula now points to 1.5.4). The release
   source bundle must fetch each package at the version actually shipped.
3. **Resolved: SDL2 is pinned.** Homebrew's `sdl2` formula now installs
   `sdl2-compat`, so macOS builds use SDL2 2.32.10 from pinned source.
4. **Builds depend on the build machine's Homebrew state.** Two Macs can produce
   different bundles. Pinning dependency sources would make releases repeatable.

## Open items before a public release

- [x] Use a decode-only FFmpeg build (finding 1).
- [x] Release step that downloads the exact source of every bundled GPL, LGPL and
      AGPL component and publishes it with the release (`tools/source-bundle.py`).
- [x] Per-library list with version, licence and source for macOS, Linux and
      Windows (`app/locks/native-<platform>.json`); licence texts ship in the app.
- [x] Qt (LGPL-3.0, about 1 GB of source): releases point to the exact official
      Qt source download with a written offer, in the third-party source bundle's
      README (project decision). `--include-qt` would attach the archive instead.
- [ ] Generate the Intel Mac inventory with its build (deferred past the first beta).
- [x] Ship the notices of the third-party code inside Qt and Qt WebEngine's
      Chromium. The wheels carry only Qt's LGPL text and Qt WebEngine has no
      `chrome://credits`, so `app/tools/qt-notices.py` generates
      `app/licenses/qt-<version>-notices.txt` from the exact Qt release (482
      components for 6.11.2); every build ships it. Rerun it when Qt changes.
