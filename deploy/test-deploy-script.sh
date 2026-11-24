#!/usr/bin/env bash
# Lightweight checks for the Linux deployment script.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT/deploy/deploy-linux.sh"

bash -n "$SCRIPT"
bash "$SCRIPT" --help >/dev/null

printf 'Deploy script checks passed.\n'
