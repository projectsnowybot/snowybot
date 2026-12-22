#!/usr/bin/env bash
set -euo pipefail

sudo apt update
sudo apt install -y python3-venv python3-pip binutils

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install pyinstaller cryptography pwinput qasync PyQt5 PyQtWebEngine

pyinstaller --noconfirm --clean \
  --onefile \
  --name snowy-bot \
  --add-data "bot_state.seed.json:." \
  --add-data "bot_master_state.seed.json:." \
  --hidden-import=qasync \
  --hidden-import=pwinput \
  --hidden-import=cryptography.fernet \
  --collect-all PyQtWebEngine \
  bot_clean_bundled.py

chmod +x dist/snowy-bot
echo "Built dist/snowy-bot"
