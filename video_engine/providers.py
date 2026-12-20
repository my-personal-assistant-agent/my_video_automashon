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

def gemini_call(model, body):
    """key ঘোরানোসহ যেকোনো Gemini অনুরোধ; ব্যর্থ চেষ্টাও সীমার হিসাবে গোনা হয়"""
    keys = [k for k, in numbered("GEMINI_API_KEY")]
    error = "কোনো GEMINI_API_KEY নেই"
    with _lock:
        for attempt in range(len(keys) * 2):
            _wait_slot()
            n = attempt % len(keys)
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": keys[n]}, json=body, timeout=120)
                if r.ok:
                    return r.json()
                error = f"key {n + 1}: HTTP {r.status_code}"
                if r.status_code == 400:      # অনুরোধই ভুল, key বদলে লাভ নেই
                    break
                if r.status_code in (429, 503):
                    time.sleep(20)            # সার্ভার চাপ দেখালে একটু থামা
            except (requests.RequestException, ValueError) as e:
                error = f"key {n + 1}: {type(e).__name__}"
            print("Gemini", error)
    raise RuntimeError(f"Gemini ব্যর্থ ({error})")

def gemini_json(prompt, parts=None, model=None):
    model = model or E("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    data = gemini_call(model, {"contents": [{"parts": (parts or []) + [{"text": prompt}]}],
                               "generationConfig": {"responseMimeType": "application/json"}})
    return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])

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
