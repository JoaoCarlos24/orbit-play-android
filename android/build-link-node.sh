#!/bin/sh
# Orbit Link's computer node (../link, GPL-3.0-or-later) for Android arm64, packaged as a native
# library so Android lets the app run it (apps may only execute files from their library folder).
set -eu
NDK="${ANDROID_NDK_HOME:-/opt/android-sdk/ndk/28.2.13676358}/toolchains/llvm/prebuilt/linux-x86_64/bin"
cd "$(dirname "$0")/../link"
rustup target add aarch64-linux-android >/dev/null
CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$NDK/aarch64-linux-android26-clang" \
CC_aarch64_linux_android="$NDK/aarch64-linux-android26-clang" AR_aarch64_linux_android="$NDK/llvm-ar" \
  cargo build --release --locked -p link-node --target aarch64-linux-android
mkdir -p ../android/build/jniLibs/arm64-v8a
cp target/aarch64-linux-android/release/orbit-link-node ../android/build/jniLibs/arm64-v8a/liborbit-link-node.so
