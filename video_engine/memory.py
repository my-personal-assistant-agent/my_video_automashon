"""একই বিষয়ে ঘুরপাক ঠেকানো: কী বানানোর চেষ্টা হয়েছে তার স্থায়ী খাতা (ব্যর্থ বা আটকে রাখা ভিডিওও গোনা হয়),
কাছাকাছি বিষয় চেনা, আর blocked_topics.txt-এর নিষিদ্ধ শব্দ।"""
import os, re
from tools import hf_tools as store
from tools.net import safe

BASE = os.path.dirname(os.path.abspath(__file__))
BLOCK_FILE = os.path.join(BASE, "blocked_topics.txt")
REMOTE, KEEP = "memory/topics.json", 200

def blocked_words():
    try:
        with open(BLOCK_FILE, encoding="utf-8") as f:
            return [x.strip().lower() for x in f if x.strip() and not x.startswith("#")]
    except OSError:
        return []

def blocked(text):
    low = str(text or "").lower()
    return any(w in low for w in blocked_words())

def scrub(data):
    """পুরোনো পাঠ/বিশ্লেষণ থেকে নিষিদ্ধ বিষয়ের অংশ ছেঁটে ফেলা, যাতে প্রম্পটে ঢুকে আবার টেনে না আনে"""
    if isinstance(data, dict):
        return {k: scrub(v) for k, v in data.items() if not (isinstance(v, str) and blocked(v))}
    if isinstance(data, list):
        return [scrub(v) for v in data if not (isinstance(v, str) and blocked(v))]
    return data

def _words(text):
    return {w[:4] for w in re.findall(r"[\u0980-\u09ffa-z0-9]+", str(text).lower()) if len(w) > 2}

def _grams(text):
    s = " ".join(re.findall(r"[\u0980-\u09ffa-z0-9]+", str(text).lower()))
    return {s[i:i + 3] for i in range(len(s) - 2)}

def similar(a, b):
    x, y = _words(a), _words(b)
    same = len(x & y)
    if same >= 2 and same / min(len(x), len(y)) >= .6:
        return True
    g, h = _grams(a), _grams(b)
    return bool(g and h) and len(g & h) / len(g | h) >= .45

def repeats(text, past):
    return next((p for p in past if p and similar(text, p)), None)

def past():
    try:
        rows = store.safe_get(REMOTE, []) if store.enabled() else []
    except Exception as e:
        print("বিষয়-খাতা পড়া যায়নি:", safe(e)[:100])
        return []
    return [str(r) for r in rows if r] if isinstance(rows, list) else []

def add(*texts):
    if not store.enabled():
        return
    try:
        store.put(REMOTE, (past() + [t for t in texts if t])[-KEEP:])
    except Exception as e:
        print("বিষয়-খাতা লেখা যায়নি:", safe(e)[:100])
