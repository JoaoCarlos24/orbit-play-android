# One product, one release

Run all commands from the repository root. The supported build host is Apple
Silicon with macOS 26+, Python 3.14, the pinned Mac environment and rustup for
Orbit Link. Docker must have the PS5 build image (`make sdk-image`) available
locally.

1. Update `VERSION` once for the product, and Orbit Link's version to match
   (`[workspace.package] version` in `link/Cargo.toml`, then `cargo update -w` in
   `link/` for `Cargo.lock`): `orbit-link-node --version` and the helper's
   `/v1/link` report it. Keep the firmware/support matrix and
   beta checklist accurate; a build does not establish hardware compatibility.
   Keep `../orbit-play/catalogue.json` and its feed on the latest published release
   while preparing the next build, and run `make check-docs`.
   Use a plain version such as `0.3.0`, tag `v0.3.0`, and title
   **Orbit Play 0.3.0 (Beta)**. Keep GitHub's Pre-release flag off.
2. Install the [native prerequisites](NATIVE_ENGINE.md), then run `make setup`
   when creating or updating the build environment. Packaging requires the
   patched engine `0.3.3+orbitplay.3`. After a PyQt6-Qt6 update, run
   `app/.venv/bin/python app/tools/qt-notices.py` and commit the new
   `app/licenses/qt-<version>-notices.txt`; packaging requires it.
3. Run `make link-nodes` once, before building any platform: every platform's
   package bundles its Orbit Link node from `link/dist/node/`, so copy the
   `windows-x64` node to the Windows machine with the source. Then run
   `make release` (or `make release SDK_IMAGE=your-sdk-image`). This runs all
   tests, builds the PS5 ELF, bundles that ELF with the Mac app, builds a DMG,
   verifies relocation/offline imports and the DMG, and creates the combined
   source archive and checksum manifest. The other builds in `dist/<platform>/`
   (Linux AppImages from Docker, the Intel DMG, and the Windows zip and setup
   program copied from the Windows machine's `dist/windows-x64/`) are included
   when their build
   record matches this release's app source (`tools/source-fingerprint.py`), PS5
   helper and Orbit Link node, so rebuild every platform after a code change; `--require` makes
   platforms mandatory, and `--hardware-verified` marks `release.json` as verified
   once every beta gate has passed for these builds (pass both through
   `make release RELEASE_ARGS="..."`). The release also gets
   `orbit-play-<version>-third-party-source.tar` with the exact source of every
   GPL, LGPL and AGPL component those builds ship (see [dependencies](DEPENDENCIES.md));
   this step downloads sources and needs network access.
4. Review `dist/<version>/release.json`, `SHA256SUMS` and the beta release gates.
   All files for one release are in this directory. Upload its entire contents
   to one release.
5. Prepare a draft in the public `orbit-play-ps5` repository: attach every file to one
   release there, verify the uploaded downloads, then update its catalogue,
   Payload Manager feed and README using the [discovery checklist](DISCOVERY.md)
   only after the release is published. Keep the previous published release in
   the catalogue and feed while the next release is a draft. Before the first
   release, keep the catalogue unavailable and feed empty.

The release script builds into a private staging directory. A completed existing
release for the same version moves to ignored `.cache/release-backups/` before
replacement; a failed build does not overwrite it. No release is published by
`make release`, and it never contacts a PS5.

The root `VERSION` is included in the frozen Mac application and compiled into
the PS5 helper's health response. Protocol revision is independent of product
version. The Mac manifest records the exact bundled helper checksum; the shared
release verifier requires it to match the standalone ELF.

The source archive uses non-ignored repository files, has a per-file checksum
manifest, and excludes Git metadata, environments, builds, logs, local state and
files that are not part of the product, such as working notes and instructions
for coding agents. From an extracted source archive, its file manifest replaces
Git discovery when rebuilding the archive. The source builds without any other
repository or local path.

Component development targets remain available with `make -C app ...` and
`make -C ps5 ...`; use the root `make release` to assemble deliverables. The
resulting DMG is ad-hoc signed. Beta releases are non-notarized and use the manual
Privacy & Security → Open Anyway flow documented in the DMG's READ ME and the
release's INSTALL.txt. Developer ID signing and notarization are deferred for
this route. Clean-machine installation, real-console validation and the remaining
distribution checks still apply. A local copy on the development Mac does not
reproduce first launch after a browser download on a new Mac.
