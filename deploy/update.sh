#!/usr/bin/env bash
# Pull the latest code and restart the service. Run on the VM: bash deploy/update.sh
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
git pull
.venv/bin/pip install -r requirements.txt --quiet
sudo systemctl restart survey-bot
sudo systemctl status survey-bot --no-pager
