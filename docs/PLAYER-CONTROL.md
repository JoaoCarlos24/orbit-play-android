# Controlling the player from other apps

Other apps and scripts on this computer can press the stream's controller
buttons and move its sticks, while you keep using another app. The player
window doesn't need focus, and nothing is sent through macOS Accessibility or
global keyboard events. Commands reach the PS5 through the same calls as the
player's keyboard controls.

Since 0.7.0 on Mac and Linux, and since 0.8.0 on Windows, where it has not yet
been tried on a stream. In tests on a PS5 from scripts, D-pad,
Cross, Circle and PS presses reached the console; the sticks and the triggers
haven't been checked on a console yet. The tests in
`app/tests/test_remote_control.py` use a stand-in for the PS5.

## The command

The app itself is the command: run its executable with `control` first. No
Python install is needed.

| Where Orbit Play is | Command |
|---|---|
| Mac | `"/Applications/Orbit Play.app/Contents/MacOS/OrbitPlay" control` |
| Linux | `/path/to/OrbitPlay-0.7.0-linux-x64.AppImage control` (or `-arm64`) |
| Windows | `& "C:\path\to\OrbitPlay\OrbitPlay.exe" control` in PowerShell |
| A source checkout | `python -m orbit_play control`, run in `app/` |

The examples below call it `orbit-player-control`. To use that name, add an
alias, such as
`alias orbit-player-control='"/Applications/Orbit Play.app/Contents/MacOS/OrbitPlay" control'`,
or, with Python 3 installed, copy `app/orbit_play/control.py` onto your PATH
under that name: it uses only Python's standard library.

## Turn it on

1. In Orbit Play, open the playback settings and tick **Let other apps on this
   computer control the player**, then save. It's off by default.
2. Start a stream. The player reads this setting when a stream starts, so stop
   and restart a stream that was already open.
3. Run `ORBIT_PLAY_STATE_DIR="$HOME/Library/Application Support/Orbit Play" orbit-player-control status`
   (on Linux the folder is `~/.config/orbit-play`, on Windows
   `%APPDATA%\Orbit Play`). It should reply
   `{"ok": true, ...}`. Every command needs its PS5 chosen this way, or with
   `--state-dir` (see Two PS5s at once); the examples below leave it out.

## Commands

```sh
orbit-player-control press cross            # press and release (100 ms)
orbit-player-control press circle 250       # hold for 250 ms, then release
orbit-player-control hold down              # hold until released
orbit-player-control hold r2 500            # hold for 500 ms, then release
orbit-player-control release down           # release one button
orbit-player-control release all            # release everything and centre both sticks
orbit-player-control stick left 0 -1 500    # left stick fully up for 500 ms, then centred
orbit-player-control stick right 0.5 0      # right stick half right until moved or released
orbit-player-control status                 # held buttons and stick positions
```

- **Buttons:** `cross`, `circle`, `square`, `triangle`, `up`, `down`, `left`,
  `right`, `l1`, `r1`, `l2`, `r2`, `l3`, `r3`, `options`, `create`, `ps` and
  `touchpad`. `l2` and `r2` press the trigger fully. `up`, `down`, `left` and
  `right` are the D-pad.
- **Sticks:** x and y go from -1 to 1. For y, -1 is up and 1 is down. Without a
  duration, the stick stays where it is until another `stick` command or
  `release all`.
- **Durations** are in milliseconds, from 1 to 10000.

`press` is one press. Use `hold` only when a button must stay down, and end it
with `release`: a held D-pad direction keeps moving on the PS5 until then.

A timed command returns only once it has been released. Running commands one
after another therefore never merges two presses into one:

```sh
orbit-player-control press down
orbit-player-control press down
orbit-player-control press cross
```

## Replies

The tool prints one line of JSON and sets its exit status:

| Exit status | Meaning | Example |
|---|---|---|
| 0 | Done | `{"ok": true}` |
| 1 | Refused, or no PS5 chosen | `{"ok": false, "error": "unknown_button"}` |
| 2 | No stream is listening | `{"ok": false, "error": "not_running", "hint": "..."}` |

`status` replies with the held buttons, the stick positions and the stream
window, for example:
`{"ok": true, "held": ["down"], "left": [0.0, -1.0], "right": [0.0, 0.0], "pid": 73067, "window": 206186, "title": "Orbit Play Player"}`.

`window` is the window system's ID: on a Mac, `screencapture -x -o -l <window> screen.png`
captures that window without bringing it forward, as long as it's on the
current desktop (not full screen in its own Space, and not minimized). On Linux
it's the X11 window ID. A copy started with `--state-dir` adds its folder's name
to its window titles, such as `Orbit Play Player · ps5-2`.

