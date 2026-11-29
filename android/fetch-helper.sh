#!/bin/sh
# The official PS5 helper of the release this fork is built on, checked against the
# checksum published in the upstream Payload Manager feed (payloads.json).
set -eu
VERSION=0.8.1
SHA256=80147c2c50c68911dd69015785d1096778deefff605b22128a80e5da3213a3f5
OUT="$(dirname "$0")/build/helper"
mkdir -p "$OUT"
if [ ! -f "$OUT/orbit-play.elf" ] || ! echo "$SHA256  $OUT/orbit-play.elf" | sha256sum -c - >/dev/null 2>&1; then
  curl -fsSL -o "$OUT/orbit-play.elf" "https://github.com/saawant12/orbit-play-ps5/releases/download/v$VERSION/orbit-play-$VERSION-ps5.elf"
fi
echo "$SHA256  $OUT/orbit-play.elf" | sha256sum -c -
printf '{\n  "sha256": "%s",\n  "version": "%s",\n  "hardware_verified": false\n}\n' "$SHA256" "$VERSION" > "$OUT/helper.json"
