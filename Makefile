PYTHON ?= python3
APP_PYTHON := $(CURDIR)/app/.venv/bin/python
SDK_IMAGE ?= orbit-play-sdk:0.5
# Extra tools/release.py options, for example --require or --hardware-verified.
RELEASE_ARGS ?=
PUBLIC ?= $(CURDIR)/../orbit-play
.DEFAULT_GOAL := help
.PHONY: help setup run desktop check-docs test sdk-image payload helper link-nodes package installer release
help:
	@echo 'make setup | run | desktop | check-docs | test | sdk-image | payload | helper | link-nodes | package | installer | release'
setup:
	$(MAKE) -C app setup PYTHON="$(PYTHON)"
	$(APP_PYTHON) -m pip install -r app/requirements-build.txt
run:
	$(MAKE) -C app run
desktop:
	$(MAKE) -C app desktop
check-docs:
	if [ -d "$(PUBLIC)" ]; then $(PYTHON) tools/check-discovery.py --public "$(PUBLIC)"; else $(PYTHON) tools/check-discovery.py; fi
test: check-docs
	$(PYTHON) -m unittest discover -s tests -v
	$(MAKE) -C app test PYTHON="$(APP_PYTHON)"
	$(MAKE) -C ps5 test PYTHON="$(PYTHON)"
	cd link && cargo test --locked --workspace --exclude link-ps5
	$(MAKE) -C ps5 test-link PYTHON="$(PYTHON)"
	tests/away/run.sh
sdk-image:
	$(MAKE) -C ps5 sdk-image SDK_IMAGE="$(SDK_IMAGE)"
payload:
	$(MAKE) -C ps5 payload SDK_IMAGE="$(SDK_IMAGE)" PYTHON="$(PYTHON)"
# Orbit Link's computer node for every platform, bundled by package and installer.
link-nodes:
	link/tools/build-nodes.sh
helper: payload
	@mkdir -p app/resources
	cp ps5/build/orbit-play.elf app/resources/orbit-play.elf
package: payload
	$(MAKE) -C app package HELPER="$(CURDIR)/ps5/build/orbit-play.elf"
installer: payload
	$(MAKE) -C app installer HELPER="$(CURDIR)/ps5/build/orbit-play.elf"
release:
	$(APP_PYTHON) tools/release.py --sdk-image "$(SDK_IMAGE)" $(RELEASE_ARGS)