| Error | What to do |
|---|---|
| `no_ps5_chosen` | Choose the PS5 with `ORBIT_PLAY_STATE_DIR` or `--state-dir` |
| `not_running` | Turn the setting on and start, or restart, a stream |
| `unknown_command` | Use `press`, `hold`, `release`, `stick` or `status` |
| `bad_arguments` | Check the number of words after the command |
| `unknown_button` | Use a button name from the list above, such as `cross`, not `x` |
| `bad_duration` | Use a whole number of milliseconds from 1 to 10000 |
| `bad_stick` | Use `left` or `right`, with x and y from -1 to 1 |
| `rate_limited` | Send fewer than 100 commands a second |
| `busy` | Wait for queued commands to finish |
| `unauthorized` | The token is wrong; the tool reads the right one by itself |
| `stopped` | The stream ended while the command was running |

## Two PS5s at once

Give each PS5 its own copy of Orbit Play, started with its own folder. Each copy
keeps its own pairing, settings and controls, so agents never press buttons on
each other's console. The first copy can stay as it is; start another with:

```sh
open -n -a "Orbit Play" --args --state-dir ~/OrbitPlay/ps5-b
```

1. In the new copy, pair with the second PS5 once. Pair it fresh rather than
   copying `console.json`, which would also copy play-away settings.
2. Turn on **Let other apps on this computer control the player** in that
   copy's playback settings, and start its stream.
3. Each agent chooses its PS5 on every command, with `ORBIT_PLAY_STATE_DIR=~/OrbitPlay/ps5-b`
   or `--state-dir ~/OrbitPlay/ps5-b` before the command. The normal copy's
   folder is `~/Library/Application Support/Orbit Play`. Without a choice the
   tool refuses with `no_ps5_chosen` and presses nothing, so a forgotten
   setting can't reach another agent's PS5.

- Keep the folder's path short. On a Mac the control socket's full path must
  stay under about 100 characters, or that copy's controls don't start.
- Two copies at once work at home only. Away from home, every copy uses the
  same connection point on this computer.
- A DualSense plugged into this computer moves every copy's PS5.
- Two copies have each streamed their own PS5 on one Mac, with their own
  controls and window names.

## How it works

While a stream is open with the setting on, the player listens on a Unix socket
in its copy's folder, which is the per-user folder unless the copy was started
with `--state-dir`:

- `~/Library/Application Support/Orbit Play/player-input.sock` on a Mac,
  `~/.config/orbit-play/player-input.sock` on Linux. Mode 0600, so only your
  user account can open it.
- `player-input.token`, next to it, also mode 0600. The token changes every
  time the player starts, and each line sent must begin with it.

Both files are removed when the stream ends. Other programs can use the socket
directly by sending one line per command, `<token> <command>`, and reading one
line of JSON back.

On Windows, where Python has no Unix sockets, the player listens on a port of
`127.0.0.1` that Windows picks, and writes its number to `player-input.port`
beside the token, in `%APPDATA%\Orbit Play` unless the copy was started with
`--state-dir`. Nothing outside this computer can reach that port. Other user
accounts on the computer can, but each line still needs the token, which only
your account can read, and a connection is closed at its first line without it.
The command finds the port by itself; other programs connect to
`127.0.0.1:<port>` and send the same lines.

On Windows the app is a windowed program, so a terminal does not wait for it:
capture its output, which also waits for the reply, for example
`& "C:\path\to\OrbitPlay\OrbitPlay.exe" control status | Out-String` in
PowerShell. A script that runs the command and reads its output and exit status
needs nothing more.

Limits: 100 commands a second, 4 connections at once, 64 queued commands and
256 characters a line. Unknown commands are refused, nothing is ever run as a
program, and what you send is never logged. Releasing everything, or ending the
stream, lets go of every held button and centres the sticks.

Remote commands are kept separate from the keyboard and a connected DualSense.
Switching to another app releases the keyboard's keys but leaves remote holds
alone. If the same button is held both ways, releasing it either way releases
it on the PS5.

## Files

- `app/orbit_play/remote_control.py`: the socket (on Windows the port), command
  checks and the presses on the stream.
- `app/orbit_play/display.py`: starts it with the stream when the setting is on.
- `app/orbit_play/settings.py`, `app/web/index.html`, `app/web/app.js`: the
  `remote_control` setting and its checkbox.
- `app/orbit_play/control.py`: the command, which the app runs for `control`
  (`app/tools/entry.py`), with no dependencies beyond Python's standard library.
- `app/orbit_play/native_window.py`: the window system's window ID for `status`.
- `app/tests/test_remote_control.py`: tests.
