#!/usr/bin/env bash
set -euo pipefail
if [[ -z "${BME_SYNTHETIC_DIR:-}" ]]; then
  echo 'Set BME_SYNTHETIC_DIR to a dedicated synthetic-data directory outside this repository.' >&2
  exit 2
fi
if [[ ! "$BME_SYNTHETIC_DIR" =~ ^/tmp/bme-synthetic-[A-Za-z0-9_-]+$ ]]; then
  echo "BME_SYNTHETIC_DIR must be a simple /tmp/bme-synthetic-* path." >&2
  exit 2
fi
mkdir -p -m 700 -- "$BME_SYNTHETIC_DIR"
export RESEARCH_DATA_DIR="$BME_SYNTHETIC_DIR"
export RESEARCH_PRIVACY_MODE=local ALLOW_EXTERNAL_AI_DATA=false ALLOW_EXTERNAL_GEOCODING=false ALLOW_EXTERNAL_TELEMETRY=false BME_SYNTHETIC_ONLY=true
cd "$(dirname "$0")"
/usr/bin/tsc -p frontend/tsconfig.json
if [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python -m backend.app
fi
exec python3 -m backend.app
