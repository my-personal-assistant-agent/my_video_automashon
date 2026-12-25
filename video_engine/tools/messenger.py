"""Facebook Messenger-এ রিপোর্ট পাঠানো (Telegram-এর পাশাপাশি)।
নিয়ম (Meta): প্রাপককে গত ২৪ ঘণ্টায় অন্তত একবার আপনার Page-কে মেসেজ দিতে হবে, নইলে পাঠানো যায় না।
তাই জানালা বন্ধ থাকলে বার্তা HF-এ জমে থাকে, আপনি Page-কে কিছু লিখলে পরের রানে সব একসাথে পৌঁছে যায়।"""
import os, json, time, atexit
import requests

E = os.environ.get
PENDING_FILE = "messenger/pending.json"
CAP = 15                  # সর্বোচ্চ কত বার্তা জমিয়ে রাখা হবে (পুরোনোগুলো বাদ যায়)
_state = {"loaded": False, "pending": [], "closed": False, "dirty": False}

def psids():
    return [p.strip() for p in (E("MESSENGER_PSID") or "").split(",") if p.strip()]

def configured():
    return bool(E("FB_PAGE_TOKEN") and psids())

def _url():
    return f"https://graph.facebook.com/{E('META_API_VERSION') or 'v26.0'}/{E('FB_PAGE_ID') or 'me'}/messages"

def chunks(text, limit=1900):
    out, cur = [], ""
    for line in str(text).split("\n"):
        while len(line) > limit:
            if cur:
                out.append(cur); cur = ""
            out.append(line[:limit]); line = line[limit:]
        if len(cur) + len(line) + 1 > limit and cur:
            out.append(cur); cur = ""
        cur += ("\n" if cur else "") + line
    if cur:
        out.append(cur)
    return out or [""]

def _send_one(psid, text):
    """ফেরত: 'ok' | 'window' (২৪ ঘণ্টার জানালা বন্ধ) | 'error: ...'"""
    try:
        r = requests.post(_url(), params={"access_token": E("FB_PAGE_TOKEN")}, timeout=30, json={
            "recipient": {"id": psid}, "messaging_type": "RESPONSE", "message": {"text": text}})
    except requests.RequestException as e:
        return f"error: {type(e).__name__}"
    if r.ok:
        return "ok"
    try:
        err = r.json().get("error", {})
    except ValueError:
        err = {}
    msg = str(err.get("message", r.text[:150]))
    if err.get("code") == 10 or "window" in msg.lower():
        return "window"
    return f"error: HTTP {r.status_code} code={err.get('code')} {msg[:120]}"

def _deliver(text):
    """সব প্রাপককে পাঠায়; ফেরত: 'ok' | 'window' | 'error: ...'"""
    result = "ok"
    for psid in psids():
        for part in chunks(text):
            res = _send_one(psid, part)
            if res != "ok":
                return res
            time.sleep(0.4)
    return result

def _load():
    if _state["loaded"]:
        return
    _state["loaded"] = True
    try:
        from tools import hf_tools as store
        if store.enabled():
            _state["pending"] = store.safe_get(PENDING_FILE, [])
    except Exception:
        pass

def _persist():
    if not _state["dirty"]:
        return
    try:
        from tools import hf_tools as store
        if store.enabled():
            store.put(PENDING_FILE, _state["pending"][-CAP:])
    except Exception as e:
        print("Messenger: জমানো বার্তা সংরক্ষণ হয়নি:", type(e).__name__)

atexit.register(_persist)

def send(text):
    if not configured():
        return
    _load()
    pend = _state["pending"]
    if not _state["closed"]:
        while pend:                       # আগে জমে থাকাগুলো পাঠানোর চেষ্টা
            item = pend[0]
            res = _deliver(f"⏳ (দেরিতে পৌঁছানো, {item['at']})\n{item['text']}")
            if res == "ok":
                pend.pop(0); _state["dirty"] = True
            else:
                _state["closed"] = res == "window"
                if res != "window":
                    print("Messenger:", res)
                break
    if not _state["closed"]:
        res = _deliver(text)
        if res == "ok":
            return
        _state["closed"] = res == "window"
        if res != "window":
            print("Messenger:", res)
            return
    # জানালা বন্ধ: অপেক্ষমাণ তালিকায় রাখি
    pend.append({"at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "text": str(text)[:1500]})
    del pend[:-CAP]
    _state["dirty"] = True
    print("Messenger: ২৪ ঘণ্টার জানালা বন্ধ; বার্তা জমানো হলো (Page-কে একটা মেসেজ দিন)")
