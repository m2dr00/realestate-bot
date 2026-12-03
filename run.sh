#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "[1/4] Creating virtual environment..."
  python3 -m venv .venv
fi

echo "[2/4] Installing dependencies..."
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f ".env" ]; then
  echo "[3/4] Creating .env from .env.example..."
  cp .env.example .env
  echo
  echo "[!] Open .env and set BOT_TOKEN and OWNER_IDS, then run this script again."
  exit 0
fi

echo "[4/4] Starting the bot..."
exec python bot.py
