# Orbit Play source

This is the source repository for Orbit Play: the computer app in [`app/`](app/),
the PS5 helper in [`ps5/`](ps5/), Orbit Link in [`link/`](link/) (the network behind
play away from home: its engine runs inside the helper, its node ships with the app,
and its server introduces the two), and shared build and release tools. User
documentation, the project catalogue, the Payload Manager feed, issues and
releases live in the public
[`saawant12/orbit-play-ps5`](https://github.com/saawant12/orbit-play-ps5)
repository; the tools expect a checkout of it next to this folder, at `../orbit-play`.

Every public release attaches `orbit-play-<version>-source.tar.gz`, built from
this repository by `make release`, so the binaries always ship with their
complete source.

## Build

```sh
make setup       # create the Mac environment and build the patched engine
make test        # tooling, app, PS5 fixture and Orbit Link tests, the helper with the real
                 # engine and the away-from-home Docker test; needs Docker; no console contacted
make check-docs  # source links, plus the public catalogue, feed and README in ../orbit-play
make desktop     # open the app from source
make helper      # build the PS5 helper and make it downloadable in the source app
make link-nodes  # build Orbit Link's computer node for every platform the app ships on
make release     # build, verify and assemble one combined local release in dist/<version>/
```

See the [build guide](docs/DEVELOPMENT.md), [release guide](docs/RELEASING.md),
[beta checklist](docs/BETA.md), [native engine](docs/NATIVE_ENGINE.md) and
[helper protocol](ps5/docs/protocol.md). Component guides: [app](app/README.md),
[PS5 helper](ps5/README.md) and [Orbit Link](link/README.md).

## Licence

The app and shared tooling are **AGPL-3.0-only**; the PS5 helper and Orbit Link's
engine and node are **GPL-3.0-or-later**, and the Orbit Link server is
**AGPL-3.0-or-later**. See the [root licence](LICENSE), [PS5 licence](ps5/LICENSE),
[Orbit Link licences](link/LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
