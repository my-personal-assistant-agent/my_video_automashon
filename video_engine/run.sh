#!/usr/bin/env bash
# রিস্টার্টের পর কিছু মুছে গেলে নিজে থেকেই আবার ইনস্টল করে
set -e
cd "$(dirname "$0")"
if ! command -v ffmpeg >/dev/null || [ ! -f /usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf ]; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq ffmpeg fonts-noto-core
fi
python3 -m pip install -q -r requirements.txt
python3 -m playwright install --with-deps chromium      # PixiJS চালানোর ব্রাউজার
set -a; . ./.env; set +a
export HF_HUB_DISABLE_PROGRESS_BARS=1     # লগে আপলোড-বারের ভিড় কমানো
PYTHONUNBUFFERED=1 python3 -u director_graph.py
