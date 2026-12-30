#!/usr/bin/env bash
# রিস্টার্টের পর কিছু মুছে গেলে নিজে থেকেই আবার ইনস্টল করে
set -e
cd "$(dirname "$0")"
if ! command -v ffmpeg >/dev/null || [ ! -f /usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf ]; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq ffmpeg fonts-noto-core
fi
python3 -m pip install -q -r requirements.txt
python3 -m pip install -q piper-tts || echo "Piper ইনস্টল হয়নি; দরকার হলে আবার চেষ্টা হবে"
python3 -m pip install -q --upgrade edge-tts     # পুরোনো সংস্করণ Microsoft-এ 403 পায়
python3 -m playwright install --with-deps chromium      # প্ল্যান যাচাই (না এঁকে মাপা) ও SVG → PNG
(cd remotion && npm install --no-audit --no-fund)          # রেন্ডারার: Remotion (Node 18+)
# সাধারণ সেটিং .env.example থেকে (শুধু মান-দেওয়া লাইন; HF_REPO-র নমুনা মান বাদ), তারপর .env (APP_ENV): .env-এর মানই চূড়ান্ত
set -a
. <(grep -E '^[A-Z_0-9]+=[^[:space:]#]' .env.example | grep -v '^HF_REPO=' | tr -d '\r')
. ./.env
set +a
export HF_HUB_DISABLE_PROGRESS_BARS=1     # লগে আপলোড-বারের ভিড় কমানো
PYTHONUNBUFFERED=1 python3 -u director_graph.py
