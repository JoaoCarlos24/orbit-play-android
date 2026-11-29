#!/bin/sh
# The console: Remote Play stand-ins on loopback, as Orbit Link reaches the
# real ones, and the helper on its own port.
set -e
ip route replace default via "$GATEWAY"
python3 /tests/remote_play.py &
mkdir -p /tmp/console
export SF_TEST_ROOT=/tmp/console SF_TEST_ACCOUNT_SETUP=1
exec /away/console-helper
