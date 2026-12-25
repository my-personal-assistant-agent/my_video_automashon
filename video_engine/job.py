"""চলমান কাজের ফোল্ডার, ইতিহাস, শেষ ভিডিও রাখা"""
import os, json, time, shutil, subprocess

BASE = os.path.dirname(os.path.abspath(__file__))
JOB = os.path.join(BASE, "job")
OUTBOX = os.path.join(BASE, "outbox")
HISTORY = os.path.join(BASE, "history.json")

def past_titles():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)[-40:]
    except (OSError, ValueError):
        return []

def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], text=True))

def finish():
    final = os.path.join(JOB, "final.mp4")
    if os.path.exists(final):
        os.makedirs(OUTBOX, exist_ok=True)
        shutil.move(final, os.path.join(OUTBOX, time.strftime("short_%Y%m%d_%H%M%S.mp4")))
        for old in sorted(os.listdir(OUTBOX))[:-3]:
            os.remove(os.path.join(OUTBOX, old))
    shutil.rmtree(JOB, ignore_errors=True)
