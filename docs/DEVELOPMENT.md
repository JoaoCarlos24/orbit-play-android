# Building Orbit Play

The app, the PS5 helper and Orbit Link (`link/`) live in this repository and use
the root `VERSION` (Orbit Link's crates carry the same version). The
public `orbit-play-ps5` repository holds user documentation and release feeds;
the tools expect a checkout of it at `../orbit-play` (see [discovery](DISCOVERY.md)).
Run these commands from the repository root:

```sh
make setup       # create the Mac environment and install build dependencies
make check-docs  # check links here and the public catalogue, feed and README
make test        # shared tooling, app, PS5 fixture and Orbit Link tests; no console contacted
make desktop     # open the Mac app from source
make helper      # build the helper and make it downloadable in the source app
make sdk-image   # build the PS5 build image once (orbit-play-sdk:0.5)
make link-nodes  # build the Orbit Link node for every platform the app ships on
make release     # build, verify and assemble one combined local release
```

The build host is Apple Silicon on macOS 26+ with Python 3.14. The Mac dependency
set is pinned in [`app/locks`](../app/locks/). Install the
[native engine build prerequisites](NATIVE_ENGINE.md) before `make setup`;
setup builds the controller-state fix from pinned source. Payload compilation uses Docker
with PS5 Payload SDK v0.43 at `/opt/ps5-payload-sdk` and Rust 1.95 in the
`orbit-play-sdk:0.5` image; create it once with `make sdk-image` from
[`ps5/tools/Dockerfile.sdk`](../ps5/tools/Dockerfile.sdk). Override `SDK_IMAGE` when
needed. The helper links in Orbit Link's engine from [`link/`](../link/), so the first
payload build downloads the crates pinned in `link/Cargo.lock` into a Docker volume.

`make link-nodes` builds the Orbit Link node that the app bundles for play away from
home: Linux x64 and arm64 and Windows x64 in Docker, and both Mac architectures on a
Mac, in `link/dist/node/<platform>/`. Packaging takes the node for its own platform
from there. `make test` also needs Docker and Rust on the Mac: it runs Orbit Link's
unit tests, the helper with the real Orbit Link engine against a real server and
node (`make -C ps5 test-link`), and [`tests/away`](../tests/away/run.sh), which plays
away from home between two simulated homes behind NAT routers.

```text
app/        Computer app: UI, engine integration and per-OS packaging
ps5/        PS5 helper, launcher and native/mock platforms
link/       Orbit Link: engine, computer node, server and PS5 runtime adapters
docs/       Beta, build, release and discovery documentation
tools/      Combined release, source archive and documentation checks
tests/      Shared release-tool tests and the away-from-home test
assets/     Brand masters, fonts and the share-card source
VERSION     Product version used by both components
```

See the [Mac guide](../app/README.md) and [PS5 guide](../ps5/README.md) for component
commands, and the [release guide](RELEASING.md) for assembly. Tests and builds do
not deploy to the PS5 or prove hardware compatibility.
