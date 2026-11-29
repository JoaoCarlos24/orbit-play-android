# Account activation and recovery

Account setup is **experimental**. Beta.8 replaced the template-based setup that
was disabled in beta.7 after a profile-restriction regression with registry-only
activation. Its hardware test target is PS5 13.60, Relapse and Payload Manager
v0.5.2. Tests and compilation do not establish working registration or streaming.

## Reviewed changes

The helper reads the foreground user and resolves its actual user ID to a registry
slot. A one-use review binds the selected user, existing account identity and full
snapshot for 120 seconds. The Mac requires explicit confirmation; a zero-ID user
must additionally accept the risk that creating an ID can make existing saves
inaccessible. Existing nonzero IDs never change. A new profile avoids risking
existing saves, but the helper cannot independently prove that a profile is empty.

Only these fields can change:

| Registry base key | Change |
| --- | --- |
| `125830400` | Generate a random nonzero local ID only if the existing ID is zero |
| `125874183` | Set account environment to `np` |
| `125831168` | Add activation bits `0x1002`, preserving every existing flag bit |
| `125859841` | Enable Remote Play for the selected user |
| `1098973184` | Enable Remote Play globally |

All except the last key are addressed through the selected user's slot. The
activation fields follow [OffAct](https://github.com/ps5-payload-dev/offact/blob/master/main.c),
with bitwise preservation instead of replacing the whole login flag. Whether this
is sufficient for firmware 13.60 remains a hardware question. The helper does not
invent an age, change account role, reset parental restrictions, or fake a PSN
sign-in. No other user's registry slot is written.

`config.dat` and `np/auth.dat` are read for backup but never created, replaced or
deleted by new setup or its recovery. No template is applied. Saved games are
neither read nor backed up. Short configuration files are not interpreted;
symlinks, unreadable files and files over 16 KiB still block the snapshot.

The full snapshot includes the legacy 25 registry fields for backup compatibility.
Auto-login (`125830144`) and voice tutorial (`125882625`) are optional only when
the native read returns exactly `0x800D0203` (invalid registry ID). Other read
failures stop the transaction before any write.

## Durable transaction

Before changing anything, the helper writes a mode-0600 journal at
`/data/orbit-play/preparation-<user-id>.bin`, synchronizes it, atomically renames
it and synchronizes the directory. Builds before 0.2.0 used `/data/smoothflow`;
the helper moves that folder to the new path once when it starts, and never merges
it into an existing folder. The v3 journal retains the v2 binary layout,
with unchanged before/after file snapshots identifying the registry-only path.
Its CRC detects accidental corruption, not tampering by privileged software.
Keep these backups private.

The active user and identity are checked again at commit and before each changed
field. Current values must match the reviewed snapshot. Unchanged fields are
never written. Each setter is read back; the identity is written last. A failed
or interrupted write leaves a pending journal and blocks pairing until reviewed
recovery. There is no automatic retry or silent restore.

These APIs are not a cross-service atomic transaction. Keep the console at the
home screen with the same profile selected during setup. The console may cache
account state; a successful transaction is not proof of native Remote Play
readiness. On firmware 13.60 the helper's temporary live connection repair lets
pairing work without a restart. On other firmware that repair is skipped, so
restart the console after setup before pairing. No other way to refresh account
services without a restart is implemented.
The helper never restarts system daemons or reboots the console itself.

## Recovery

Recovery requires a separate review. For v3 journals it restores only fields the
transaction changed and removes only activation bits it added. Later edits to
unrelated registry values, login flag bits and profile files survive. Conflicting
changes to owned fields block recovery. The original before/after snapshots stay
intact while only the durable transaction state advances; recovery can resume
after interruption or helper restart.

An assigned account ID is retained to avoid orphaning newer saves. Recovery is
therefore not an identity reset. Restoring the global Remote Play flag may disable
Remote Play console-wide. Restoring settings may require a restart for native
services to observe them. A completed restore permits a newly reviewed setup.

Legacy v2 journals remain readable and are bound to both user ID and slot; a
backup for a deleted user must never be applied to a replacement profile. Legacy
recovery restores changed NP files only when they still match a recorded state,
or merges unrelated edits when the original and replacement configuration have
the same size. Conflicts on bytes changed by setup block recovery. Existing
configuration files retain the current account ID alongside the registry ID.
Missing original files can still be removed by legacy recovery. This legacy path
cannot guarantee recovery from arbitrary later firmware/profile changes.
