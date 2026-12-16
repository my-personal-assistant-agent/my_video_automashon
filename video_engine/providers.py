"""একাধিক key, গতিসীমা আর ছবির বিকল্প উৎস"""
import os, json, time, base64, random
import requests
from PIL import Image, ImageOps, ImageFilter

E = os.environ.get
GAP = 8.0          # দুই Gemini অনুরোধের মাঝে ৮ সেকেন্ড = মিনিটে সর্বোচ্চ ৮টা
_last = 0.0

def numbered(*names, count=3):
    """NAME, NAME_2, NAME_3 থেকে ভরা সেটগুলো"""
    out = []
    for i in range(1, count + 1):
        values = [E(n if i == 1 else f"{n}_{i}") for n in names]
        if all(values):
            out.append(values)
    return out

def gemini_call(model, body):
    """key ঘোরানো ও গতিসীমাসহ যেকোনো Gemini অনুরোধ"""
    global _last
    keys = [k for k, in numbered("GEMINI_API_KEY")]
    error = "কোনো GEMINI_API_KEY নেই"
    for attempt in range(len(keys) * 2):
        time.sleep(max(0, _last + GAP - time.time()))
        _last = time.time()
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
