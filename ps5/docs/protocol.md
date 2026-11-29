# Local protocol revision 3

The PS5 helper serves HTTP/1.1 on TCP 34179. No discovery broadcast, DNS, proxy,
redirect, PSN endpoint, or internet service participates in this protocol. Away
from home the same requests travel through Orbit Link (see
[play away from home](#play-away-from-home-orbit-link)).

Clients must send `X-Orbit-Play-Client: 1`. Requests containing Origin are rejected
(except the console pages' own `POST /away-code` and `POST /forget-computers`, below);
browser clients should use their trusted loopback companion. All responses use
`Cache-Control: no-store`. Requests have no body. Duplicate security headers,
transfer encoding, and nonzero Content-Length are rejected.

| Method | Path | Authorization | Result |
| --- | --- | --- | --- |
| GET | `/v1/health` | None | `app: orbit-play`, `protocol: 3`, shared product `version`, process `pid`, `setup_available` and `link` capabilities |
| POST | `/v1/unlock` | `X-Orbit-Play-Code` | 64-character hexadecimal bearer token |
| POST | `/v1/trust/key` | That bearer token | A home key: `{"key": "<64 hexadecimal characters>"}` |
| POST | `/v1/trust/forget` | A home key | Removes that key; `{"state": "forgotten"}` |
| GET | `/v1/status` | Bearer token | Active user, raw 8-byte account ID encoded as Base64, preparation state, firmware |
| POST | `/v1/pair` | Bearer token and session review proof | Starts a native pairing worker; returns 202 |
| GET | `/v1/pair` | Bearer token | Preparing, ready, complete, or explicit error |

Status fields are `user` (display name), `user_id` (integer), `account_id`
(12-character standard Base64 of the eight little-endian bytes), `activated`
(nonzero identity only, not proof of complete NP preparation), and
`remote_play_enabled` (global and per-user flags), `preparation_pending`
(a pending/restoring journal), and `firmware` (the system software version as
`major.minor`, for example `13.60`). Pending recovery blocks both pairing
methods with `recovery_required`; an invalid journal returns `backup_invalid`.
No persistent account data is
changed by these operations.

Only a ready pairing response includes `pin`; preparing/completed responses omit it.
Cancellation during initialization prevents later PIN generation. User identity
is checked before and after generating the PIN and before publishing completion.
Native registration states 3 and 4 both terminate the attempt as failures.

A ready pairing response adds `state: ready` and `pin`, an eight-digit string
including leading zeros. A client must verify that the user and account identity
have not changed between status, PIN generation, and registration. It then uses
Chiaki's PS5 registration protocol directly with that console. PIN and account-ID
values must not be rendered in browser state, logged, or sent to external services.

The native worker has a 120-second pairing window. A stuck native initialization
does not block status requests; the computer app gives up waiting after 20
seconds. A hung native call requires restarting the helper. The protocol exposes only the fixed preparation transaction described below. It
does not offer arbitrary registry writes or remote command execution.

Errors return a non-2xx status and a `code`, including `locked`, `code`,
`rate_limit`, `inactive`, `activation_required`, `remote_play_disabled`, `busy`,
`user_changed`, `native_error`, and `expired`. The caller must never report pairing
success based only on a PIN being generated.

## Preparation, recovery and diagnostics

Revision 3 renames the revision 2 headers from `X-Smoothflow-*` to
`X-Orbit-Play-*`, reports `app: orbit-play`, adds `firmware` to status and
`live_repair` to pairing and playback responses, and treats an unsupported live
connection repair as skipped rather than an error. Paths keep the `/v1/` prefix.
The computer app accepts only revision 3 and the exact matching product version.
Authenticated preparation and diagnostics routes (all body-free):

| Method | Path | Result |
| --- | --- | --- |
| POST | `/v1/cancel` | Request cooperative cancellation of the pairing worker |
| GET | `/v1/prepare` | Read a complete snapshot; return user fields, `proof`, `new_identity`, `recovering` |
| POST | `/v1/prepare` | Apply the reviewed transaction using `X-Orbit-Play-Review: proof` |
| GET | `/v1/restore` | Review a compatible stored backup for the active user |
| POST | `/v1/restore` | Restore using its separate review proof |
| GET | `/v1/diagnostics` | Numeric protocol, pairing state, last native pair/preparation error codes |
| GET | `/v1/log` | The helper's log as `{"log": "..."}`: the older file, then the current one |

A proof is random, single-use, expires after 120 seconds, and is bound to the
operation, active user and complete snapshot. An intervening review invalidates
the previous one. Pairing excludes preparation. Cancel works at worker boundaries;
it cannot interrupt a hung native API. Restart the helper in that case.

The app's browser interface never receives the proof or raw account ID. It receives only the
review kind and whether a new identity would be assigned. The backend sends the
proof after explicit user confirmation and another identity check. Clients must
show the changes, require explicit acceptance of the risk to existing saves for
a new identity, and never commit automatically from detection alone. Every valid
user slot, including slot 1, can opt in.

Preparation failures include `review_required`, `snapshot_failed`,
`backup_failed`, `backup_invalid`, `already_prepared`, `recovery_required`,
`restore_conflict`, and `no_backup`. A failed transaction may have changed part of
the configuration: `recovery_required` means review Restore, not repeat Prepare.
Diagnostic responses contain no name, address, account ID, PIN, token or file data.

Beta.2 adds numeric `preparation_key` (the base registry field ID, with no user
slot) and `preparation_step`: 0 none, 1 registry read, 2 unterminated string,
3 home directory, 4 config read, 5 NP directory, 6 auth read, 7 registry write.
Beta.6 adds 8 registry read-back mismatch, 9 config write/verification, and
10 auth write/verification. A mismatch reports an explicit I/O error.
These accompany `preparation_native_code` and allow a firmware mismatch to be
identified without exporting any setting value. Older helpers omit these fields.
The console-only `/` page and startup notification show the current private IPv4
address beside the trust code. The address is not included in diagnostics or health.

Beta.3 includes the process PID in health and the product version in its startup
notification. The computer app requires its exact product version, checks it before
trust, status refresh, preparation review and confirmed writes, and exports the
validated helper version in diagnostics. Protocol compatibility alone does not
establish a matching preview build. A version mismatch invalidates any outstanding
review and returns the app to Find console without applying preparation.

0.8.0 adds a helper log that survives a restart: `helper.log` beside the trust code
file, with one older file `helper.log.1`; the current file starts again past 32 KB.
Each line is `[unix time] text`, where the text is fixed wording with numbers
(letters, digits, spaces and `.,:;()_+-` only): the helper starting and stopping,
each stream, pairing and account setup from start to end with the step, native
code and time taken, why a stream ended, refused trust codes, and whether the
temporary settings were put back. It never holds a name, address, account ID, PIN,
code, token or key. `GET /v1/log` returns it to a trusted computer only; the app
keeps only lines of that shape when it adds them to its diagnostics export.

0.8.0 also lets a computer stay trusted after the helper or the PS5 restarts. The
bearer token from `/v1/unlock` still ends with its helper; right after unlocking,
the app asks `POST /v1/trust/key` for a **home key** and from then on sends it as
its bearer token. Only the token from the trust code gets a key (a saved key gets
403 `trust_code`), so each key stands for one entry of the code; 500 `trust_key`
means it could not be saved, and the computer keeps the token it has. A home key
opens every route the token does, but never through Orbit Link, where it is
refused like a wrong token: away from home a computer uses its away key (below).
The helper keeps up to eight home keys (the newest) in `/data/orbit-play/home-keys`
(mode 0600). `POST /v1/trust/forget` with a home key removes that one key, for a
computer that forgets this PS5; with the trust code's token it changes nothing,
and with an away key it returns 403 `link_home`.

The console's **Trusted computers** page (`GET /computers`, linked from the console
page) shows how many home keys and away keys are saved. Its **Forget computers**
button (`POST /forget-computers`, accepted like `/away-code` only from the
console's own browser) removes every home key and away key and replaces the trust
code and its bearer token, so every computer needs the new code. A stream in
progress stops within its lease, because its renewals are refused.

Only one helper can bind the service port. A duplicate reports the collision and
exits; it never replaces or terminates the existing helper. Replacing the on-disk
ELF has no effect on an already running process.

Successful preparation/restore commits return `state: settings_saved`. This
confirms verified settings writes, not native NP readiness or working streaming.
The helper separately prepares the live connection on the verified 13.60 layout.

## Temporary live connection

`GET /v1/session` returns the selected user fields and a random `proof`, valid
for 30 seconds. The computer app verifies that identity against the selected profile.
Send this proof as `X-Orbit-Play-Review` with `POST /v1/pair` or
`POST /v1/session`. Pairing consumes the review and owns its temporary state
until completion, cancellation or timeout. Playback returns `state: active`;
repeat its POST every ten seconds to renew a 45-second lease. Review and the
first POST need the selected user in the foreground; renewals only need that
user to stay logged in, so someone else can play in the foreground meanwhile,
as with the PS5's own Remote Play. Both responses
include `live_repair`: `true` when the helper prepared the live connection
below, `false` when it was skipped. Send
`POST /v1/session/end` with the same proof after stopping the player.

Since 0.6.0, `POST /v1/quit` asks the helper to exit so the computer app can
start its own version in its place. It needs the trusted token or a home key on
the local network; through Orbit Link it returns 403 `link_home`. During pairing or a
playback lease it returns 409 `streaming` and keeps running. Otherwise it
answers 202 `{"state":"stopping"}` and exits as it does on `SIGTERM`, restoring
any temporary state first. Earlier helpers answer 404; the app then stops them
through Payload Manager's process stop, which also sends `SIGTERM`.

The helper locates a firmware-checked NP object and only fills an empty cached
account ID/environment from that profile's existing registry identity. It uses
the native UserService API to temporarily enable that user's RemotePlayAllowed
permission. It neither pauses ShellUI nor sets authentication, age, role or
parental-control fields. Already-correct values are retained without taking
ownership of them. Exact prior values are restored when pairing/playback ends,
the playback lease expires, the selected profile logs out, or the helper exits
through SIGTERM/SIGINT. A force kill or console fault cannot guarantee cleanup.

Pairing, playback and persistent preparation exclude each other. Expired or
mismatched proofs return `session_expired`. On 13.60 with an unknown layout, or
an NP state the helper does not recognise, the repair stops before any write and
the request continues with `live_repair: false`; the lease still applies, but
renewals do not retry the repair. Other repair failures return `live_failed`. A
failed rollback returns `live_recovery` and blocks further acquisitions.
Rollback verifies the original registry identity and NP object, including after
a foreground switch, and refuses concurrent unrelated changes.

Since 0.8.0 an answer with `live_repair: true` also has `live_mode`: `full` for
the 13.60 repair above, or `permission` on other firmware. There the helper uses
none of the 13.60 layout: it calls the console's exported
`sceUserServiceGetIsRemotePlayAllowed` and `sceUserServiceSetIsRemotePlayAllowed`
for the reviewed profile, turns the permission on when it is off, and puts the
earlier value back when the pairing or lease ends. Nothing is set unless the
getter proved that it reports the value (asked twice over different starting
values, the same 0 or 1 both times), and each set is read back. If a function is
missing, the profile no longer matches or any call fails with nothing left
changed, the request continues with `live_repair: false`, as before 0.8.0; only
a permission that could not be put back returns `live_recovery`.

Diagnostics add numeric `live_native_code`, `live_step` and `live_pending`;
they do not expose pointers, account data or proofs. Steps: 1 identity,
2 layout/object, 3 permission API, 4 cache, 5 permission, 6 active, 7 validation,
9 rollback. Other firmware uses steps 1, 3, 5, 6, 7 and 9.

## Games and power

Since 0.8.0, for a trusted computer, at home or through Orbit Link (all body-free):

| Method | Path | Result |
| --- | --- | --- |
| GET | `/v1/games` | `{"games":[{"id","name","platform"}]}`: the installed games and apps, at most 300 |
| POST | `/v1/games/<title ID>/launch` | Start a listed game for the running stream: `{"state":"started"}` |
| POST | `/v1/power/off` | Ask the PS5 to turn itself off: 202 `{"state":"turning_off"}` |

The list is read from folder names and param files only: each title-ID folder
of `/user/app` and of `/mnt/ext0` and `/mnt/ext1`'s `user/app` and
`ps5/user/app`, and each title-ID folder of `/user/appmeta` and
`/user/appmeta/external` that holds a name. The name is the default language's
`titleName` from `param.json`, or `TITLE` from `param.sfo`, as one line of valid
UTF-8 of at most 127 bytes; a title without one is listed by its ID. `platform`
is `ps5`, `ps4` or `unknown`. Orbit Play's own home-screen icon is left out.

A launch needs `X-Orbit-Play-Review` with the proof of the stream in progress,
the stream's user in the foreground and a title ID from the list: otherwise 409
`session_expired`, or 404 `game`. The helper calls `sceLncUtilLaunchApp` (a
SystemService export found by name) for that user; the console's refusal returns
409 `game_failed` and its code goes to the log, never the title. The stream is
not affected either way.

`/v1/power/off` returns 409 `streaming` during pairing or a playback lease.
Otherwise the helper calls `sceShellCoreUtilRequestShutdown`, as Orbit Store does
when its downloads are done; a refusal returns 409 `power_failed`. The console's
shutdown then ends the helper as a `SIGTERM` does.

## Play away from home (Orbit Link)

Helpers that report `link: true` in health include Orbit Link's engine. Its
routes need the bearer token (or an away key, below); setup values travel in
headers because requests have no body:

| Method | Path | Headers | Result |
| --- | --- | --- | --- |
| GET | `/v1/link` | | Orbit Link's status: `configured`, `public_server`, and once set up `device` (`name`, `address`, `network`, `server`, `key`), `server.state`, `peers` and `forwards` |
| POST | `/v1/link/setup` | `X-Orbit-Play-Link-Server` (empty: Orbit Play's server), `X-Orbit-Play-Link-Network` (a new network's name) or `X-Orbit-Play-Link-Code` (join an existing one) | Joins or creates a network |
| POST | `/v1/link/invite` | | A one-time `code` and `expires_in` seconds for another device |
| POST | `/v1/link/key` | | A new away key for the calling computer; needs the bearer token or a home key, so an away key can't make more (403 `link_home`) |
| POST | `/v1/link/leave` | | Leaves the network and ends every away key |
| POST | `/v1/link/restart` | | Reconnects with the saved setup |

Setup, invitations and leaving wait for the Orbit Link server on their own thread,
so the helper keeps answering. Orbit Link's own answers pass through: success is
200 with `ok: true`, a refusal 409 with `ok: false` and an English `error` that
can quote the server, so clients should show their own text. `link_unavailable`
(503) means the engine could not start; `link_busy` (503) that four calls are
already waiting.

Orbit Link reaches the console's services from the console's loopback address.
The helper asks the engine whether a loopback connection is one of these: such a
connection never gets the console page or trust code. An away key is accepted only
on these connections; on the home network it is refused like a wrong token. The
helper keeps up to eight away keys (the newest) in `/data/orbit-play/link`, so
they outlive restarts, unlike the bearer token. A home key gets an away key like
the bearer token does.

A computer away from home connects to `127.0.0.1` on its own Orbit Link forwards
of TCP 34179 and the Remote Play ports (TCP 9295, UDP 9295, 9296, 9297 and 9302), and
keeps identifying the console by its home address. Registration's search (UDP 9295)
goes to the forward too, so pairing works through Orbit Link.

**Set up from anywhere.** The console page (`GET /` from the console's own browser,
`Host: 127.0.0.1:34179`) links to `GET /away`, whose **Get a code** button posts to
`/away-code`. That request is accepted only from the console's browser, with that
Host and, when sent, a matching Origin; Orbit Link's connections never get it. It
joins Orbit Play's server first if Orbit Link isn't set up, then shows a one-time
join code (valid for the server's invitation time, 30 minutes on Orbit Play's
server) beside the trust code. A computer on another network joins with the code,
reaches the helper through Orbit Link, unlocks it with the trust code like at home,
reads the console's home address from `/v1/link` (the console's own `candidates`)
and asks for an away key with its new bearer token. Like the `/v1/link` routes,
`/away-code` waits for the server on its own thread, so the helper keeps answering;
when four calls are already waiting, the page says the console is busy.

The console-browser routes, never served through Orbit Link:

| Method | Path | Result |
| --- | --- | --- |
| GET | `/` | The console page: address and trust code |
| GET | `/away` | Play away from home, with **Get a code** |
| POST | `/away-code` | The away page with a one-time away code, or why there is none |
| GET | `/computers` | Trusted computers: how many are saved, with **Forget computers** |
| POST | `/forget-computers` | Forgets every computer and makes a new trust code |

`/data/orbit-play/link` holds `orbit-link.json` (the setup), `orbit-link.log`,
`away-keys`, and while Orbit Link starts, a `starting` marker. If the helper dies
within 30 s of starting Orbit Link, the next start renames the setup to
`orbit-link.json.stopped` and says so in a notification. The helper logs to
`/data/orbit-play/helper.log` (with `helper.log.1`, about 64 KiB together) and reopens its TCP 34179 listener
after a network change.
