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

def _models(model):
    """প্রধান মডেল, তারপর বিকল্প: 503 মডেল-জুড়ে ব্যস্ততা, তাই key বদলে লাভ নেই, মডেল বদলাতে হয়"""
    out = [model] + [m.strip() for m in (E("GEMINI_FALLBACK_MODELS") or "").split(",") if m.strip()]
    default = E("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    if default not in out:
        out.append(default)
    if E("GEMINI_VISION_MODEL"):          # আলাদা বিকল্প না দিলেও দ্বিতীয় মডেল হিসেবে এটা চেষ্টা হবে
        out.append(E("GEMINI_VISION_MODEL"))
    return list(dict.fromkeys(out))

def _llm_raw(model, body):
    """কাঁচা Gemini কল (ভয়েস/বিশেষ অনুরোধের জন্য)। ব্যর্থ চেষ্টাও সীমার হিসাবে গোনা হয়; একটা কলে সর্বোচ্চ GEMINI_CALL_BUDGET সেকেন্ড (ডিফল্ট ৩০০)"""
    keys = [k for k, in numbered("GEMINI_API_KEY")]
    heavy = any("inline_data" in p or "file_data" in p for c in body.get("contents", []) for p in c.get("parts", []))
    timeout = 100 if heavy else 60
    started, error, tried = time.time(), "কোনো GEMINI_API_KEY নেই", []
    with _lock:
      for rnd in range(3):               # সব মডেল ব্যস্ত (503) হলে একটু থেমে আবার পুরো দফা
        if rnd:
            print(f"Gemini সবাই ব্যস্ত, {rnd * 20} সেকেন্ড অপেক্ষা করে আবার চেষ্টা")
            time.sleep(rnd * 20)
        for m in _models(model):
              for n, key in enumerate(keys[:3]):          # প্রতি মডেলে তিনটি Gemini key ঘুরিয়ে চেষ্টা
                  if time.time() - started > int(E("GEMINI_CALL_BUDGET") or 300):
                      raise RuntimeError(f"Gemini সময়সীমা পেরিয়েছে ({error}; চেষ্টা: {tried})")
                  _wait_slot()
                  try:
                      r = requests.post(
                          f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                          headers={"x-goog-api-key": key}, json=body, timeout=timeout)
                      if r.ok:
                          if m != model:
                              print(f"Gemini: {model} ব্যস্ত, {m} দিয়ে উত্তর এলো")
                          return r.json()
                      error = f"{m}/key{n + 1}: HTTP {r.status_code}"
                      tried.append(r.status_code)
                      if r.status_code == 400:
                          raise RuntimeError(f"Gemini অনুরোধ ভুল: {r.text[:200]}")
                      time.sleep({429: 25, 503: 8}.get(r.status_code, 3) * (n + 1))
                  except (requests.Timeout, requests.ConnectionError) as e:
                      error = f"{m}/key{n + 1}: {type(e).__name__}"
                      tried.append(type(e).__name__)
                      time.sleep(5)
                  print("Gemini", error)
    raise RuntimeError(f"Gemini ব্যর্থ ({error}; চেষ্টা: {tried})")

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
    return [k for k, in numbered("GROK_API_KEY")][:3]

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
def _llm(prompt, parts=None, model=None, as_json=True):
    """LLM_PROVIDER=auto (ডিফল্ট: আগে Gemini, ব্যর্থ হলে Grok) | grok (আগে Grok) | gemini (শুধু Gemini)"""
    mode = (E("LLM_PROVIDER") or "auto").lower()
    order = {"grok": ["grok", "gemini"], "gemini": ["gemini"]}.get(mode, ["gemini", "grok"])
    errors = []
    for who in order:
        try:
            if who == "gemini":
                if not numbered("GEMINI_API_KEY"):
                    errors.append("GEMINI_API_KEY নেই")
                    continue
                body = {"contents": [{"parts": (parts or []) + [{"text": prompt}]}]}
                if as_json:
                    body["generationConfig"] = {"responseMimeType": "application/json"}
                text = _llm_raw(model or default_model(), body)["candidates"][0]["content"]["parts"][0]["text"]
            else:
                ok, why = grok_fits(prompt, parts)
                if not ok:
                    errors.append(why)
                    continue
                text = _grok(prompt, parts, as_json)
            if not as_json:
                return text
            out = json.loads(text)
            if isinstance(out, list) and len(out) == 1 and isinstance(out[0], dict):   # [{...}] এলে ভেতরের {...} নেওয়া
                out = out[0]
            return out
        except (RuntimeError, ValueError, KeyError, IndexError, TypeError) as e:
            errors.append(f"{who}: {e}")
            print("LLM:", errors[-1][:200])
    raise RuntimeError("LLM ব্যর্থ: " + " | ".join(errors)[:600])
