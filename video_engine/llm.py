"""সব LLM কলের একমাত্র জায়গা: API সংযোগ, key বদল, বিকল্প মডেল, গতিসীমা।

    from llm import _llm
    data = _llm("... Return JSON ...")                     # JSON (dict/list)
    text = _llm("...", as_json=False)                      # সাধারণ লেখা
    data = _llm("...", parts=[image_part(p)], model=vision_model())
"""
import os, json, time, base64, threading, collections
import requests
from tools.net import numbered

E = os.environ.get
# একটাই প্রবেশপথ: কণ্ঠ (TTS), বিচারক, পরিকল্পনা, শেখা: সব LLM কল এখান দিয়ে যায়।
# - লক ধরা অবস্থায় অনুরোধ চলে, তাই একসাথে দুটো কল কখনো হয় না
# - কোনো ৬০ সেকেন্ডের জানালায় সর্বোচ্চ RPM টা কল (ডিফল্ট ১০; তোমার সীমা ১১, তাই এক ধাপ নিচে)
RPM = min(int(E("LLM_RPM") or 10), 11)
WINDOW = 61.0      # ঘড়ির সামান্য গরমিলের জন্য ১ সেকেন্ড বাড়তি
_lock = threading.Lock()
_sent = collections.deque()

def _wait_slot():
    while True:
        now = time.time()
        while _sent and now - _sent[0] >= WINDOW:
            _sent.popleft()
        if len(_sent) < RPM:
            _sent.append(now)
            return
        time.sleep(_sent[0] + WINDOW - now)

def _listed(name):
    return [m.strip() for m in (E(name) or "").split(",") if m.strip()]

def _models(model, audio_out=False):
    """প্রধান মডেল, তারপর বিকল্প। কণ্ঠ (AUDIO উত্তর) শুধু TTS মডেলই দিতে পারে, তাই সেখানে লেখার মডেল যোগ হয় না"""
    if audio_out:
        spare = _listed("GEMINI_TTS_FALLBACK_MODELS") or (["gemini-3.8-flash-tts"] if "3.8" in model else [])   # একই অনুরোধের ধরন
        return list(dict.fromkeys([model] + spare))
    out = [model] + _listed("GEMINI_FALLBACK_MODELS") + [E("GEMINI_MODEL") or "gemini-3.5-flash-lite"]
    if E("GEMINI_VISION_MODEL"):          # আলাদা বিকল্প না দিলেও দ্বিতীয় মডেল হিসেবে এটা চেষ্টা হবে
        out.append(E("GEMINI_VISION_MODEL"))
    return list(dict.fromkeys(out))

# ---------- রাউটারের স্মৃতি: কোন মডেল/key এখন বিশ্রামে (পুরো রান জুড়ে মনে থাকে) ----------
_cool = {}                              # (model, key_index বা None) -> কখন আবার চেষ্টা করা যাবে
_strikes = collections.Counter()        # model -> পরপর কতবার 5xx/timeout
_dead_models, _dead_keys = set(), set()

def _ready_at(m, i):
    return max(_cool.get((m, None), 0), _cool.get((m, i), 0))

def _rest(m, i, seconds):
    _cool[(m, i)] = max(_cool.get((m, i), 0), time.time() + seconds)

def _busy(m, i):
    """503/timeout: প্রথমবার শুধু এই key একটু বিশ্রামে; আবার হলে পুরো মডেল, প্রতিবার দ্বিগুণ সময় (সর্বোচ্চ ১০ মিনিট)"""
    _strikes[m] += 1
    if _strikes[m] == 1:
        _rest(m, i, 20)
    else:
        _rest(m, None, min(60 * 2 ** (_strikes[m] - 2), 600))

def _quota_wait(r):
    """429-এর উত্তরে Google বলে দেয় কতক্ষণ পরে আসতে হবে; দৈনিক কোটা শেষ হলে অনেকক্ষণ বাদ"""
    try:
        details = r.json()["error"].get("details", [])
    except (ValueError, KeyError, TypeError, AttributeError):
        return 60
    if any("PerDay" in str(v.get("quotaId", "")) for d in details for v in d.get("violations", [])):
        return 6 * 3600
    for d in details:
        try:
            return max(float(str(d["retryDelay"]).rstrip("s")), 1) + 1
        except (KeyError, ValueError):
            pass
    return 60

