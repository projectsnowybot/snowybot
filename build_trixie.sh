#!/bin/bash
sudo apt update
sudo apt install -y pyinstaller python3-qasync python3-cffi python3-setuptools python3-cryptography python3-pip python3-pyqt5 python3-pyqt5.qtwebengine python3

pip install pwinput --break-system-packages

pyinstaller --noconfirm --clean \
  --onefile \
  --name snowy-bot \
  --add-data "bot_state.seed.json:." \
  --add-data "bot_master_state.seed.json:." \
  --hidden-import=qasync \
  --hidden-import=pwinput \
  --hidden-import=cryptography \
  --hidden-import=cffi \
  --hidden-import=cryptography.fernet \
  --collect-all PyQtWebEngine \
  bot_clean_bundled.py

chmod +x dist/snowy-bot
echo "Built dist/snowy-bot"
