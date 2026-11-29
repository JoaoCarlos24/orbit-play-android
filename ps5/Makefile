.DEFAULT_GOAL := help
SDK_IMAGE ?= orbit-play-sdk:0.5
PYTHON ?= python3
CC := clang
TEST_PORT ?= 34180
TEST_HELPER := build/helper-test-$(TEST_PORT)

LINK_TEST_PORT ?= 34190
LINK_TEST_HELPER := build/helper-link-test-$(LINK_TEST_PORT)
LINK_RELEASE := ../link/target/release
CARGO ?= cargo
# Rust's standard library needs these when linked into a C program.
LINK_HOST_LIBS := $(if $(filter Darwin,$(shell uname -s)),-framework CoreFoundation -framework Security,-ldl -lm)
# Same macOS target as the app, for the Rust and C objects alike.
export MACOSX_DEPLOYMENT_TARGET ?= 26.0

.PHONY: help sdk-image payload test link-binaries test-link
help:
	@echo 'make sdk-image | payload | test | test-link'
sdk-image:
	docker build -f tools/Dockerfile.sdk -t $(SDK_IMAGE) tools
# The whole repository is mounted: Orbit Link's engine (../link) is part of the payload.
# Cargo downloads the locked crates into a volume the first time.
payload: build/generated/launcher.h build/generated/version.h build/generated/web.h
	docker run --rm --entrypoint /bin/bash -v "$(abspath ..):/work" -w /work/ps5 \
		-v orbit-play-cargo:/usr/local/cargo/registry -v orbit-play-link-target:/link-target \
		-e CARGO_TARGET_DIR=/link-target -e ORBIT_LINK_PUBLIC_SERVER $(SDK_IMAGE) tools/build-payload.sh
build/generated/launcher.h: tools/embed-launcher.py launcher/sce_sys/param.json launcher/sce_sys/icon0.png
	$(PYTHON) tools/embed-launcher.py
build/generated/version.h: ../VERSION ../tools/version-header.py
	$(PYTHON) ../tools/version-header.py ../VERSION $@
build/generated/web.h: tools/embed-web.py payload/main.c $(wildcard ../i18n/*.json) web/index.html web/away.html web/computers.html web/style.css ../assets/brand/orbit-mark.png ../assets/brand/orbit-play-wordmark.png ../assets/brand/bitpress-background.png ../assets/fonts/PixelifySans.ttf
	$(PYTHON) tools/embed-web.py
$(TEST_HELPER): build/generated/version.h build/generated/web.h payload/main.c payload/platform_mock.c payload/platform.h payload/preparation.c payload/preparation.h payload/live.h payload/link.h payload/link_mock.c payload/games.c payload/games.h
	@mkdir -p build
	$(CC) -std=c11 -O2 -Wall -Wextra -Werror -DSF_TEST -DSF_PORT=$(TEST_PORT) -DSF_LIVE_TTL=2 -Ibuild/generated -pthread payload/main.c payload/preparation.c payload/games.c payload/platform_mock.c payload/link_mock.c -o $@
build/cache-test: payload/cache_sync.c payload/cache_sync.h tests/test_cache_sync.c
	@mkdir -p build
	$(CC) -std=c11 -O2 -Wall -Wextra -Werror -Ipayload payload/cache_sync.c tests/test_cache_sync.c -o $@
build/permission-test: payload/permission_sync.c payload/permission_sync.h tests/test_permission_sync.c
	@mkdir -p build
	$(CC) -std=c11 -O2 -Wall -Wextra -Werror -Ipayload payload/permission_sync.c tests/test_permission_sync.c -o $@
test: $(TEST_HELPER) build/cache-test build/permission-test
	./build/cache-test
	./build/permission-test
	SF_TEST_PORT=$(TEST_PORT) $(PYTHON) -m unittest discover -s tests -v
# The helper with the real Orbit Link engine, built for this computer, and a
# real server and computer node: play away from home end to end, without a PS5.
link-binaries:
	cd ../link && $(CARGO) build --release --locked -p link-ps5 -p link-node -p link-server
$(LINK_TEST_HELPER): link-binaries build/generated/version.h build/generated/web.h payload/main.c payload/platform_mock.c payload/platform.h payload/preparation.c payload/preparation.h payload/live.h payload/link.h payload/games.c payload/games.h
	@mkdir -p build
	$(CC) -std=c11 -O2 -Wall -Wextra -Werror -DSF_TEST -DSF_PORT=$(LINK_TEST_PORT) -DSF_LIVE_TTL=2 -Ibuild/generated -pthread payload/main.c payload/preparation.c payload/games.c payload/platform_mock.c $(LINK_RELEASE)/liblink_ps5.a $(LINK_HOST_LIBS) -o $@
test-link: $(LINK_TEST_HELPER)
	SF_LINK_TEST_PORT=$(LINK_TEST_PORT) SF_LINK_BIN=$(abspath $(LINK_RELEASE)) $(PYTHON) -m unittest discover -s tests -p 'test_link_e2e.py' -v
