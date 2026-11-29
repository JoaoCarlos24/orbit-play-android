#!/usr/bin/env bash
# Builds build/orbit-play.elf: the helper with Orbit Link's engine (../link)
# linked in, so one payload serves both. Runs in the PS5 build image
# (tools/Dockerfile.sdk) from ps5/ with the whole repository mounted.
set -euo pipefail
sdk=/opt/ps5-payload-sdk
# The Orbit Link server offered by default for play away from home.
export ORBIT_LINK_PUBLIC_SERVER=${ORBIT_LINK_PUBLIC_SERVER-https://link.orbitplay.dev}
bash ../link/ps5/build.sh build/link
mapfile -t link_flags < build/link/link-flags
# The Orbit Link adapters' syscall trampolines (build/link/platform-syscalls.o)
# also cover the *at calls the helper wraps, so every caller shares one set.
"$sdk/bin/prospero-clang" -std=c11 -O2 -Wall -Wextra -Werror \
  -Ipayload -Ilauncher -Ibuild/generated \
  payload/main.c payload/preparation.c payload/games.c payload/platform_ps5.c payload/live_ps5.c payload/cache_sync.c payload/permission_sync.c launcher/install.c launcher/platform_ps5.c \
  build/link/platform-*.o build/link/liblink_ps5.a \
  -o build/orbit-play.elf -lSceRegMgr -lSceUserService -lSceRemoteplay -lSceNetCtl \
  -Wl,--push-state,--no-as-needed -lSceIpmi -Wl,--pop-state -lSceAppInstUtil \
  "${link_flags[@]}" -Wl,--gc-sections -lpthread -ldl -lunwind
"$sdk/bin/prospero-strip" --strip-debug build/orbit-play.elf
python3 tools/check-elf.py build/orbit-play.elf
