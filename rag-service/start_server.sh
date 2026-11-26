#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Load optional .env overrides if present
if [ -f "$SCRIPT_DIR/.env" ]; then
    set -a
    # shellcheck disable=SC1091
    source "$SCRIPT_DIR/.env"
    set +a
fi

# Bypass proxies for local loopback requests
export http_proxy=""
export https_proxy=""
export ALL_PROXY=""
export HTTP_PROXY=""
export HTTPS_PROXY=""
export no_proxy="localhost,127.0.0.1"

export PORT="${PORT:-8765}"
export VAULT_PATH="${VAULT_PATH:-/mnt/d/Obsidian/AgentKB}"
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export TRANSFORMERS_OFFLINE="${TRANSFORMERS_OFFLINE:-1}"

exec "$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/server.py"
