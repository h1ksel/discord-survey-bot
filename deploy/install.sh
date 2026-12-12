#!/usr/bin/env bash
# One-time setup on a fresh Ubuntu 24.04 VM: venv, dependencies, systemd service.
# Run from the repo folder: bash deploy/install.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_USER="$(id -un)"

sudo apt-get update
sudo apt-get install -y python3 python3-venv git sqlite3

python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

if [ ! -f "$APP_DIR/.env" ]; then
    cp "$APP_DIR/.env.example" "$APP_DIR/.env"
    chmod 600 "$APP_DIR/.env"
    echo "Created .env from .env.example: fill it in (nano .env), then run this script again."
    exit 0
fi

# Fill the unit template with this user and folder.
sed -e "s|__USER__|$APP_USER|g" -e "s|__DIR__|$APP_DIR|g" \
    "$APP_DIR/deploy/survey-bot.service" | sudo tee /etc/systemd/system/survey-bot.service > /dev/null

sudo systemctl daemon-reload
sudo systemctl enable --now survey-bot
sudo systemctl status survey-bot --no-pager