def _llm_raw(model, body, max_wait=None):
    """কাঁচা Gemini কল (ভয়েস/বিশেষ অনুরোধের জন্য)। ব্যর্থ চেষ্টাও সীমার হিসাবে গোনা হয়; একটা কলে সর্বোচ্চ
    GEMINI_CALL_BUDGET সেকেন্ড (ডিফল্ট ৩০০)। max_wait: সবাই বিশ্রামে থাকলে এর বেশি অপেক্ষা না করে ব্যর্থ (বিকল্প থাকলে)"""
    keys = [k for k, in numbered("GEMINI_API_KEY")][:3]
    parts = [p for c in body.get("contents", []) for p in c.get("parts", [])]
    timeout = 100 if any("inline_data" in p or "file_data" in p for p in parts) else 60
    audio_out = "AUDIO" in (body.get("generationConfig") or {}).get("responseModalities", [])
    models = _models(model, audio_out)
    if audio_out:
        timeout = 150                                    # পুরো স্ক্রিপ্টের কণ্ঠ বানাতে বেশি সময় লাগে
    tag = "+search" if body.get("tools") else ""          # সার্চের কোটা আলাদা, তাই বিশ্রামের হিসাবও আলাদা
    started, error, tried = time.time(), "কোনো GEMINI_API_KEY নেই", []
    budget = int(E("GEMINI_CALL_BUDGET") or 300)
    with _lock:
        while keys:
            live = [(m, i) for m in models if m not in _dead_models for i, k in enumerate(keys) if k not in _dead_keys]
            if not live:
                break
            now = time.time()
            if now - started > budget:
                error += "; সময়সীমা পেরিয়েছে"
                break
            ready = [c for c in live if _ready_at(c[0] + tag, c[1]) <= now]
            if not ready:
                wake = min(_ready_at(c[0] + tag, c[1]) for c in live)
                if (max_wait is not None and wake - now > max_wait) or wake - started > budget:
                    error += f"; সবাই বিশ্রামে, আরও {wake - now:.0f}s"
                    break
                time.sleep(max(wake - now, 0.5))
                continue
            m, i = ready[0]                      # অগ্রাধিকার: প্রধান মডেল, তারপর বিকল্প; প্রতিটিতে key ১→৩
            _wait_slot()
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                  headers={"x-goog-api-key": keys[i]}, json=body, timeout=timeout)
            except (requests.Timeout, requests.ConnectionError) as e:
                error = f"{m}/key{i + 1}: {type(e).__name__}"
                tried.append(type(e).__name__)
                _busy(m + tag, i)
                print("Gemini", error)
                continue
            if r.ok:
                _strikes[m + tag] = 0
                if m != model:
                    print(f"Gemini: {model} ব্যস্ত, {m} দিয়ে উত্তর এলো")
                return r.json()
            code = r.status_code
            error = f"{m}/key{i + 1}: HTTP {code}"
            tried.append(code)
            print("Gemini", error)
            if code == 401 or code == 403 or (code == 400 and "API key" in r.text):
                _dead_keys.add(keys[i])
            elif code == 404:
                _dead_models.add(m)
            elif code == 400:
                raise RuntimeError(f"Gemini অনুরোধ ভুল: {r.text[:200]}")
            elif code == 429:
                _rest(m + tag, i, _quota_wait(r))
            else:
                _busy(m + tag, i)
    raise RuntimeError(f"Gemini ব্যর্থ ({error}; চেষ্টা: {tried[-8:]})")

def default_model():
    return E("GEMINI_MODEL") or "gemini-3.5-flash-lite"

def vision_model():
    return E("GEMINI_VISION_MODEL") or "gemini-3.7-flash"

def image_part(path):
    with open(path, "rb") as f:
        return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read()).decode()}}

# ================= Grok / Groq (OpenAI-সামঞ্জস্যপূর্ণ) =================
# key "xai-..." হলে xAI Grok, "gsk_..." হলে Groq। GROK_API_KEY, GROK_API_KEY_2, GROK_API_KEY_3
# সীমা সব key মিলিয়ে ধরা হয় (Groq সীমা অ্যাকাউন্ট ধরে, key ধরে নয়)
GROK_RPM = min(int(E("GROK_RPM") or 20), 20)
GROK_MAX_INPUT = min(int(E("GROK_MAX_INPUT") or 8000), 8000)     # প্রতি অনুরোধে সর্বোচ্চ ইনপুট টোকেন
_g_lock = threading.Lock()
_g_sent = collections.deque()      # (সময়, টোকেন)
_g_turn = 0

