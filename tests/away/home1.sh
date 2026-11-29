#!/bin/sh
# Takes the computer off its home network (down) or back on it (up).
set -e
interface=$(ip -o -4 addr show | awk '$4 ~ /^172\.31\.1\./ {print $2}')
ip link set "$interface" "$1"
