#!/usr/bin/env bash
# Lancé par cron le vendredi matin : l'épisode de la semaine (FR et EN). Voir README.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
export PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"
.venv/bin/python -m podcast weekly >> "logs/$(date +%F).log" 2>&1
