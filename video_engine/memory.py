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

# প্রায় সব শিরোনামে থাকে: এগুলো মিললেই "একই বিষয়" নয় (How does WiFi work ≠ How does GPS work)
STOP = set(("how does do did why what when where which who the and for your our are is can will with from into this that "
            "work works working make makes made get gets about really actually you it its not "
            "কী কি কেন কীভাবে কিভাবে কখন কোথায় কাজ করে করা করি হয় হলো হল আপনার আমাদের আমরা এই সেই যে যেভাবে "
            "থেকে জন্য সাথে কত কোন একটা একটি আসলে").split())

def _tokens(text):
    rows = re.findall(r"[\u0980-\u09ffa-z0-9]+", str(text).lower())
    return [w for w in rows if len(w) > 1 and w not in STOP]

def closeness(a, b):
    """০ (আলাদা) থেকে ১ (একই বিষয়)। সাধারণ প্রশ্ন-শব্দ বাদ দিয়ে মেলানো"""
    ta, tb = _tokens(a), _tokens(b)
    x, y = {w[:4] for w in ta}, {w[:4] for w in tb}
    if not x or not y:
        return 0.0
    if x == y:
        return 1.0
    same = len(x & y)
    words = min(same / min(len(x), len(y)), .99) if same >= 2 else 0.0        # ১.০ শুধু হুবহু একই হলে
    grams = lambda t: {s[i:i + 3] for s in [" ".join(t)] for i in range(len(s) - 2)}
    g, h = grams(ta), grams(tb)
    letters = len(g & h) / len(g | h) if g and h else 0.0
    return max(words if words >= .6 else 0.0, min(letters, .99) if letters >= .5 else 0.0)

def similar(a, b):
    return closeness(a, b) > 0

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