def grok_keys():
    found = [k for name in ("GROK_API_KEY", "GROQ_API_KEY") for k, in numbered(name)]     # দুই বানানই চলে
    return list(dict.fromkeys(found))[:3]

def _grok_cfg(key):
    if key.startswith("gsk_"):     # Groq: ফ্রি প্ল্যানে প্রতি মিনিটে টোকেন-সীমাও আছে
        tpm = int(E("GROK_TPM") or 8000)
        out = min(int(E("GROK_MAX_OUTPUT") or 2500), tpm // 2)
        return ("https://api.groq.com/openai/v1", E("GROK_MODEL") or "openai/gpt-oss-120b",
                E("GROK_VISION_MODEL") or "qwen/qwen3.8-27b", tpm, out)
    return ("https://api.x.ai/v1", E("GROK_MODEL") or "grok-4.3",
            E("GROK_VISION_MODEL") or E("GROK_MODEL") or "grok-4.3", 0, int(E("GROK_MAX_OUTPUT") or 4000))

def estimate_tokens(prompt, parts=None):
    """সাবধানী আন্দাজ: ইংরেজি ~৩.৫ অক্ষরে ১ টোকেন, বাংলা ১ অক্ষরে ১, প্রতি ছবি ১৫০০"""
    text = prompt + "".join(p.get("text", "") for p in parts or [])
    other = sum(1 for c in text if ord(c) > 127)
    return int((len(text) - other) / 3.5) + other + 1500 * sum(1 for p in parts or [] if "inline_data" in p) + 20

def _grok_wait(tokens, tpm):
    while True:
        now = time.time()
        while _g_sent and now - _g_sent[0][0] >= WINDOW:
            _g_sent.popleft()
        if len(_g_sent) < GROK_RPM and (not tpm or not _g_sent or sum(t for _, t in _g_sent) + tokens <= tpm):
            _g_sent.append((now, tokens))
            return
        time.sleep(_g_sent[0][0] + WINDOW - now)

def grok_fits(prompt, parts=None):
    """Grok/Groq এই অনুরোধ নিতে পারবে কিনা (key আছে, শুধু লেখা/ছবি, টোকেন সীমার ভেতরে)"""
    keys = grok_keys()
    if not keys:
        return False, "GROK_API_KEY নেই"
    for p in parts or []:
        mime = (p.get("inline_data") or {}).get("mime_type", "")
        if "file_data" in p or (mime and not mime.startswith("image/")):
            return False, "অডিও/ভিডিও শুধু Gemini পারে"
    *_, tpm, out = _grok_cfg(keys[0])
    cap = min(GROK_MAX_INPUT, tpm - out) if tpm else GROK_MAX_INPUT
    need = estimate_tokens(prompt, parts)
    return (True, "") if need <= cap else (False, f"ইনপুট ~{need} টোকেন, সীমা {cap}")

def _grok(prompt, parts, as_json):
    global _g_turn
    content = []
    for p in parts or []:
        if "text" in p:
            content.append({"type": "text", "text": p["text"]})
        else:
            d = p["inline_data"]
            content.append({"type": "image_url", "image_url": {"url": f"data:{d['mime_type']};base64,{d['data']}"}})
    vision = any(c["type"] == "image_url" for c in content)
    content.append({"type": "text", "text": prompt})
    keys, error = grok_keys(), ""
    need = estimate_tokens(prompt, parts)
    with _g_lock:
        for n in range(len(keys)):
            key = keys[_g_turn % len(keys)]
            _g_turn += 1
            base, model, vmodel, tpm, out = _grok_cfg(key)
            body = {"model": vmodel if vision else model, "max_completion_tokens": out,
                    "messages": [{"role": "user", "content": content if vision else "\n".join(c["text"] for c in content)}]}
            if "gpt-oss" in body["model"]:        # ভাবনার টোকেন কম, উত্তরের জায়গা বেশি
                body["reasoning_effort"] = E("GROK_REASONING") or "low"
            if as_json:
                body["response_format"] = {"type": "json_object"}
                body["messages"].insert(0, {"role": "system", "content": "Reply with one valid JSON object only."})
            _grok_wait(need + out, tpm)
            try:
                r = requests.post(base + "/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=body, timeout=120)
            except (requests.Timeout, requests.ConnectionError) as e:
                error = type(e).__name__
                continue
            if r.ok:
                choice = r.json()["choices"][0]
                if choice.get("finish_reason") == "length":
                    raise RuntimeError("Grok উত্তর মাঝপথে কেটে গেছে (GROK_MAX_OUTPUT বাড়ান)")
                return choice["message"]["content"]
            error = f"key{n + 1}: HTTP {r.status_code}"
            print("Grok", error)
            if r.status_code in (400, 404, 413):      # key বদলে লাভ নেই
                break
            if r.status_code == 429 and n + 1 < len(keys):
                time.sleep(5)
    raise RuntimeError(f"Grok ব্যর্থ ({error})")

# ================= সবার জন্য একটাই ডাক =================
def _parse_json(text):
    text = text.strip()
    if text.startswith("```"):                    # কখনো ```json ... ``` দিয়ে মোড়া আসে
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0]
    out = json.loads(text)
    if isinstance(out, list) and len(out) == 1 and isinstance(out[0], dict):   # [{...}] এলে ভেতরের {...} নেওয়া
        out = out[0]
    return out

def _gemini_text(prompt, parts, model, as_json, max_wait):
    body = {"contents": [{"parts": (parts or []) + [{"text": prompt}]}]}
    if as_json:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    data = _llm_raw(model or default_model(), body, max_wait)
    answer = data["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in answer if not p.get("thought"))
    if not text:
        raise KeyError("খালি উত্তর")
    return text

def _llm(prompt, parts=None, model=None, as_json=True):
    """LLM_PROVIDER=auto (ডিফল্ট: আগে Gemini, ব্যর্থ হলে Grok) | grok (আগে Grok) | gemini (শুধু Gemini)
    auto-তে Grok নিতে পারলে Gemini-র বিশ্রাম শেষের জন্য বসে থাকে না; Grok-ও ব্যর্থ হলে তখন Gemini-র জন্য অপেক্ষা করে"""
    mode = (E("LLM_PROVIDER") or "auto").lower()
    fits, why = grok_fits(prompt, parts)
    has_gemini = bool(numbered("GEMINI_API_KEY"))
    # Groq (gsk_) থাকলে সাধারণ লেখার কাজ আগে সেখানে: Gemini-র কোটা ছবি/অডিও/ভিডিও ও কঠিন কাজের জন্য বাঁচে।
    # নির্দিষ্ট মডেল চাওয়া বা ছবিসহ অনুরোধ আগের মতো Gemini-তে। বন্ধ করতে GROQ_FIRST=0
    groq_first = (mode == "auto" and fits and model is None and not parts and E("GROQ_FIRST") != "0"
                  and all(k.startswith("gsk_") for k in grok_keys()))
    plan = []                                      # (কে, Gemini-তে সর্বোচ্চ অপেক্ষা)
    if (mode == "grok" or groq_first) and fits:
        plan.append(("grok", None))
    if has_gemini:
        plan.append(("gemini", 15 if fits and mode == "auto" else None))
    if mode == "auto" and fits:
        plan.append(("grok", None))
        if has_gemini:
            plan.append(("gemini", None))
    errors = [] if has_gemini else ["GEMINI_API_KEY নেই"]
    if not fits and mode != "gemini":
        errors.append(why)
    for who, max_wait in plan:
        for attempt in range(2):                   # ভাঙা JSON হলে একই জায়গায় আর একবার
            try:
                text = (_gemini_text(prompt, parts, model, as_json, max_wait) if who == "gemini"
                        else _grok(prompt, parts, as_json))
                result = _parse_json(text) if as_json else text
                if who == "grok":
                    print("LLM: Groq/Grok উত্তর দিল")
                return result
            except (RuntimeError, ValueError, KeyError, IndexError, TypeError) as e:
                errors.append(f"{who}: {e}")
                print("LLM:", errors[-1][:200])
                if not isinstance(e, ValueError):
                    break
    raise RuntimeError("LLM ব্যর্থ: " + " | ".join(errors)[-600:])
