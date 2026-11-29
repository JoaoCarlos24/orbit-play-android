# Orbit Play for PS5

A pairing helper for the Orbit Play computer app. It reads the active
PS5 user's account identity and obtains a Remote Play PIN internally, so a client
does not need a PSN login or manual account-ID entry. It uses the console's native
Remote Play service. It does not replace that service's authentication protocol.

Orbit Play for PS5 is fully open source under **GPL-3.0-or-later**. This repository
contains the payload and launcher source, tests, and build tools. Binary releases
must provide the corresponding source and dependency notices for that build.
There are no payments, licence activation checks, or paid resolution tiers.
The computer app lives in [`../app`](../app) and Orbit Link in [`../link`](../link) in this repository.

**Beta, tested on PS5 13.60 with Relapse and Payload Manager v0.5.2.** The
payload builds with PS5 Payload SDK v0.43 and passes ELF structure checks. On the
13.60 test console, pairing, long sessions, reconnects, helper restarts, two users
and the launcher icon have passed without rebooting, as have DualSense controllers
and account setup with recovery. Play away from home has passed with an Apple
Silicon Mac, including set up from anywhere and the console on a phone hotspot.
Local fixture tests do not satisfy hardware checks.

Other firmware can run the helper, but only 13.60 has been tested. The temporary
live connection repair is limited to the verified 13.60 memory layout. On other
firmware the helper only turns the reviewed profile's Remote Play permission on
for the length of the pairing or stream, through the console's own exported
functions, and puts it back afterwards; that step has not been tested with a
console. When it can't be done, or on a console state the helper does not
recognise, the helper leaves everything as it was and pairs or plays with the
console's own account state. The helper reports its firmware to the computer app,
which lists it with the versions.

## Account support

Install the helper once per console. Each pairing uses the currently logged-in
foreground user. The computer app stores independent registrations for different
users. Stay logged into that user while pairing and streaming.

Existing nonzero account IDs are preserved. The computer app can review and confirm
selected-user offline preparation: back up registry values and NP files, prepare
local account activation, and enable Remote Play. Profile and authentication
files are read for backup but never replaced by new setup. A zero-ID user can receive a random
local identity after explicit confirmation in the computer app, including in the
primary slot. Creating an ID may make existing saves inaccessible; users must
accept that risk before confirming. A new profile avoids risking existing saves.
This does not sign into PSN or migrate accounts/saves.

The helper checks the user and current settings again at commit. It saves a
private, durable journal before writing; interrupted operations can be reviewed
and restored after a helper restart. Restore refuses unknown later changes and
retains an assigned ID to protect newer saves. The backup contains account data;
keep it private on the console. It is not a backup of games or saves.

See [preparation and recovery](docs/preparation.md) for exact changes and limits.
Account setup is **experimental**: these paths are fixture-tested, but fresh-profile
setup and recovery have not been verified on hardware.

## Build and use

Run the commands below from `ps5/`; root `make release` builds and verifies both
components and creates the combined release assets. The root `VERSION` is compiled
into the helper by `../tools/version-header.py`.

Requirements: Docker. [`tools/Dockerfile.sdk`](tools/Dockerfile.sdk) creates the
`orbit-play-sdk:0.5` image with PS5 Payload SDK v0.43 at `/opt/ps5-payload-sdk`,
checked against its published SHA-256, and Rust 1.95. Override the image with
`SDK_IMAGE`. The payload links in Orbit Link's engine from [`../link`](../link)
(`../link/ps5/build.sh`), so its first build downloads the crates pinned in
`../link/Cargo.lock`:

```sh
make sdk-image   # once
make payload
make test        # fixture tests, with a stand-in for Orbit Link
make test-link   # the helper with the real Orbit Link engine, server and node
```

The result is `build/orbit-play.elf`. The computer app includes it and can start
it on the console through Payload Manager or an ELF loader (**Start helper on
PS5**); you can also run it with your payload loader yourself. The build command
deploys nothing.
The helper listens on TCP **34179** and displays its local IP address and a
six-digit trust code in the notification and console page. Enter the
console's local address and this code in Orbit Play. Subsequent Remote Play
registration details are exchanged automatically on the LAN, or through Orbit
Link away from home.

A computer trusted with the code stays trusted: the helper saves a key for it in
`/data/orbit-play/home-keys` (the newest eight computers), so it needs no new code
after the helper or the PS5 restarts. The console page's **Trusted computers** link
(`web/computers.html`, `/computers`) shows how many are saved; its **Forget
computers** button ends access for all of them, at home and away, and makes a new
trust code.

