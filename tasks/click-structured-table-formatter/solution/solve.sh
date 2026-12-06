#!/bin/bash
set -euo pipefail

cd /app
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
git apply --whitespace=nowarn "${SCRIPT_DIR}/reference.patch"
pip install --no-cache-dir --no-deps -e . >/dev/null 2>&1 || true
