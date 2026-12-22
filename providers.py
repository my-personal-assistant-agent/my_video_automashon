"""একাধিক key, গতিসীমা আর ছবির বিকল্প উৎস"""
import os, json, time, base64, random
import requests
from PIL import Image, ImageOps, ImageFilter

E = os.environ.get
import threading, collections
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

def numbered(*names, count=3):
    """NAME, NAME_2, NAME_3 থেকে ভরা সেটগুলো"""
    out = []
    for i in range(1, count + 1):
        values = [E(n if i == 1 else f"{n}_{i}") for n in names]
        if all(values):
            out.append(values)
    return out

def _models(model):
    """প্রধান মডেল, তারপর বিকল্প: 503 মডেল-জুড়ে ব্যস্ততা, তাই key বদলে লাভ নেই, মডেল বদলাতে হয়"""
    out = [model] + [m.strip() for m in (E("GEMINI_FALLBACK_MODELS") or "").split(",") if m.strip()]
    default = E("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    if default not in out:
        out.append(default)
    if E("GEMINI_VISION_MODEL"):          # আলাদা বিকল্প না দিলেও দ্বিতীয় মডেল হিসেবে এটা চেষ্টা হবে
        out.append(E("GEMINI_VISION_MODEL"))
    return list(dict.fromkeys(out))

def gemini_call(model, body):
    """ব্যর্থ চেষ্টাও সীমার হিসাবে গোনা হয়; একটা কলে সর্বোচ্চ GEMINI_CALL_BUDGET সেকেন্ড (ডিফল্ট ৩০০)"""
    keys = [k for k, in numbered("GEMINI_API_KEY")]
    heavy = any("inline_data" in p or "file_data" in p for c in body.get("contents", []) for p in c.get("parts", []))
    timeout = 180 if heavy else 150      # লম্বা গল্প লিখতে বেশি সময় লাগে
    started, error, tried = time.time(), "কোনো GEMINI_API_KEY নেই", []
    with _lock:
      for rnd in range(3):               # সব মডেল ব্যস্ত (503) হলে একটু থেমে আবার পুরো দফা
        if rnd:
            print(f"Gemini সবাই ব্যস্ত, {rnd * 20} সেকেন্ড অপেক্ষা করে আবার চেষ্টা")
            time.sleep(rnd * 20)
        for m in _models(model):
              for n, key in enumerate(keys[:2]):          # প্রতি মডেলে সর্বোচ্চ ২ চেষ্টা
                  if time.time() - started > int(E("GEMINI_CALL_BUDGET") or 600):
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

def gemini_json(prompt, parts=None, model=None):
    model = model or E("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    data = gemini_call(model, {"contents": [{"parts": (parts or []) + [{"text": prompt}]}],
                               "generationConfig": {"responseMimeType": "application/json"}})
    out = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
    if isinstance(out, list) and len(out) == 1 and isinstance(out[0], dict):   # [{...}] এলে ভেতরের {...} নেওয়া
        out = out[0]
    return out

def cloudflare(account, token, text, seed, path):
    r = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-2-klein-4b",
        headers={"Authorization": f"Bearer {token}"},
        files={"prompt": (None, text), "width": (None, "1024"), "height": (None, "1792"),
               "seed": (None, str(seed))},
        timeout=180)
    r.raise_for_status()
    with open(path, "wb") as f:
        f.write(base64.b64decode(r.json()["result"]["image"]))

def huggingface(text, seed, path):
    from huggingface_hub import InferenceClient
    img = InferenceClient(token=E("HF_TOKEN")).text_to_image(
        text, model="black-forest-labs/FLUX.1-schnell", width=768, height=1344, seed=seed)
    img.save(path, "PNG")

def gradient(seed, path):
    """সব উৎস ফেল করলেও ভিডিও যেন আটকে না যায়"""
    rng = random.Random(seed)
    small = Image.new("RGB", (9, 16))
    small.putdata([tuple(rng.randint(10, 90) for _ in range(3)) for _ in range(144)])
    small.resize((1080, 1920), Image.BICUBIC).filter(ImageFilter.GaussianBlur(40)).save(path, "PNG")

def image(text, seed, path, size=(1080, 1920)):
    sources = [(f"Cloudflare {i + 1}", lambda a=a, t=t: cloudflare(a, t, text, seed, path))
               for i, (a, t) in enumerate(numbered("CF_ACCOUNT_ID", "CF_API_TOKEN"))]
    if E("HF_TOKEN"):
        sources.append(("Hugging Face", lambda: huggingface(text, seed, path)))
    for name, fn in sources:
        try:
            fn()
            with Image.open(path) as im:
                ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS).save(path, "PNG")
            return name
        except Exception as e:
            print(f"ছবি: {name} ব্যর্থ ({type(e).__name__})")
    gradient(seed, path)
    return "gradient"

def vision_model():
    return E("GEMINI_VISION_MODEL") or "gemini-3.7-flash"

def image_part(path):
    with open(path, "rb") as f:
        return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read()).decode()}}
