#!/bin/sh
# Requires uv on the development machine. Review upgrades before replacing locks.
set -eu
cd "$(dirname "$0")/.."
uv pip compile requirements.in --python-version 3.12 --generate-hashes --no-header --output-file requirements.txt
uv pip compile requirements-dev.in --python-version 3.12 --generate-hashes --no-header --output-file requirements-dev.txt
