# Beta release gates

0.8.1 is in development; see [0.8.1](#081) for what it holds and the hardware
checks it still needs.

0.8.0 was published (2026-11-12), titled **Orbit Play 0.8.0 (Beta)** with tag
`v0.8.0`: 25 more languages, several saved PS5s with the trust code entered once,
the helper started by Payload Manager, starting in a game, the controller check
and the Windows setup program; see [0.8.0](#080).

0.7.0 was published (2026-11-02), titled **Orbit Play 0.7.0 (Beta)** with tag
`v0.7.0`: a mini player that stays on top, the trust code in a file on the PS5,
and player control for other apps on Mac and Linux; see
[0.7.0](#070-mini-player-trust-code-file-and-player-control).

0.6.0 is the latest published release (2026-10-29), titled **Orbit Play 0.6.0
(Beta)** with tag `v0.6.0`: the app updates itself, replaces the PS5 helper,
types on the PS5, fits, fills or stretches the picture, and works with Payload
Manager 0.6; see [0.6.0](#060-updates-replace-helper-and-typing).

0.5.5 was published (2026-10-28), titled **Orbit Play 0.5.5
(Beta)** with tag `v0.5.5`: controller fixes, full screen, keeping the computer
awake and streaming while someone else plays on the PS5; see
[0.5.5](#055-controllers-and-full-screen).

0.5.0 was published on 2026-10-25; its gates below are unchanged.

0.3.0: the installed Mac build was confirmed to work with the PS5. The raw ELF-loader fallback and other platform
gameplay have not been separately revalidated for that version.

0.2.0-beta.1 was the first public beta. It renames the remaining internal
Smoothflow identifiers, lets untested firmware try Orbit Play without the 13.60
live repair, and marks account setup as experimental. Its hardware gates passed
on 2026-10-23; Intel Macs are deferred past this beta. See
[0.2.0-beta.1](#020-beta1) below.

Beta.8 replaces the disabled template-based setup with registry-only activation.
The selected account's ID, NP environment and activation bits plus the two
Remote Play enable flags are the only possible writes. Existing flag bits,
profile/authentication files, age and account-role fields remain unchanged.
Beta.10 adds a temporary live connection repair. Registration and short 720p
video/audio streams succeeded on the test console without rebooting, using the
existing account identity and native RemotePlayAllowed permission. Beta.7
contained the earlier profile-restriction regression by disabling setup.

The tested computers are Apple Silicon Macs on macOS 26+, Windows x64 PCs and
Linux x64/arm64 machines, paired with a PS5 running firmware 13.60, Relapse, and
Payload Manager v0.5.2. Other firmware may work: the helper skips the 13.60 live
repair there, and the app does not state the tested firmware. Intel Macs are
deferred past this beta: Homebrew's installer no longer supports them, so their
dependency build needs another route (see the gates below).
The Mac app declares macOS 15 as its minimum. Its own native builds (FFmpeg,
SDL2, expat, the engine and the Orbit Link node) target macOS 15; Python and the
Homebrew libraries the engine links are built for the build Mac's macOS 26, so
packaging checks every native file against the macOS 15 SDK's list of system
functions (`app/tools/macos-compat.py`) before marking it macOS 15. A Mac on
macOS 15 is still a hardware gate (0.8.1 below).

## What users install

1. Download the build for the computer: the Mac DMG (drag Orbit Play to
   Applications), the Linux AppImage or the Windows zip. Each contains Python,
   Qt, the Chiaki player, and controller libraries.
2. Load the jailbreak, then choose **Console setup → Start helper on PS5** to send
   the included helper through Payload Manager or an ELF loader. Saving
   `orbit-play.elf` with **Get PS5 helper** and running it yourself still works.
3. Keep the console on the LAN and log into the intended user. Enter the console
   address in Orbit Play, approve the helper's trust code, pair, then play.

There is no separate Chiaki installation, PSN login, or terminal setup for users.
The helper runs again after a PS5 reboot. Existing nonzero account identities are
retained. Creating an ID may make existing saves inaccessible and requires
explicit acceptance. Account preparation includes reviewed settings backups and
recovery, verified on the 13.60 test console; it remains labelled experimental.

## Completed coding and local checks

- [x] Offline preparation review and one-use confirmation; existing IDs retained.
- [x] Any profile can opt in to a new ID after accepting the risk to existing saves.
- [x] Durable before/after backups, restart recovery, per-item conflict checks.
- [x] Cancellation for pairing/player workers; bounded reconnect and user rechecks.
- [x] Persistent resolution, frame rate, bitrate and reconnect preferences.
- [x] Native error diagnostics and private JSON export with no connection secrets.
- [x] Matching-version check before account operations; both versions in Console setup and diagnostics.
- [x] Duplicate helper launch reports port conflict without disturbing the active instance.
- [x] Mock helper and process tests covering failures, identity isolation and recovery.
- [x] Rendered preparation, pairing, settings and stop flows checked with fixtures.
- [x] Firmware-checked dynamic cache lookup; no session-specific absolute addresses.
- [x] Playback lease expiry, selected-user reviews and temporary-state rollback.
- [x] Start helper on PS5: Payload Manager upload and launch with an ELF-loader
      fallback, one launch at most, and no second helper when one already answers;
      tested against local Payload Manager and loader stand-ins.

## Hardware and packaging gates

Console checks marked below were run on a PS5 with firmware 13.60. The rename,
fresh-profile setup, DualSense and Windows/Linux checks were run on 0.2.0-beta.1
builds on 2026-10-23.

- [x] One open-source repository, shared product version and versioned local protocol.
- [x] Per-user pairing storage and identity rechecks before registration/playback.
- [x] Portable app passes relocation, offline import, and helper-download checks.
- [x] Native binaries are arm64 and require no non-system absolute library paths.
- [x] Declared minimum macOS version covers every bundled native binary.
- [x] App starts from Finder and a mounted DMG on a clean Apple Silicon Mac.
- [x] Helper starts on the target firmware and installs its own launcher safely (`SMFL00001`, before 0.2.0).
- [x] 0.2.0 rename: the `ORPL00001` icon appears, `/data/smoothflow` moves to `/data/orbit-play` with any backups, and the old icon can be deleted.
- [x] Updated helper reports its version and PID and appeared as `smoothflow.elf` in Payload Manager before the rename.
- [x] Native API failures provide secret-free numeric diagnostics.
- [x] Corrected preparation review reads the current 13.60 user's snapshot without errors.
- [x] Pair, restart, and switch between two existing prepared users on hardware.
- [x] Unprepared users have a verified backup, preparation, and recovery flow (account setup still ships as experimental).
- [x] Video and audio over long sessions with keyboard controls.
- [x] Wired and Bluetooth DualSense work on hardware, rechecked on the Mac build with the controller fix below.
- [x] Short 720p decoded video/audio stream with temporary repair and verified rollback.
- [x] Disconnect/reconnect, helper restart and changed-user behavior verified on hardware.
- [x] Playback quality settings verified on hardware.
- [x] The `NP-103344-5` Media launch regression no longer occurs.
- [ ] Optional, skipped for this beta: on firmware other than 13.60, the helper starts, reports its firmware and pairs without the live repair.
- [x] Linux arm64 AppImage: install, pair, stream and controller on real hardware.
- [x] Linux x64 AppImage: install, pair, stream and controller on real hardware.
- [x] Windows x64 zip: install, pair, stream and controller on a real x64 PC (built in the Windows VM).
- [ ] Deferred past this beta: Intel Mac. Homebrew's installer now refuses Intel and Rosetta, so `app/packaging/macos/build-intel.sh` needs a new dependency route (for example vcpkg, as on Windows), then a test on a real Intel Mac.

## Distribution gates

- [x] Non-notarized browser-download installation and manual Open Anyway approval on a clean Mac (passed with earlier beta DMGs and accepted for 0.2.0-beta.1).
- [ ] Deferred for this install candidate: Apple Developer ID signing, hardened-runtime validation, notarization, and stapling.
- [x] Complete dependency licence review, including native libraries inside wheels
      (see [dependencies](DEPENDENCIES.md)).
- [x] One matching project source archive and build instructions for both components.
- [x] Complete corresponding-source inventory for bundled third-party native libraries
      (every released platform).
- [x] DMG/ELF checksums, target-version matrix and installation notes.
- [x] A second Mac with no Python, Homebrew, Chiaki, or checkout passes installation (passed with earlier beta DMGs and accepted for 0.2.0-beta.1).

Engineering preview builds are ad-hoc signed and are not public beta releases.
Local tests and SDK builds cannot satisfy hardware or clean-machine gates.

## 0.8.1

In development on `feature/0.8.1`. Engine `0.3.3+orbitplay.3`, rebuilt for macOS 15
with no source change.

- **The pointer hides in full screen.** In full screen, the mouse pointer over
  the video hides after 3 seconds without mouse use, and comes back when the
  mouse moves, clicks or scrolls; keys and controllers never show it. Leaving
  full screen shows it again. Mouse aiming keeps hiding the pointer itself while
  it has the mouse. A repeated pointer event at the same position doesn't count
  as movement.
- **macOS 15 and later.** 0.8.0 would not open on macOS 15: the app declared
  macOS 26, and Python's XML module called expat functions that macOS 15's
  system expat lacks. The minimum is now macOS 15.0: the native files built
  here target it, Python's XML module loads a bundled expat 2.10.0 (pinned in
  `app/locks/deps.json`) instead of the system's, and packaging checks every
  native file against the macOS 15 SDK, then marks the files built for macOS 26
  as macOS 15 (`app/tools/macos-compat.py`; `verify-mac.py` repeats the check).
  The check reads what each system library exports in that SDK; on 0.7.0's app
  it found only the XML module.

- **Open the player in full screen.** A Playback setting, off by default: the
  player goes full screen once its window is shown, so leaving full screen
  returns to the window's place.
- **The player opens where it was left.** The engine opens the player at the
  stream's size (1920×1080 for 1080p) in the middle of the screen. The player now
  keeps the normal window's size and place in `player-window.json` in the state
  folder when a stream ends (also when it ends in full screen or the mini
  player, and maximised stays maximised) and puts it back for the next stream,
  unless at least 120×24 px of its top edge would no longer be on a screen. A
  move or resize counts once the window has stayed normal for half a second.
- **More time for a direct path through Orbit Link.** While the server sees the
  PS5 online, the app now waits up to a minute, not 30 s, for a direct path, and
  after 20 s says it is still connecting. On the away test's network that picks
  every port at random, finding the PS5 took 19–25 s in five 0.8.0 runs, and
  **set up from anywhere**, which runs on that network too, failed once at the
  30 s limit (1 of 5 runs; another took 31.1 s in all). With the minute, the
  away test passed 3 of 3 runs on 2026-11-15: finding the PS5 on that network
  took 19.3–21.3 s, and set up from anywhere 32.1 s, 5.3 s and 32.2 s, two of
  which the 30 s limit would have failed.
- **What to do when the PS5 refuses pairing.** When the PS5 refuses the
  registration with reason `0x80108B03`, the message now says to turn on
  **Enable Remote Play** under **Settings → System → Remote Play** and pair again,
  instead of restarting. Reported on firmware 13.40, where the helper sets only
  the Remote Play permission; whether that alone lets such a profile pair is
  untested.
- **The settings refusal reaches Windows.** A settings request over the 4 KiB
  limit was refused without reading it. Windows resets a connection that closes
  with data unread, which could discard the `400` reply. A body up to 64 KiB is
  now read and discarded first; a larger one is still refused unread.
- **Tests that no longer depend on the computer's speed.** On the Windows build
  VM, where starting Python took 0.3–0.5 s, four app tests failed or hung: the
  passcode deadline (0.3 s), stopping on a 0.4 s timer, the motion check (which
  used real time between samples) and the saved window file's mode (Windows has
  no owner-only modes). They now use a 1.5 s deadline, stop once the stream
  plays, use samples 4 ms apart, and skip the mode on Windows. The motion check
  showed that chiaki-ng's smoothing of each quaternion part keeps the sent
  orientation within about 0.1% of unit length at a controller's sample rate;
  the check allows 1e-4 for its fixed samples.

Hardware gates for 0.8.1:

- [ ] The pointer hides and comes back in full screen on a Mac, Windows and
      Linux, with and without mouse aiming.
- [ ] The Mac app opens, pairs and streams on a Mac with macOS 15.
- [ ] The Mac app still opens and streams on macOS 26.
- [ ] Open in full screen and the remembered window place on a Mac, Windows and
      Linux, with two screens where possible.
- [ ] A profile refused with `0x80108B03` on firmware other than 13.60 pairs
      after **Enable Remote Play** is turned on (needs the reporter's console).

## 0.8.0

Published 2026-11-12 from `feature/0.8.0`. Engine `0.3.3+orbitplay.3`, unchanged.
One PS5 round (below); the other hardware gates were open at release.

PS5 round, 2026-11-12, the owner's PS5 on 13.60 with Payload Manager, from the
build Mac with a copy of the app in its own state folder: **Replace helper on
PS5** stopped the running 0.7.0 helper through Payload Manager (no saved key) and
started 0.8.0; the trust code from the PS5's notification trusted the computer
and the helper saved its key (`trusted computers: a computer was saved`);
pairing passed with the live repair; two streams opened from the home screen
(119 s and 41 s in the helper's log, each ended by the computer), and the owner
watched the picture and controlled the PS5 through them. The app started again
reached the saved pairing without a code (the helper had not restarted). No
game was started and the PS5 was not turned off.

- **Logs that survive a restart.** The app appends each recorded event to
  `events.log` in its state folder (one older file, each under 50 KB) and the
  helper keeps `helper.log` beside the trust code file (one older file): when it
  started, each stream and pairing from start to end with the reason it ended,
  and whether its temporary settings were put back. `GET /v1/log` gives the
  helper's log to a trusted computer. **Export diagnostics** adds earlier runs'
  events with their times and the helper's log. Both hold fixed wording and
  numbers only.
- **A computer trusted once stays trusted.** After the trust code, the app asks
  `POST /v1/trust/key`: the helper makes a key for that computer and saves it in
  `/data/orbit-play/home-keys` (the newest eight). The key opens the helper on
  the home network only, never through Orbit Link, and outlives helper and PS5
  restarts. The app saves it in place of the code's token, so **Find console**
  after a restart goes on without a code. The PS5's page has **Trusted
  computers**, with **Forget computers**: every home and away key goes, the
  trust code and its token are made anew and a running stream ends. When the
  trust code is entered again at home with play away from home set up, the app
  also asks for a new away key; set up from anywhere also asks for a home key.
  A helper that could not save a key still trusts the computer until it
  restarts, and the app says so.
- **Saved consoles.** The app keeps every PS5 it was trusted by: the selected
  one where the only one was saved before, the others under `consoles` by
  address, each with its key, the profile last seen and an optional name;
  pairings stay under `registrations`. The Find step lists them with **Rename**
  and **Remove**. A console becomes the selected one only when its helper
  answers as trusted. **Remove**, and **Forget saved connections** for all of
  them, ask each console that answers at home to drop this computer's key
  (`POST /v1/trust/forget`). One stream at a time per app; play away from home
  for one saved console at a time, and the app says when it is set up for
  another one.
- **Auto-start.** **Start the helper by itself on the PS5** adds the helper to
  Payload Manager's Autoload list through `/get_config` and `/set_config`, read
  from Payload Manager 0.5.2's and 0.6.3's sources: the helper is stored first,
  then named by its slot `local/orbit-play` (0.6) or its file name (before), and
  the list is sent back whole with every other entry and pause in place. Autoload
  that is turned off is turned on only when the helper is the only payload on
  the list. A list with an entry that can't be repeated exactly (a quote, a
  backslash, other than plain text, or more than Payload Manager's own limit) is
  never rewritten. What was saved is read back before the app reports it.
- **Other firmware: the Remote Play permission alone.** On firmware other than
  13.60 the helper skipped its live repair, and streams from some profiles were
  rejected (`0x80108b12`, the code 13.60 gave until the profile's
  RemotePlayAllowed value was turned on). It now turns that one value on for the
  pairing or stream and puts it back, through the exported
  `sceUserServiceGetIsRemotePlayAllowed` and `…SetIsRemotePlayAllowed`
  (`ps5/payload/permission_sync.c`): no 13.60 offset, process read or cache write
  is used there. The getter must prove it reports the value before anything is
  set, every set is read back, the profile is checked as on 13.60, and whenever
  the step can't be done with nothing left changed the stream goes on without
  it, as before. Answers carry `live_mode` (`full` or `permission`), the log says
  which, and the 13.60 path is the same code as before. The freshly-set-up
  profile restart on other firmware stays. A build with
  `-DSF_LIVE_PERMISSION_ONLY` makes 13.60 take this path, to check it on known
  hardware before anyone on other firmware tries it.
- **Player control on Windows.** Python on Windows has no Unix sockets, so there
  the player listens on a port of `127.0.0.1` picked by the system
  (`SO_EXCLUSIVEADDRUSE`, so no other program can take it over) and writes it to
  `player-input.port` beside the token; the command reads it from there. The
  token is still needed on every line, and a connection without it is closed at
  its first line, since other user accounts can reach the port but not the
  token. The setting is no longer greyed out on Windows, `not_supported` is gone,
  and the windowed app borrows the terminal it was started from to print a reply
  nothing captures. Mac and Linux keep their private socket unchanged.
- **Controller buttons and the controller check.** The player now reads the
  controller's buttons itself, through a layout (`pad` in the settings) that says
  which PS5 input each controller button sends: SDL's 21 positional buttons and
  the two triggers, so one list fits a DualSense, an Xbox and a Switch
  controller. Unchanged, every button sends what it did before; the engine
  library's own DualSense wiring is no longer used for buttons. Several buttons
  on one input hold it together, a trigger stays analogue as L2 or R2 and counts
  as pressed past 30% as anything else, and the mute button's microphone switch
  is one of the choices. **Controls → Controller** edits the layout and shows the
  controller live while the screen is open, from `--controller-check`, a process
  of its own that picks the controller the player would (a DualSense first) and
  prints what it reads: name, make, cable or wireless, battery, rumble support,
  the labels on its face buttons, held buttons, triggers and sticks. **Test
  rumble** rumbles it for 400 ms. The check never runs beside a stream and ends
  when the screen closes or stops asking.
- **Straight into a stream from a shortcut.** `--play [name or address]` finds
  that saved console (the last one used without a name), plays, and quits the
  app when the stream has ended by itself; `--game <title ID>` and `--power-off`
  apply to that run only. The window shows the connection being made and stays,
  with the reason, when the console needs pairing or its trust code, the name
  fits no saved console or more than one, the game is not listed, or the stream
  fails or is stopped. Meant for a desktop shortcut or a Steam Deck library
  entry (the AppImage with launch options).
- **Other languages.** The interface has a catalogue per language under `i18n/`,
  keyed by the English text as Orbit Store's are, for Orbit Store's 25 languages.
  `tools/i18n.py` collects every phrase (the page's elements marked `data-i18n`
  and its labels, `t()` in the page script, `tr()` in the app's Python, the
  helper pages and `T()` in the helper) into `i18n/en.json` and checks each
  catalogue: no unknown phrase, the same `{names}`, the same markup. The app
  follows the computer's language until one is chosen under **Settings →
  Language** on the main menu; its messages, the player window and its
  guide use the same catalogue, and Arabic lays the page out right to left. The
  helper builds each of its three pages once per language and serves the one the
  PS5's browser asks for (`Accept-Language`); its notifications follow the PS5's
  system language, mapped as Orbit Store maps it. The translations were made by
  machine, one language at a time from one brief, and have not been read by
  native speakers. All 25 are complete (623 phrases each); a check outside the
  repository confirmed that each sentence naming a button uses that button's
  own words.
- **Windows setup program.** Beside the zip, the Windows build makes
  `OrbitPlay-<version>-windows-x64-setup.exe` with Inno Setup
  (`app/packaging/windows/orbit-play.iss`): for one user, without administrator
  rights, with a Start menu entry and an entry under Installed apps. It is not
  signed, so SmartScreen warns as it does for the zip. The app goes into its own
  folder inside the install folder, named as the zip names it, so the self-update
  (which still downloads the zip and swaps that folder) keeps working and leaves
  the uninstaller alone; the swap also sets the version Windows shows for the
  install. Removing it keeps pairings and settings.
- **Start in a game, and turn the PS5 off when done.** `GET /v1/games` lists the
  installed games and apps by title ID and name, read from the console's app
  folders and param files (`ps5/payload/games.c`, the folders Orbit Store's
  Library reads); the app shows them under **Start in** and keeps the choice per
  console. When a play's stream first opens, the app asks
  `POST /v1/games/<title ID>/launch` with the stream's proof; the helper starts
  only a listed title, only for the running stream and its user in the
  foreground, through `sceLncUtilLaunchApp` with the parameters etaHEN's public
  launcher declares. A refusal leaves the stream open. **Turn the PS5 off when I
  stop playing** (Playback, off by default) asks `POST /v1/power/off` after a
  stream that had opened is closed or stopped, once its lease is given back; the
  helper calls `sceShellCoreUtilRequestShutdown(2)`, the call Orbit Store uses.
- **A shorter Ready screen.** Console setup's step 3 showed the game picker,
  the play buttons, all of Play away from home and a long options list at once.
  Play away from home is now one closed line that says whether it is on;
  **Profile & connection options** keeps the console's own settings (account
  restore, ports, auto-start, diagnostics, forgetting connections); the
  language, the update check and the version line moved to a new **Settings**
  entry on the main menu. At the window's first size the whole screen fits
  without scrolling.
- **A found fault, fixed.** The app read the helper's `streaming` answer to
  `/v1/quit` as an unknown one, so **Replace helper on PS5** could go on to stop a
  helper through Payload Manager during a stream. The answer is now known by
  name, with a test against a real helper connection.
- **Local evidence.** App tests: the key replacing the token and opening the
  helper after a restart, a helper that can't save one, two consoles keeping
  their own keys, names and pairings, addresses that don't answer, removing one
  and all, saved data checked when read, Orbit Link belonging to one console;
  auto-start against stand-ins for Payload Manager before and since 0.6 (added,
  removed, already as asked, Autoload off, lists left alone, changes not kept).
  The permission module has its own test program: a getter that returns without
  writing or gives another value is never followed by a set, each of the five
  calls of turning it on and of putting it back failing in turn, a set the
  console ignores, the profile changing meanwhile. Helper tests: the mode in
  pairing and session answers and in the log.
  Games: names from param.json (the default language, escapes, a pair of
  surrogates) and param.sfo, cut-short and non-UTF-8 files, folders that are not
  titles, the helper's own icon; a launch refused without the running stream's
  proof, for an unlisted or malformed ID and with another user in the
  foreground; the turn-off refused under a stream. App tests: the list checked
  and sorted, the choice kept per console, the game started once when the stream
  opens and never for a stream that didn't, the PS5 turned off after closing or
  Stop only when chosen.
  Controllers: every button sending its usual input through the new reader, a
  changed layout (swap, paddle, trigger as a button, two buttons on one input,
  a button sending nothing), triggers by depth, everything let go on unplugging;
  the check against a stand-in for SDL (a DualSense preferred, other makes, a
  controller unplugged and the next found) and for its process (latest reading,
  rumble, ending by itself when nobody reads), and the screen driven off-screen
  with a stand-in controller.
  The shortcut: the last console, a console by address and by either of its
  names, its own game and turn-off for one play, and each case that leaves the
  app open.
  Languages: the closest catalogue for a system tag, English for a missing
  phrase or a broken placeholder, the choice kept over a restart and over Forget
  saved connections, the catalogue and translated names the page asks for, and
  a check of the source that every message goes through the catalogue. The
  setup program: its recipe against what the self-update expects (folder names,
  the ID under which Windows lists it), the swap passing the new version, and a
  release carrying both Windows files.
  Player control over the port (run on every system): commands and replies, the
  two private files and their removal, a line without the token, a second player
  refused while the first listens, a dead player's port replaced, a port file
  that is not a port.
  Helper tests: keys issued only with the trust code, kept across a restart,
  refused through Orbit Link, the eight-key limit, forgetting one and all, and
  the log. The app's pages were driven in an off-screen web view against the
  same stand-ins: the list, rename, remove, connecting to a saved console and
  the auto-start option.

Hardware gates:

- [x] The helper's log on a PS5: written beside the trust code file, kept over a
      helper restart, read by **Export diagnostics** (2026-11-12: the export held
      the earlier helper's lines, then `started 0.8.0 on firmware 13.60`, the
      trust, the pairing and both streams).
- [ ] Trusted once: enter the trust code, restart the helper (**Replace helper on
      PS5**, and a PS5 restart), and **Find console** reaches the saved pairing
      without a code. **Forget computers** on the PS5 then asks for the new code.
- [ ] Two consoles saved in one app: each trusted and paired, switched between
      from **Saved consoles** without codes; **Remove** takes this computer's key
      off that PS5.
- [ ] Auto-start with Payload Manager 0.6: turned on from the app, the helper
      runs after a PS5 restart and jailbreak with nothing sent, the other Autoload
      entries are as they were; turned off, it no longer starts.
- [ ] Auto-start with a Payload Manager before 0.6.
- [ ] The game list on a PS5: installed PS5 and PS4 games, games on an extended
      drive and mounted ones appear by name, nothing that isn't installed does.
- [ ] Start in a game: the stream opens and the chosen game starts, from the home
      screen and with another game already running; away from home too.
- [ ] Turn the PS5 off when I stop playing: the PS5 turns off after the player is
      closed and after Stop, and stays on after a failed stream.
- [ ] A DualSense on a stream after the button reader changed: every button,
      both triggers by depth, the mute button, over USB and Bluetooth.
- [ ] Changed controller buttons on a stream: a swap, a paddle and a trigger
      sent as a button.
- [ ] An Xbox controller and a Switch controller on a stream, and in the
      controller check: names, face-button labels, rumble.
- [ ] The controller check with a real controller on Mac, Windows and Linux:
      live sticks, triggers and buttons, USB or Bluetooth, battery, **Test
      rumble**, and no Dock icon or window for its process.
- [ ] `--play` from a built app: the stream opens with no clicks and the app
      quits when the player is closed; on a Steam Deck as a non-Steam game, in
      Gaming Mode and Desktop Mode.
- [x] The Windows setup program, built in the Windows build VM (Windows on ARM,
      x64 under emulation) on 2026-11-12: the app's 258 tests passed there
      (10 skipped), and the setup program installed for the one user (its entry
      under the user's Installed apps only, a Start menu entry opening the
      installed app), the installed app passed its self-test and answered
      `control status`, the app's own update steps staged the built zip, swapped
      it in, kept the uninstaller and showed the new version, a second run of the
      setup program replaced that copy, and removing it left nothing in the
      install folder and kept the settings folder. The session it ran in had
      administrator rights, so a standard account is still to try:
- [ ] The setup program from a standard Windows account, by hand: the wizard's
      pages, SmartScreen's warning, and the app opened from the Start menu.
- [ ] A few languages by eye on each kind of screen: a Latin one, Japanese (the
      pixel font has no such glyphs, so the system's font shows) and Arabic
      (right to left) in the app, the player and the PS5's pages; the PS5's
      notification in a system language other than English. (Off-screen on the
      build Mac, the app's pages were looked at in German, Japanese, Arabic,
      French, Greek and Korean, and the helper's three pages, served by its test
      build by `Accept-Language`, in German, Arabic, Japanese and Greek; the
      player window and a PS5 are still to do.)
- [ ] Player control on a Windows PC: the setting, `status` and a press on a
      stream from the built app, from PowerShell and from a script.
- [ ] The permission step on 13.60, with the test build that forces it: the
      exported getter answers and passes its proof, the permission is on during a
      stream and back to its earlier value after it, and the normal build still
      streams with the whole repair.
- [ ] The permission step on firmware other than 13.60 (issue 4: 11.60 and
      12.70), by the reporters, with a test build.

## 0.7.0: mini player, trust code file and player control

**Orbit Play 0.7.0 (Beta)**, tag `v0.7.0`. Engine `0.3.3+orbitplay.3`, unchanged.

- **Mini player.** T or the player bar's **Mini player**: 30% of the screen's
  width (at least 384 pixels), 16:9, 24 pixels from the bottom-right corner,
  with Qt's stay-on-top flag. On a Mac it also joins every desktop Space and
  may sit beside another app's full screen (`NSWindowCollectionBehavior`
  `CanJoinAllSpaces | FullScreenAuxiliary`). From full screen it waits for the
  window to leave full screen first. T again, or full screen, restores the
  window. Wayland compositors may ignore stay-on-top.
- **Trust code in a file.** The helper writes `/data/orbit-play/trust-code.txt`
  (the code and a newline, 0600, written to a `.new` file and renamed) after
  the launcher's state folder is set up and before its notification, and
  removes it on a clean exit while it still holds the port, so a helper
  started next can't lose its new file. A helper that fails to start because
  the port is in use doesn't touch it. The app's trust screen names the file.
- **Player control** ([PLAYER-CONTROL.md](PLAYER-CONTROL.md)): the local
  accessibility build's socket and command, now in the release. The app's own
  executable runs `control ...` before loading Qt (`app/tools/entry.py`), so no
  Python install is needed; `app/orbit_play/control.py` also runs on its own.
  Windows shows the setting greyed out, and the command answers
  `not_supported` there.
- **Stop closes the player properly.** Stop in Orbit Play ends the player with
  `SIGTERM`, which used to end it before its own clean-up ran, leaving the
  control socket and token behind. The player now quits its event loop on
  `SIGTERM` (`quit_on_terminate` in `app/orbit_play/display.py`, a 200 ms timer
  so Python sees the signal), as closing its window does. Windows ends the
  process outright, as before.
- **Local evidence.** App tests: the T key, the mini player's geometry,
  stay-on-top flag and return, full screen to mini and back, layouts saved
  before 0.7.0 getting T where it's free, and the control command through the
  app's entry point without Qt. Helper tests: the file matches the
  notification's code, unlocks the helper, survives a second helper that can't
  start, goes on a clean exit and comes back with the next code. On this Mac a
  shown window stayed on top after the change, at window level 8 with both
  collection behaviours set.

Hardware gates:

- [x] Trust code file (2026-11-02, 13.60, Payload Manager): Start helper from
      the 0.7.0 code put `/data/orbit-play/trust-code.txt` on the PS5, mode
      0600, the six digits and a newline, no `.new` file left. Read by a small
      read-only test program sent to the ELF loader (no FTP app ran), the code
      trusted the computer, and the saved pairing streamed.
- [x] The release helper (c567f251…, the same code with the folder found
      directly, for GCC's format check) on both test consoles (2026-11-02, 13.60):
      Replace helper on one and Start helper on the other through Payload
      Manager, each code read from `trust-code.txt`, both computers' copies
      trusted, and the installed 0.7.0 app streamed both PS5s at once with player
      control answering for each.
- [x] The same code read with a file app (2026-11-02, PS5 1): Orbit Store
      paired through its notification code, its Files listed Internal storage
      → `orbit-play` with `trust-code.txt` (7 bytes), its download link gave
      the six digits, and the running helper accepted them.
- [x] Mini player on a Mac during a stream (2026-11-02): T made a 453×286
      window at window level 8, 24 points from the bottom-right of the usable
      screen, over other windows; T again restored the 1280×752 window at
      level 0, and `status` named the same window throughout.
- [ ] Mini player on Windows and Linux; on a Mac beside another app's full
      screen and on other desktops; full screen from the mini player.
- [x] Player control from the built Mac app on a stream (2026-11-02): `status`
      named the stream window, `press right` and `press left` moved the PS5's
      selection one step each, and Stop removed the socket and token (after the
      `SIGTERM` fix above; before it they stayed).
- [ ] Player control from the Linux AppImage on a stream (checked against a
      stand-in stream only); the greyed-out setting on a Windows PC (checked in
      the interface with the Windows answer and in the Windows package).
- [ ] Self-update from 0.6.0 to 0.7.0 with the published release.

## 0.6.0: updates, replace helper and typing

**Orbit Play 0.6.0 (Beta)**, tag `v0.6.0`. Engine `0.3.3+orbitplay.3`.

- **Payload Manager 0.6.** Since 0.6.0 (2026-10-13) Payload Manager takes uploads,
  launches and process stops only as POST with `X-PLDMGR-Request: 1`, and refuses
  an upload under a stored name unless it says `mode=replace`. The app sends both;
  earlier versions ignore them. It launches the `local/orbit-play` slot when a
  source-installed copy is also listed.
- **Replace helper on PS5.** The helper's `POST /v1/quit` (trusted token, local
  network only, refused with 409 `streaming` during pairing or a lease) exits as
  on `SIGTERM`. Earlier helpers are stopped by their `/v1/health` pid through
  Payload Manager's `/process_kill`, which sends `SIGTERM` and forces after 1.5 s.
- **Updates itself.** The app reads the release's `release.json`, downloads its
  package over HTTPS, checks size and SHA-256, and swaps it in after it quits: the
  `.app` on a Mac (checked with `codesign --verify --deep --strict` and its
  version), the extracted folder on Windows, the AppImage on Linux. A failed swap
  puts the old copy back. Not offered from source, a translocated or read-only
  copy, or an Intel Mac.
- **Type on the PS5.** The engine patch passes `enable_keyboard` to chiaki and
  exposes its keyboard events and `keyboard_set_text/accept/reject`; a box in the
  player sends each edit. The console confirms changes in turn (coalescing a
  burst into the last one), so the box ignores confirmations of older changes and
  Enter accepts only once the last change is confirmed (or after 1.5 s). The
  console treats a rejected entry as a hand-back to its own keyboard, keeping the
  text, so Esc is labelled that way, not as Cancel.
- **Picture fit.** Fit, fill or stretch, set under Playback or switched with B.
- **Also since 0.5.5:** PS5 sound on or off (N, Playback) and the Mac player as
  its own app, Orbit Play Player.
- **Local evidence.** App tests on Mac, Windows and Linux; helper tests (quit
  refused without trust and during a lease, then a clean exit); the Payload
  Manager requests against a stand-in following 0.6.3's rules. Updates with real
  packages: the 0.5.5 Mac package downloaded from GitHub and matched its
  checksum; the 0.6.0 DMG replaced a copy of the installed 0.5.5 app, which then
  opened and passed `--self-test`; on the Windows VM the 0.6.0 ZIP replaced a
  copy of the app folder and started it.

Hardware gates:

- [x] Payload Manager 0.6.3 on the 13.60 test console refused the 0.5.5 app's
      upload (403) and launch (405); the fixed loader sent and started the
      helper, also over a stored copy. Payload Manager's process stop ended a
      0.5.5 helper cleanly.
- [x] Replace helper on PS5 from the 0.6.0 code over a running 0.5.5 helper
      (2026-10-29, 13.60, Payload Manager 0.6.3, kstuff-lite 1.11): the 0.5.5
      helper has no `/v1/quit`, so Payload Manager stopped it; 0.6.0 started,
      the owner read the trust code, the saved pairing streamed with the live
      repair.
- [x] Type on the PS5: the PS5 showed "Use the keyboard on your Remote Play
      device"; the player's real text box, typed at machine speed with an
      immediate Enter, left exactly that text in the PS5's search field; Esc opened
      the PS5's own keyboard with the typed text. (An earlier build of the box lost
      the last change on a quick Enter; fixed before release.)
- [x] Fit, fill and stretch drawn by the real player in a 16:10 window during a
      stream; PS5 sound off closed the audio output and on reopened it.
- [ ] Self-update from 0.6.0 to the next release (tested here with real
      packages, not from a published newer release).


**Orbit Play 0.5.5 (Beta)**, tag `v0.5.5`. The stick fix shipped first as the
0.5.1-beta.1 test build, which the reporter of issue 2 confirmed on Windows.

- **Sticks at full range.** chiaki-py sent the sticks at ±1023 of the console's
  ±32767; the player reads SDL's axes and sends them unchanged, as chiaki-ng
  does (issues 2 and 5).
- **Motion.** chiaki-py sent SDL's accelerometer in m/s² where the console takes
  g, and an orientation built from radians read as degrees. The player sends the
  accelerometer in g, the gyroscope in rad/s and the orientation from chiaki-ng's
  Madgwick tracker, ported to `app/orbit_play/motion.py` (equal to the C code
  within 3e-6 over 2,000 random samples).
- **Controllers during the stream.** Without a controller, the player looks for
  one every second (`SDL_UpdateGamepads`); a disconnected one is released and
  looked for again. A DualSense is preferred over other controllers, such as a
  launcher's virtual one.
- **Full screen.** A player bar button, F11 unless an action uses it (then
  Alt+Enter), Alt+Enter on Windows and Linux, Ctrl+Cmd+F on a Mac. The bar hides
  in full screen.
- **Awake.** While the player is open: `SetThreadExecutionState` on Windows, a
  `PreventUserIdleDisplaySleep` assertion on macOS, and on Linux the desktop
  portal's Inhibit (idle and suspend) or else `org.freedesktop.ScreenSaver`.
- **Someone else in the foreground.** The helper renews a playback lease while its
  user stays logged in (`sceUserServiceGetLoginUserIdList`), not only while in the
  foreground; starting a stream still needs the foreground user (issue 3).
- **Typed fields** use the system font, so 5 and S differ.
- **PS5 helper.** `POST /away-code` runs on a worker thread; the away page names
  **Not at home? Set up from anywhere**.
- **Local evidence.** App tests (motion against chiaki-ng's values, the poller
  finding and releasing controllers, full screen, keep-awake), helper tests
  (another user in the foreground keeps the lease; logging out ends it), the
  Linux D-Bus requests checked against stand-in portal and screensaver services,
  and the macOS assertion listed by `pmset`.

Hardware gates:

- [x] Sticks at full range on Windows (0.5.1-beta.1, by the issue 2 reporter).
- [x] The 0.5.5 helper on the 13.60 test console: Start helper on PS5 replaced
      the 0.5.0 helper through Payload Manager, and the Mac streamed for 60 s
      through Orbit Link with the existing pairing (the live repair applied,
      renewals kept the lease, Stop released it). The Mac kept the display awake
      while the player was open.
- [ ] Trust and pair again from the Mac with the 0.5.5 helper, with keyboard
      controls.
- [ ] Another user logs in on the PS5 with their own controller during a stream:
      the stream keeps going; logging the stream's user out ends it.
- [ ] Motion in a game that uses it.
- [ ] A DualSense connected during the stream, and again after it disconnects.
- [ ] Full screen on each platform; the screen stays on during a long
      controller-only stream on each platform.

## 0.5.0: play away from home

**Orbit Play 0.5.0 (Beta)**, tag `v0.5.0`. Built and tested locally on macOS
(arm64), with the Windows node and package checked in the Windows VM. On
2026-10-25 the helper ran on the 13.60 test console with an Apple Silicon Mac,
through Orbit Play's server at `link.orbitplay.dev`; the results are below.

- **Orbit Link in the helper.** The helper links Orbit Link's engine (`link/`)
  into the same ELF and offers `/v1/link` routes to the trusted computer (see the
  [protocol](../ps5/docs/protocol.md#play-away-from-home-orbit-link)). Away keys
  open the helper only through Orbit Link and outlive helper restarts; Orbit
  Link's connections never get the console page. A `starting` marker in
  `/data/orbit-play/link` covers the 30 s after Orbit Link starts (at helper
  start, setup or restart): if the helper dies in that window, the next start
  renames `orbit-link.json` to `orbit-link.json.stopped` and shows a
  notification. After a network change the helper reopens its listener; it logs
  that in `/data/orbit-play/helper.log`, and engine panics in `orbit-link.log`.
- **The app.** Console setup → Play away from home sets it up at home; away
  from home, Find console and Start playing use the bundled `orbit-link-node`'s
  forwards on `127.0.0.1` (TCP 34179 and 9295, UDP 9295, 9296, 9297 and 9302).
  The node is built for every platform (`make link-nodes`) and checked by the
  packaged self-test.
- **Set up from anywhere.** The PS5's Orbit Play page (Play away from home → Get
  a code) shows a one-time away code beside the trust code; Console setup → Set
  up from anywhere joins with them, trusts and pairs through Orbit Link.
- **Strict routers.** Port search near and at random, extra sockets on the strict
  side, path moves on a new handshake, random outgoing ports for forwards (see
  [how it works](../link/docs/how-it-works.md#strict-routers)).
- **Packet loss** in the player's stream statistics (F): the engine's measured
  loss over about the last two seconds.
- **Orbit Play's server** at `link.orbitplay.dev`: open networks, no relay,
  unused networks pruned after 24 hours. A device that comes back online is
  announced to the others at once.
- **Local evidence.** `make -C ps5 test-link` (helper with the real engine, a
  real server and node) and `tests/away/run.sh` (two homes behind NAT routers in
  Docker: setup at home, helper restart, away on a carrier that changes ports in
  a range and on one that picks every port at random, home again, set up from
  anywhere) pass. The Windows node joined, connected directly, forwarded TCP and
  UDP and reached a helper.

Hardware gates:

- [x] At home, **Turn on** with Orbit Play's server: the PS5 shows Orbit Link's
      notification, the computer joins, both show a direct connection. Turned
      off and on again.
- [x] A Remote Play stream through Orbit Link at 720p60 H.264, 10 Mbps, with
      picture and DualSense controls: on the home network through the forwards,
      and with the PS5 on a phone hotspot and the Mac at home.
- [x] **Set up from anywhere**: the PS5 page's away code and trust code joined a
      second computer state that had never been on the network; it trusted,
      paired through Orbit Link and streamed.
- [x] **Strict routers**: with the PS5 on a phone hotspot (the carrier changed
      its port) and the Mac behind a home router that also changed ports and has
      no UPnP, the extra ports found a direct path about 5 s after the old one
      was lost. Stopping the stream and connecting again worked.
- [x] The helper survived the PS5 changing networks; Orbit Link reconnected.
- [x] The helper restarted (stopped in Payload Manager, started again from the
      Mac): the away key still opened it through Orbit Link.
- [ ] HEVC and 1080p through Orbit Link.
- [ ] Microphone and reconnect away from home.
- [ ] PS5 off, or helper stopped: the app says the PS5 isn't online; at home the
      app still offers Start helper on PS5.
- [ ] Turn off at home removes the PS5 and the computer; away keys stop working.
- [ ] Windows and Linux computers away from home.
- [ ] Hours with Orbit Link running: helper memory steady; a helper without play
      away from home set up behaves as 0.4.0.
- [ ] Your own server with a dashboard code.
- [ ] A crash while Orbit Link starts sets the setup aside on the next start
      (no automated test covers it).

## 0.4.0: picture, feedback and controls

**Orbit Play 0.4.0 (Beta)**, tag `v0.4.0`. These changes are built and pass the
local tests on macOS (arm64) and in the Linux and Windows builds; none has been
tried with a console yet.

- **Video.** Playback offers H.264 (default) or HEVC, and hardware decoding (on
  by default): VideoToolbox on macOS, D3D11VA on Windows, Vulkan on Linux (FFmpeg
  compiled against pinned Vulkan headers). The engine decodes on the processor
  when the hardware decoder is unavailable. The player scales each frame while
  drawing it instead of first making a scaled copy. Stream statistics name the
  codec and whether decoding uses the hardware.
- **Login passcode.** When a profile asks for its passcode, Console setup asks for
  the four digits and the worker answers the console. The app keeps them in
  memory for this run's reconnects and drops them after a rejection; they are
  never saved or exported.
- **Controller feedback** (engine `0.3.3+orbitplay.2`). Rumble with an Off, Weak,
  Normal or Strong setting; adaptive triggers; DualSense haptics through its
  four-channel audio device over USB, or as rumble otherwise. Everything stops
  and the triggers release when the player closes.
- **Microphone.** Starts muted each stream; M, the player bar or the DualSense's
  mute button turn on the system's default input. macOS asks for permission
  (`NSMicrophoneUsageDescription`).
- **Touchpad and controls.** DualSense touchpad fingers reach the console.
  Controls assigns up to three keys or mouse buttons per action; optional mouse
  aiming drives the right stick by pointer speed (F2 releases it).
- **Update check.** On by default, at most daily, against GitHub's public
  releases API; it can be turned off under Profile & connection options.

Hardware gates:

- [ ] HEVC and hardware decoding stream on macOS, Windows (x64 PC) and Linux
      (x64 and arm64); turning hardware decoding off still streams.
- [ ] A profile with a login passcode: wrong code, right code, reconnect.
- [ ] Rumble levels, adaptive triggers, USB haptics (macOS needs the DualSense
      audio device set to four channels) and Bluetooth rumble.
- [ ] Microphone in party chat or a game on each platform, including the macOS
      permission prompt and the DualSense mute button and light.
- [ ] Touchpad swipes in a game that uses them.
- [ ] Custom keys and mouse aiming on macOS, Windows, Linux X11 and Wayland.
- [ ] Update notice opens the release page; turning the check off hides it.

## 0.3.0: start the helper from the app

Users no longer need to download the ELF. **Console setup → Start helper on PS5**
sends the helper included with the app and starts it: through Payload Manager's
web API on port 8084 (upload, find it in the payload list, launch it once), or,
when nothing answers there, as a raw ELF to a loader on port 9021. The app then
waits for the helper and asks for its trust code. A helper that already answers
is used as is; a different version must be stopped on the PS5 before sending
the replacement. Ports can be changed under **Profile &
connection options**. **Get PS5 helper** remains for running it by hand.

- [x] The installed 0.3.0 Mac app was confirmed to work with the PS5.
- [ ] Record which loader path was used during the successful hardware test.
- [ ] Start helper on PS5 through a raw ELF loader on port 9021 on hardware.
- [ ] A running helper of another version gets the stop-first message, and no
      second helper starts.

## 0.2.0-beta.1

**Firmware.** The live connection repair still runs only on the verified 13.60
layout. Previously any other firmware, unknown layout or unrecognised NP state
failed pairing and playback with `live_unsupported`. Those cases now stop before
any write and continue with the console's own account state, reported as
`live_repair: false`. Real repair failures and rollback failures still stop. The
helper reports its firmware in status; the Mac app lists it beside the versions
and, on firmware other than 13.60, asks for a PS5 restart after account setup and
suggests one after a console rejection. The app itself does not state the tested
firmware; that belongs in the repository documentation. Diagnostics include the firmware and
whether the repair ran or was skipped.

**Account setup** remains available and is labelled experimental in the app and
documentation. Fresh-profile setup and recovery are still hardware gates.

**Rename.** Protocol revision 3 uses `X-Orbit-Play-*` headers and
`app: orbit-play`; the Mac app accepts only revision 3. The launcher title ID is
`ORPL00001` and console state lives in `/data/orbit-play`; the helper moves an
existing `/data/smoothflow` folder there once and never merges two folders. The
old `SMFL00001` icon is left in place for the user to delete. The Mac package is
`orbit_play`, the bundle identifier is `org.orbitstore.play`, worker markers use
`ORBIT_PLAY_*`, and the patched engine is `0.3.3+orbitplay.1`. The Mac's legacy
`Smoothflow` storage fallback is removed. A new bundle identifier means macOS asks
for local network access again.

**Controller fix.** With a DualSense connected, the player could close a few
seconds into a stream (a native trap, exit signal 5). Chiaki started SDL's
controller support on a short-lived thread, dualsense-py polled it in a busy loop
on another thread, and SDL's macOS controller callbacks run on the main thread.
The player now replaces Chiaki's controller thread with a GUI-thread poller at
250 Hz (`app/orbit_play/display.py`), so every SDL controller call happens on one
thread; a 90-second stream with a DualSense stayed open. SDL's signal handlers
are also disabled, so stopping a stream ends the player at once instead of after
a forced kill.

**Cleanup.** Error messages now point to Console setup → Profile & connection
options instead of a Settings screen. The unused NP data templates from the
removed template setup path are no longer in the source tree or notices.

## Cross-platform builds

The computer app now targets macOS (Apple Silicon; Intel after this beta),
Windows x64 and Linux (x64 and arm64), like Orbit Zero. The component moved from `mac/` to
`app/`, user-facing text says "computer", and the settings folder follows each
platform's convention. One PyInstaller spec and `app/tools/package.py` produce a
DMG, AppImage or zip per platform into `dist/<platform>/`, with a build record
that `tools/release.py` checks before including it in a release.

The engine cannot use upstream's prebuilt wheels, which lack the controller fix,
so it is built on each platform: macOS natively, Linux in
Docker (`app/packaging/linux/`) and Windows in a Windows VM
(`app/packaging/windows/`). `app/tools/build-deps.py` builds a pinned
decode-only FFmpeg (H.264/HEVC, LGPL) for all three, cross-compiling the Windows
one with MinGW-w64, and real SDL2 on macOS. See [dependencies](DEPENDENCIES.md).

## Combined release

Build from the repository root with `make release`. All distributable files are
assembled under `dist/<version>/`: the Mac DMG, the Linux AppImages and Windows
zip built on other machines, the standalone PS5 ELF, the combined project source
archive, the third-party source archive, `release.json` and `SHA256SUMS`. Nothing
is published by this command. See [releasing](RELEASING.md).
