#!/usr/bin/env bash
# Play away from home end to end in Docker; no console needed.
#   KEEP=1 ./run.sh    leave the containers running afterwards
set -euo pipefail
cd "$(dirname "$0")"
repo=$(cd ../.. && pwd)
mkdir -p .out/bin
dc() { docker compose "$@"; }
cleanup() {
  dc logs --no-color > .out/compose.log 2>&1 || true
  [[ "${KEEP:-0}" == 1 ]] || dc down -v --remove-orphans > /dev/null 2>&1 || true
}
trap cleanup EXIT

# The helper (mock PS5 platform, listening on its real port) with the real
# Orbit Link engine, and the computer node, built for Linux.
make -s -C "$repo/ps5" build/generated/version.h build/generated/web.h
docker run --rm -v "$repo:/src:ro" -v "$PWD/.out/bin:/out" -v orbit-play-cargo:/usr/local/cargo/registry \
  -v orbit-play-away-target:/target -e CARGO_TARGET_DIR=/target -e ORBIT_LINK_PUBLIC_SERVER=http://11.77.0.10:8080 \
  rust:1.95.0-slim-trixie bash -c '
    set -euo pipefail
    cargo build -q --release --locked --manifest-path /src/link/Cargo.toml -p link-ps5 -p link-node
    cd /src/ps5
    cc -std=c11 -D_GNU_SOURCE -O2 -Wall -Wextra -Werror -DSF_TEST -DSF_TEST_ANY -DSF_LIVE_TTL=2 -Ibuild/generated -pthread \
      payload/main.c payload/preparation.c payload/games.c payload/platform_mock.c /target/release/liblink_ps5.a -ldl -lm -o /out/console-helper
    install -m 0755 /target/release/orbit-link-node /out/orbit-link-node'

dc build -q
dc up -d
# The trust code of the helper's latest start, from its notifications.
trust_code() {
  local code="" since=$1
  for _ in $(seq 100); do
    code=$(dc logs --since "$since" console 2>/dev/null | grep -o "with code [0-9]\{6\}" | grep -o "[0-9]\{6\}" | tail -1 || true)
    [[ -n $code ]] && { echo "$code"; return; }
    sleep 0.2
  done
  echo "the console helper did not start" >&2; exit 1
}

echo "=== at home"
dc exec -T computer python3 /tests/scenario.py home "$(trust_code 0)"
echo "=== the PS5 restarts its helper (new trust code), and the computer leaves the home network"
started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
dc restart console > /dev/null
trust_code "$started" > .out/new-code
dc exec -T computer sh /tests/home1.sh down
dc exec -T computer python3 /tests/scenario.py away
echo "=== away on a strict carrier network (a new port for every destination)"
dc exec -T router2 sh /tests/router.sh carrier
dc exec -T computer python3 /tests/scenario.py away
echo "=== away on a carrier that picks every port at random"
dc exec -T router2 sh /tests/router.sh symmetric
dc exec -T computer python3 /tests/scenario.py away
echo "=== home again"
dc exec -T computer sh /tests/home1.sh up
dc exec -T computer python3 /tests/scenario.py back "$(cat .out/new-code)"
# Still behind the carrier that picks every port at random: the hardest network for a new computer.
echo "=== set up from anywhere: a computer that was never on the console's network (random ports)"
dc exec -T computer sh /tests/home1.sh down
away_code=$(dc exec -T console python3 /tests/away_code.py)
dc exec -T computer python3 /tests/scenario.py anywhere "$away_code" "$(cat .out/new-code)"
dc exec -T computer python3 /tests/scenario.py anywhere-again
echo "=== play away from home: all steps passed"
