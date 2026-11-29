#!/bin/sh
# Everything the native build needs that is not in the repository: chiaki-ng's submodules, its
# dependencies from git (the build host may not reach their tarball hosts), OpenSSL 1.1.1w built
# for arm64, protoc, the PS5 helper and Orbit Link's node.
set -eu
cd "$(dirname "$0")"
NDK="${ANDROID_NDK_HOME:-/opt/android-sdk/ndk/28.2.13676358}"
git -C .. submodule update --init android/third-party/chiaki-ng
git -C third-party/chiaki-ng submodule update --init --depth 1 third-party/nanopb third-party/jerasure third-party/gf-complete third-party/curl
mkdir -p build/native-deps && cd build/native-deps
[ -d openssl-1.1.1w ] || git clone -q --depth 1 --branch OpenSSL_1_1_1w https://github.com/openssl/openssl openssl-1.1.1w
[ -d json-c ] || git clone -q --depth 1 --branch json-c-0.17-20230812 https://github.com/json-c/json-c json-c
[ -d opus ] || git clone -q --depth 1 --branch v1.5.2 https://github.com/xiph/opus opus
[ -d miniupnp ] || git clone -q --depth 1 --branch miniupnpc_2_2_8 https://github.com/miniupnp/miniupnp miniupnp
if [ ! -f openssl-arm64/lib/libcrypto.a ]; then
  (cd openssl-1.1.1w && ANDROID_NDK_HOME="$NDK" PATH="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin:$PATH" \
    ./Configure android-arm64 no-shared no-tests -D__ANDROID_API__=26 --prefix="$PWD/../openssl-arm64" >/dev/null \
    && PATH="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin:$PATH" make -j4 >/dev/null && make install_sw >/dev/null)
fi
cd ../..
command -v protoc >/dev/null || { pip install -q grpcio-tools && printf '#!/bin/sh\nexec python3 -m grpc_tools.protoc "$@"\n' > /usr/local/bin/protoc && chmod +x /usr/local/bin/protoc; }
./fetch-helper.sh
./build-link-node.sh
