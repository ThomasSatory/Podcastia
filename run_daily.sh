#!/usr/bin/env bash
# Lancé par cron du lundi au vendredi. Voir README.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
export PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"
.venv/bin/python -m podcast daily >> "logs/$(date +%F).log" 2>&1
