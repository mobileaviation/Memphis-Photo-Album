#!/usr/bin/env bash
# Lightweight checks for the Linux deployment script.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT/deploy/deploy-linux.sh"

bash -n "$SCRIPT"
bash "$SCRIPT" --help >/dev/null
bash "$SCRIPT" --help | grep -q -- '--path PATH'

printf 'Deploy script checks passed.\n'
