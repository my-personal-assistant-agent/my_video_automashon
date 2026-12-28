"""ছবি: (১) Cloudflare / HF FLUX দিয়ে বানানো, (২) অনলাইনে .png খোঁজা ও নামানো (ভিডিওর চরিত্র ও প্রপ)"""
import os, io, base64, random
import requests
from PIL import Image, ImageOps, ImageFilter
from langchain_core.tools import tool
from llm import _llm, image_part, vision_model
from tools.net import numbered, safe

E = os.environ.get
MAX_BYTES = 12_000_000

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

def huggingface(text, seed, path, size=(768, 1344)):
    from huggingface_hub import InferenceClient
    img = InferenceClient(token=E("HF_TOKEN")).text_to_image(
        text, model="black-forest-labs/FLUX.1-schnell", width=size[0], height=size[1], seed=seed)
    img.save(path, "PNG")

def gradient(seed, path, size=(1080, 1920)):
    """সব উৎস ফেল করলেও ভিডিও যেন আটকে না যায়"""
    rng = random.Random(seed)
    small = Image.new("RGB", (9, 16))
    small.putdata([tuple(rng.randint(10, 90) for _ in range(3)) for _ in range(144)])
    small.resize(size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(40)).save(path, "PNG")

def generate_image(text, seed, path, size=(1080, 1920)):
    sources = [(f"Cloudflare {i + 1}", lambda a=a, t=t: cloudflare(a, t, text, seed, path))
               for i, (a, t) in enumerate(numbered("CF_ACCOUNT_ID", "CF_API_TOKEN"))]
    if E("HF_TOKEN"):
        sources.append(("Hugging Face", lambda: huggingface(text, seed, path, (1344, 768) if size[0] > size[1] else (768, 1344))))
    for name, fn in sources:
        try:
            fn()
            with Image.open(path) as im:
                ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS).save(path, "PNG")
            import provenance
            provenance.record(path, "generated", "generated", prompt=text, provider=name, seed=seed)
            return name
        except Exception as e:
            print(f"ছবি: {name} ব্যর্থ ({type(e).__name__})")
    gradient(seed, path, size)
    return "gradient"

# ---------------- অনলাইন PNG ----------------
def search_png(query, limit=8):
    """Openverse-এ শুধু CC0 / Public Domain PNG (কপিরাইট ঝামেলা ও ক্রেডিট ছাড়া)"""
    r = requests.get("https://api.openverse.org/v1/images/", timeout=30,
                     params={"q": query, "license": "cc0,pdm", "extension": "png", "mature": "false", "page_size": limit},
                     headers={"User-Agent": "bangla-shorts-agent/1.0"})
    r.raise_for_status()
    return [{k: x.get(k) for k in ("title", "url", "license", "creator", "foreign_landing_url", "width", "height")}
            for x in r.json().get("results", []) if x.get("url")]

def download_png(url, path):
    """ছবি নামিয়ে যাচাই করে PNG হিসেবে রাখে (সর্বোচ্চ ১২MB, ২০৪৮px)"""
    if not url.startswith("https://"):
        raise ValueError("শুধু https লিংক")
    data = io.BytesIO()
    with requests.get(url, timeout=60, stream=True, headers={"User-Agent": "bangla-shorts-agent/1.0"}) as r:
        r.raise_for_status()
        for chunk in r.iter_content(65536):
            data.write(chunk)
            if data.tell() > MAX_BYTES:
                raise ValueError("ছবি বেশি বড়")
    with Image.open(data) as im:
        im = im.convert("RGBA")
        im.thumbnail((2048, 2048), Image.LANCZOS)
        im.save(path, "PNG")
    return path

def find_png(queries, wanted, kind, out_path):
    """খোঁজা → ৪টা পর্যন্ত নামানো → Gemini দেখে বাছে। মানানসই পেলে out_path-এ রেখে True; নইলে False। কখনো ভিডিও আটকায় না।"""
    if E("WEB_IMAGES") == "0":
        return False
    temps = []
    try:
        rows = []
        for q in queries:
            rows = search_png(q)
            if rows:
                break
        parts, cands, picked = [], [], []
        for row in rows:
            if len(cands) == 4:
                break
            tmp = f"{out_path}.c{len(cands)}.png"
            try:
                download_png(row["url"], tmp)
                temps.append(tmp)
                with Image.open(tmp) as im:
                    thumb = Image.new("RGB", im.size, (255, 255, 255))
                    thumb.paste(im, mask=im.getchannel("A"))
                    thumb.thumbnail((512, 512))
                    thumb.save(tmp + ".jpg", "JPEG", quality=85)
                temps.append(tmp + ".jpg")
                parts += [{"text": f"Candidate {len(cands)}"}, image_part(tmp + ".jpg")]
                cands.append(tmp)
                picked.append(row)
            except Exception as e:
                print("PNG নামেনি:", type(e).__name__)
        if not cands:
            return False
        rule = ("a single full-body cartoon character, standing, head to feet visible, facing front or slightly aside"
                if kind == "character" else "a single clearly isolated object")
        pick = _llm(f"Choose the picture to use as {rule} in a 2D cut-out video. Wanted: {wanted}. Reject anything with text, "
                    "watermark, logo, a known copyrighted or branded character, a real person, violence or adult content, or a poor "
                    "match. Return JSON {pick: index or -1 if none is suitable}.", parts=parts, model=vision_model())
        i = pick.get("pick", -1)
        if not isinstance(i, int) or not 0 <= i < len(cands):
            return False
        os.replace(cands[i], out_path)
        import provenance
        row = picked[i]
        provenance.record(out_path, "openverse", row.get("license"), source_url=row.get("foreign_landing_url"), creator=row.get("creator"))
        return True
    except Exception as e:
        print("অনলাইন PNG খোঁজা হয়নি:", safe(e))
        return False
    finally:
        for t in temps:
            if os.path.exists(t):
                os.remove(t)

# ---------------- LangGraph টুল ----------------
@tool
def create_image(prompt: str, output_path: str, seed: int = 1) -> dict:
    """Cloudflare (না পারলে HF FLUX) দিয়ে ছবি বানায়। সব ব্যর্থ হলে source হয় gradient।"""
    return {"path": output_path, "source": generate_image(prompt, seed, output_path)}

@tool
def search_png_online(query: str) -> list:
    """অনলাইনে CC0/Public Domain .png ছবি খোঁজে (ইংরেজি কীওয়ার্ড)।"""
    return search_png(query)

@tool
def download_png_online(url: str, output_path: str) -> str:
    """https লিংকের ছবি নামিয়ে PNG করে রাখে।"""
    return download_png(url, output_path)

TOOLS = [create_image, search_png_online, download_png_online]