For a PS5 without a screen, the helper also writes the code to
`/data/orbit-play/trust-code.txt` (the six digits and a newline, mode 0600):
read it with a file or FTP app on the PS5. The file is replaced at each start
and when computers are forgotten, removed when the helper exits cleanly, and left untouched by a second helper
that can't start because the port is in use. A helper that crashed leaves its
old code behind until the next start replaces it.

The console page uses the Split Identity layout: the shared pixel O logo sits beside
the live address and trust code. Its artwork, font and stylesheet are embedded
in the ELF and served only on the console loopback host. It works without an
internet connection or JavaScript. Its **Play away from home** link opens
`web/away.html` (`/away`), whose **Get a code** needs the console online. Page sources are in `web/`;
`tools/embed-web.py` bundles them during both payload and fixture builds.

The home-screen launcher uses title ID **ORPL00001** and state directory
`/data/orbit-play`. It opens the running helper at a console-only loopback page.
Builds before 0.2.0 used title ID `SMFL00001` and `/data/smoothflow`. The helper
moves that folder, including any account-setup backups, to `/data/orbit-play` once
and installs the new icon. Delete the old Orbit Play icon from the home screen.
The icon does not start the ELF: rerun the payload after reboot. Launcher setup
only manages its own metadata under `/user/app` and refuses to overwrite another
title. The fallback registration API may perform an application registration scan.

The console must stay connected to the LAN; internet access is only needed to
play away from home. Keep Remote Play enabled. Use a trusted LAN: the control
protocol is HTTP, protected by a device code and a random in-memory bearer token,
without TLS. The token changes whenever the helper restarts. Five trust attempts
per minute are allowed. Code pages are only served to loopback with the expected
Host header, and never to connections Orbit Link makes for other devices.

## Play away from home

The helper includes Orbit Link's engine (`../link`, linked into the same ELF). It
starts when the helper starts if it was set up before, or when a trusted computer
asks for it, and keeps its setup, away keys and log in `/data/orbit-play/link`; the
helper's own log is `/data/orbit-play/helper.log` (up to 64 KiB). A trusted
computer on the home network sets it up: the console joins a network on Orbit
Play's server (or the computer's chosen one), invites the computer, and gives it an
away key. Away from home, the computer reaches the helper and Remote Play through
encrypted, direct Orbit Link connections; the server only introduces the devices.
An away key opens the helper only through Orbit Link, outlives helper restarts
(the trust code can't be read away from home) and ends when the console leaves its
network. The console must stay on (not in Rest Mode), online, and running the
helper, so the jailbreak must stay loaded; Payload Manager's autostart starts the
helper whenever it loads.

**Set up from anywhere** serves a computer that was never on the home network: on
the console page, **Play away from home → Get a code** joins Orbit Play's server if
Orbit Link isn't set up yet and shows a one-time away code (30 minutes) beside the
trust code. The computer joins with it and trusts the helper through Orbit Link.

If the helper dies within 30 s of starting Orbit Link, its next start sets the saved
setup aside (`orbit-link.json.stopped`) and says so in a notification, so a crash
can't repeat on every start. After a network change the helper reopens its
listener. See [the protocol](docs/protocol.md#play-away-from-home-orbit-link).

## Updating the helper

Uploading, replacing or deleting an ELF does not stop its running process.
Stop the helper before running its replacement. The helper labels its process
`orbit-play.elf` using the same naming syscall as the ELF loader, and
`/v1/health` reports its PID and version for identification. A duplicate launch
displays a port-in-use notification and leaves the existing helper running. The
computer app's **Start helper on PS5** checks `/v1/health` first and uses a
responding helper; for a different version it asks the user to stop that one.

For older versions named `payload.elf`, fully restart the PS5, reload the
jailbreak, then run the matching helper. Do not guess which generic process to
stop. Rest Mode does not substitute for restarting. Update any old autoload entry
as well. The launcher icon only opens whichever helper is currently running.
Use the computer app from the same release and enter the new trust code.

## Development

`payload/platform_ps5.c` contains console APIs. `platform_mock.c` is only linked
into the loopback test executable; it is never part of the PS5 ELF. The computer app
is built from `../app`; shared versioning and release assembly live at the root.
See [the protocol](docs/protocol.md) for their shared interface.

GPL-3.0-or-later. See [third-party notices](THIRD_PARTY_NOTICES.md).
