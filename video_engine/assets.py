"""ছবি-ভাণ্ডার ও কাটআউট: PNG/JPG/WEBP ছবি থেকে চরিত্র, ব্যাকগ্রাউন্ড, প্রপ।
উৎস (দুটোই চলে): HF dataset-এর assets/ ফোল্ডার, আর রেপোর video_engine/assets/ ফোল্ডার।
  - ফোল্ডারের নাম বা ফাইলের নামের শুরু ইঙ্গিত দেয়: characters/ বা char_*, backgrounds/ বা bg_*, props/ বা prop_*; না থাকলে Gemini ছবি দেখে ঠিক করে।
  - একই চরিত্রের ভিন্ন আবেগের ছবি: ma.png, ma__happy.png, ma__sad.png, ma__angry.png ... (আবেগ অনুযায়ী বদলায়)।
  - JPG চরিত্র হলে rembg দিয়ে (না পারলে GrabCut) নিজে কেটে স্বচ্ছ PNG করা হয়। PNG-তে স্বচ্ছতা থাকলে হুবহু ব্যবহার।
  - ভাণ্ডারে না থাকলে চরিত্র/প্রপের জন্য আগে অনলাইনে CC0 PNG খোঁজা, না পেলে ছবি-মডেল (FLUX) দিয়ে বানানো, ব্যাকগ্রাউন্ড না পারলে সাধারণ রং-ঢাল দিয়ে; বানানো ছবি HF assets/pending/images/-এ জমে, তাই চরিত্র পরের ভিডিওতেও একই থাকে।
  - Gemini প্রতিটি নতুন ছবি দেখে মেটাডাটা লেখে (কোন দিকে মুখ, মাথা কোথায় শেষ, মুখ কোথায়, মাটির রেখা কোথায়...) -> assets/catalog.json।"""
import os, re, io, json, hashlib, shutil
import numpy as np, cv2
from PIL import Image
import frame
from tools import hf_tools as store
from tools import image_tools
from llm import _llm
from llm import vision_model
from llm import image_part
from tools.net import safe
from asset_processing import cut, has_alpha, trim

E = os.environ.get
BASE = os.path.dirname(os.path.abspath(__file__))
LOCAL = E("ASSET_DIR") or os.path.join(BASE, "assets")
EXT = (".png", ".jpg", ".jpeg", ".webp")
CATALOG = "assets/catalog.json"
KINDS = ("character", "background", "prop")
EMO_CLASS = {"neutral": "neutral", "calm": "neutral", "tender": "tender", "sad": "sad", "hopeful": "happy", "joy": "happy", "happy": "happy", "laugh": "funny", "funny": "funny",
             "excited": "excited", "fear": "scared", "scared": "scared", "panic": "scared", "shock": "surprised", "surprised": "surprised", "anger": "angry", "angry": "angry"}
CLOSE = {"happy": ["excited", "funny", "tender", "neutral"], "excited": ["happy", "funny", "surprised", "neutral"], "funny": ["happy", "excited", "neutral"],
         "sad": ["tender", "scared", "neutral"], "tender": ["sad", "happy", "neutral"], "angry": ["scared", "sad", "neutral"], "scared": ["surprised", "sad", "neutral"],
         "surprised": ["scared", "excited", "neutral"], "neutral": ["happy", "tender"]}
_cache = {"catalog": None, "dir": None}

def slug(t):
    return re.sub(r"[^a-z0-9]+", "_", str(t).lower()).strip("_")[:40] or "x"

# ---------------- ছবি দেখে মেটাডাটা ----------------
VISION = """You are preparing an image asset for a 2D video engine (cut-out characters over backgrounds). Look at the image.
Return JSON: {"kind": "character"|"background"|"prop", "name": short lowercase ascii slug, "label_bn": short Bangla name, "description": one English sentence,
 for kind character: {"look": English (age, clothes with colours, hair, glasses/beard), "voice": "male"|"female"|"child"|"elder", "facing": "left"|"right"|"front",
   "style": "cartoon"|"anime"|"3d"|"realistic", "head_bottom_y": 0-1 fraction from the TOP of the visible figure where the chin/neck is,
   "mouth": {"x": 0-1, "y": 0-1} fractions of the visible figure's box (or null if no visible mouth), "mouth_overlay": true only for flat cartoon art with a closed mouth},
 for kind background: {"place": one of street|market|village|river|room|classroom|park|forest|desert|shop|other, "time": "day"|"dusk"|"night",
   "ground_y": 0-1 fraction of image height where people's feet would stand, "person_height": fraction of image height a standing adult would occupy there},
 for kind prop: {"height_frac": typical height as a fraction of a standing adult's height}}
Kind hint from the file name: %s. File name: %s"""

def analyze(path, hint, fname):
    """Gemini ছবি দেখে; না পারলে নামের ইঙ্গিত + সাধারণ মান"""
    meta = {}
    try:
        with Image.open(path) as im:
            small = io.BytesIO()
            im.convert("RGB").resize((min(im.width, 640), max(1, int(im.height * min(im.width, 640) / im.width)))).save(small, "JPEG", quality=80)
        tmp = path + ".small.jpg"
        open(tmp, "wb").write(small.getvalue())
        meta = _llm(VISION % (hint or "unknown", fname), parts=[image_part(tmp)], model=vision_model())
        os.remove(tmp)
        meta = meta if isinstance(meta, dict) else {}
    except Exception as e:
        print("ছবি দেখা যায়নি (সাধারণ মান ব্যবহার):", fname, safe(e))
    return normalize(meta, hint, fname, path)

def _f(v, lo, hi, d):
    try:
        return min(max(float(v), lo), hi)
    except (TypeError, ValueError):
        return d

def normalize(meta, hint, fname, path):
    meta = dict(meta or {})
    kind = hint if hint in KINDS else (meta.get("kind") if meta.get("kind") in KINDS else "character")
    with Image.open(path) as im:
        w, h = im.size
    out = {"kind": kind, "name": slug(meta.get("name") or os.path.splitext(os.path.basename(fname))[0].split("__")[0]), "label_bn": str(meta.get("label_bn") or "")[:40],
           "description": str(meta.get("description") or "")[:200], "size": [w, h]}
    sub = meta.get(kind) if isinstance(meta.get(kind), dict) else meta
    if kind == "character":
        mo = sub.get("mouth") if isinstance(sub.get("mouth"), dict) else None
        out.update({"look": str(sub.get("look") or "")[:200], "voice": sub.get("voice") if sub.get("voice") in ("male", "female", "child", "elder") else "male",
                    "facing": sub.get("facing") if sub.get("facing") in ("left", "right", "front") else "front",
                    "style": sub.get("style") if sub.get("style") in ("cartoon", "anime", "3d", "realistic") else "cartoon",
                    "head_bottom_y": _f(sub.get("head_bottom_y"), .12, .6, .34),
                    "mouth": [_f(mo.get("x"), 0, 1, .5), _f(mo.get("y"), 0, 1, .2)] if mo else None,
                    "mouth_overlay": bool(sub.get("mouth_overlay")) and bool(mo)})
    elif kind == "background":
        out.update({"place": str(sub.get("place") or "other")[:20], "time": sub.get("time") if sub.get("time") in ("day", "dusk", "night") else "day",
                    "ground_y": _f(sub.get("ground_y"), .45, .95, .82), "person_height": _f(sub.get("person_height"), .12, .8, .42 if h > w else .5)})
    else:
        out["height_frac"] = _f(sub.get("height_frac"), .05, 3, .4)
    return out

def hint_for(rel):
    r = "/" + rel.lower().replace("\\", "/")
    base = os.path.basename(r)
    for kind, keys in (("character", ("/characters/", "/char/", "char_")), ("background", ("/backgrounds/", "/bg/", "bg_")), ("prop", ("/props/", "prop_"))):
        if any((k in r) if k.startswith("/") else base.startswith(k) for k in keys):
            return kind
    return None

# ---------------- ভাণ্ডার সিঙ্ক ----------------
def _cat_path(folder): return os.path.join(folder, "catalog.json")

def sync(folder):
    """ফোল্ডারের (লোকাল + HF) সব ছবি ক্যাটালগে। নতুন/বদলানো ছবি বিশ্লেষণ। ফল: {name: entry}। entry["path"] স্থানীয় ফাইল"""
    os.makedirs(folder, exist_ok=True)
    old = {}
    if store.enabled():
        old = store.safe_get(CATALOG, {})
    old = old if isinstance(old, dict) else {}
    files = []                                   # (rel, local_path, blob, remote?)
    if os.path.isdir(LOCAL):
        for root, _, fs in os.walk(LOCAL):
            for f in fs:
                if f.lower().endswith(EXT):
                    p = os.path.join(root, f)
                    files.append((os.path.relpath(p, LOCAL), p, hashlib.md5(open(p, "rb").read()).hexdigest(), False))
    if store.enabled():
        for it in store.list_files("assets"):
            rel = it["path"][len("assets/"):]
            if rel.lower().endswith(EXT) and not rel.startswith("_cutout/"):
                files.append((rel, None, it["blob"], True))
    cat, changed = {}, False
    seen = set()
    groups = {}
    for rel, local, blob, remote in files:
        stem = os.path.splitext(os.path.basename(rel))[0]
        base, _, emo = stem.partition("__")
        groups.setdefault((os.path.dirname(rel), base), []).append((rel, local, blob, remote, EMO_CLASS.get(emo.lower(), None) if emo else None))
    for (d, base), members in groups.items():
        members.sort(key=lambda m: (m[4] is not None, m[0]))           # প্রধান ছবি (আবেগহীন) আগে
        rel, local, blob, remote, _e = members[0]
        key = f"{d}/{base}".strip("/")
        prev = old.get(key) or {}
        sig = "|".join(f"{m[0]}:{m[2]}" for m in members)
        dest = os.path.join(folder, slug(key) + os.path.splitext(rel)[1].lower())
        ent = prev if prev.get("sig") == sig and prev.get("kind") else None
        paths = {}
        for r_, l_, b_, rem_, emo_ in members:                         # স্থানীয়ভাবে নামানো
            dst = os.path.join(folder, slug(r_) + os.path.splitext(r_)[1].lower())
            if not os.path.exists(dst):
                if rem_:
                    try:
                        store.get_file("assets/" + r_, dst)
                    except Exception as e:
                        print("assets নামানো যায়নি:", r_, safe(e))
                        continue
                else:
                    shutil.copy(l_, dst)
            paths[emo_ or "_main"] = dst
        if "_main" not in paths:
            continue
        if ent is None:
            hint = hint_for(rel)
            meta = analyze(paths["_main"], hint, rel)
            ent = {**meta, "sig": sig}
            changed = True
        if ent["kind"] == "character":                                  # স্বচ্ছ PNG নিশ্চিত
            for emo_, pth in list(paths.items()):
                if not has_alpha(pth):
                    outp = os.path.splitext(pth)[0] + "_cut.png"
                    if not os.path.exists(outp):
                        cut(pth, outp)
                    paths[emo_] = outp
                trim(paths[emo_]) if paths[emo_].endswith("_cut.png") else None
        elif ent["kind"] == "prop":
            for emo_, pth in list(paths.items()):
                if not has_alpha(pth):
                    outp = os.path.splitext(pth)[0] + "_cut.png"
                    if not os.path.exists(outp):
                        cut(pth, outp)
                    paths[emo_] = outp
        ent["path"] = paths.pop("_main")
        ent["variants"] = paths
        name = ent.get("name") or slug(base)
        while name in cat:
            name += "x"
        ent["name"] = name
        cat[name] = ent
        seen.add(key)
    if store.enabled() and (changed or set(old) != seen):
        try:
            store.put(CATALOG, {k: {x: y for x, y in e.items() if x not in ("path", "variants")} | {"key": k} for k, e in
                                {(e_.get("key") or e_["name"]): e_ for e_ in cat.values()}.items()})
        except Exception as e:
            print("ক্যাটালগ সংরক্ষণ ব্যর্থ:", safe(e))
    _cache["catalog"], _cache["dir"] = cat, folder
    return cat

def catalog(folder=None):
    if _cache["catalog"] is None:
        try:
            sync(folder or os.path.join(BASE, "job", "assets"))
        except Exception as e:
            print("ছবি-ভাণ্ডার পড়া যায়নি:", safe(e))
            _cache["catalog"] = {}
    return _cache["catalog"]

def brief():
    """এজেন্টের প্রম্পটের জন্য সংক্ষিপ্ত তালিকা"""
    rows = []
    for n, e in catalog().items():
        if e["kind"] == "character":
            rows.append({"name": n, "kind": "character", "look": e.get("look"), "voice": e.get("voice"), "emotions": sorted(e.get("variants", {}))})
        elif e["kind"] == "background":
            rows.append({"name": n, "kind": "background", "place": e.get("place"), "time": e.get("time"), "desc": e.get("description")})
        else:
            rows.append({"name": n, "kind": "prop", "desc": e.get("description")})
    import svg_puppet
    from behaviors import registry
    rows += [{"name": n, "kind": "prop", "desc": n.replace("_", " ")} for n in registry.files("props")]
    rows += [{"name": n, "kind": "background", "desc": n.replace("_", " ")} for n in registry.files("scenes")]
    return (svg_puppet.listing() + rows)[:120]

def find(name, kind):
    cat = catalog()
    if not name:
        return None
    raw = str(name).strip()
    n = slug(raw) if re.search(r"[A-Za-z0-9]", raw) else ""
    for k, e in cat.items():                                    # বাংলা নাম হুবহু মিললে
        if e["kind"] == kind and e.get("label_bn") and e["label_bn"] == raw:
            return e
    if not n:
        return None
    e = cat.get(n)
    if e and e["kind"] == kind:
        return e
    for k, e in cat.items():
        if e["kind"] == kind and len(n) >= 3 and (n in k or k in n):
            return e
    return None

# ---------------- বানানো (ভাণ্ডারে না থাকলে) ----------------
def _gen_image(prompt, seed, path, size):
    src = image_tools.generate_image(prompt, seed, path, size=size)
    if src == "gradient":
        raise RuntimeError("ছবির উৎস সব ব্যর্থ")

def _upload(path, name):
    if store.enabled():
        try:
            store.put_file(path, name)
        except Exception as e:
            print("তৈরি ছবি HF-এ রাখা যায়নি:", safe(e))

def make_character(ch, seed, folder):
    """চরিত্রের চেহারার বর্ণনা থেকে একটি দাঁড়ানো ছবি → কাটা → ভাণ্ডারে"""
    look = ch.get("look") or "person"
    import svg_puppet
    source = svg_puppet.find(ch.get("asset"), ch.get("id"), ch.get("name"))   # নিজের SVG চরিত্র থাকলে সেটাই আগে
    if source:
        import provenance
        source = svg_puppet.dress(source, ch.get("outfit"), folder)   # পোশাক বদল
        art = svg_puppet.build(source, folder)["main"]
        provenance.record(art["preview"], "owner_svg", "owner_generated")
        return {"path": art["preview"], "svg": source, "name": os.path.basename(art["preview"])[:-4], "look": look,
                "voice": ch.get("voice") or "male", "style": "cartoon", "facing": art["facing"], "mouth_overlay": False}
    if (os.environ.get("CHARACTER_SOURCE") or "puppet") != "image":          # কোডে আঁকা: সামনে/পাশে/পেছনে একই চেহারা
        import puppet, provenance
        voice = ch.get("voice") or "male"
        try:                                        # এজেন্টের তৈরি চরিত্র এক ফাইলের SVG হয়ে assets/pending/characters/-এ
            from behaviors import export
            sheet = export.save_character(look, voice, ch["id"], str(ch.get("name") or ch["id"]))
            art = svg_puppet.build(sheet, folder)["main"]
            provenance.record(art["preview"], "code_generated", "owner_generated")
            return {"path": art["preview"], "svg": sheet, "name": os.path.basename(art["preview"])[:-4], "look": look,
                    "voice": voice, "style": "cartoon", "facing": "front", "mouth_overlay": False}
        except Exception as e:
            print("চরিত্রের SVG বানানো যায়নি, সরাসরি আঁকা:", safe(e))
        art = puppet.build(look, voice, ch["id"], folder)["main"]
        provenance.record(art["preview"], "code_generated", "owner_generated")
        return {"path": art["preview"], "puppet": ch["id"], "name": os.path.basename(art["preview"])[:-4], "look": look, "voice": voice,
                "style": "cartoon", "facing": "front", "mouth_overlay": True}
    h = hashlib.md5(f"{look}{ch.get('voice')}".encode()).hexdigest()[:8]
    name = f"gen_{slug(ch['id'])}_{h}"
    raw, png = os.path.join(folder, name + "_raw.png"), os.path.join(folder, name + ".png")
    remote = f"assets/pending/images/{name}.png"
    if os.path.exists(png):
        return {"path": png, **normalize({"look": look, "voice": ch.get("voice")}, "character", png, png), "name": name}
    if store.enabled():
        try:
            store.get_file(remote, png)
        except Exception:
            pass
    if not os.path.exists(png):
        who = look.split(",")[0][:40]
        if image_tools.find_png([f"cartoon {who} standing", f"{who} clipart"], look, "character", raw):
            if has_alpha(raw):
                shutil.copy(raw, png)
            else:
                cut(raw, png)
        else:
            _gen_image(f"full body standing cartoon character, {look}, front view, symmetrical A-pose, both arms straight and held away from the body, "
                       "open hands, legs slightly apart, whole body visible from head to shoes, plain flat white background, centered, clean bold outlines, "
                       "flat colors, no text, no shadow, not holding anything", seed, raw, (768, 1152))
            cut(raw, png)
        trim(png)
        _upload(png, remote)
    meta = analyze(png, "character", name + ".png")
    meta.update({"path": png, "name": name, "look": look, "voice": ch.get("voice") or meta.get("voice")})
    return meta

def make_background(prompt, seed, folder, kind_hint="street", time="day"):
    h = hashlib.md5(f"{prompt}{time}".encode()).hexdigest()[:10]
    name = f"bg_{h}" + ("_wide" if frame.wide() else "")      # খাড়া আর চওড়া ছবি আলাদা জমে
    path = os.path.join(folder, name + ".jpg")
    remote = f"assets/pending/images/{name}.jpg"
    meta = {"kind": "background", "name": name, "place": kind_hint, "time": time, "ground_y": .84, "person_height": .38, "description": prompt[:120]}
    if os.path.exists(path):
        return {**meta, "path": path}
    if store.enabled():
        try:
            store.get_file(remote, path)
        except Exception:
            pass
    if not os.path.exists(path):
        try:
            _gen_image(f"{prompt}, {time} time, empty scene with nobody in it, wide establishing view, a clear open ground area in the lower middle where people can stand, "
                       "illustration style, rich detail, " + ("wide horizontal composition" if frame.wide() else "vertical composition") +
                       ", no text, no watermark", seed, path + ".png", (1344, 768) if frame.wide() else (768, 1344))
            Image.open(path + ".png").convert("RGB").save(path, "JPEG", quality=92); os.remove(path + ".png")
        except Exception as e:
            print("ব্যাকগ্রাউন্ড বানানো যায়নি, সাধারণ রং-ঢাল:", safe(e))
            y = np.linspace(0, 1, 1344)[:, None, None]
            img = (1 - y) * np.array((235, 200, 160)) + y * np.array((215, 225, 235))     # BGR: আকাশ
            img = np.repeat(img, 768, 1)
            img[int(1344 * .72):] = (120, 150, 160)                                       # মাটি
            if frame.wide():
                img = cv2.resize(img.astype(np.uint8), (1344, 768))
            cv2.imwrite(path, img.astype(np.uint8))
            meta.update({"ground_y": .86, "person_height": .45})
        _upload(path, remote)
    return {**meta, "path": path}

def make_prop(prompt, seed, folder):
    h = hashlib.md5(prompt.encode()).hexdigest()[:10]
    name = f"prop_{h}"
    raw, png = os.path.join(folder, name + "_raw.png"), os.path.join(folder, name + ".png")
    if not os.path.exists(png):
        short = " ".join(prompt.split()[:4])
        if image_tools.find_png([f"{short} clipart", short], prompt, "prop", raw):
            if has_alpha(raw):
                shutil.copy(raw, png)
            else:
                cut(raw, png)
        else:
            _gen_image(f"{prompt}, single object, centered, plain flat white background, clean outlines, flat colors, no text", seed, raw, (768, 768))
            cut(raw, png)
        trim(png)
        _upload(png, f"assets/pending/props/{name}.png")
    return {"kind": "prop", "name": name, "path": png, "height_frac": .4}

def svg_prop(name, folder):
    """assets/props/<নাম>.svg (গাছ ইত্যাদি; goat_2-এর মতো সংখ্যাওয়ালা নামও) → স্থির ছবি; নড়াচড়া live_props করে"""
    import live_props
    path = live_props.find(name)
    if not path:
        return None
    try:
        import xml.etree.ElementTree as ET
        from playwright.sync_api import sync_playwright
        root = ET.parse(path).getroot()
        _, _, w, h = [float(v) for v in root.get("viewBox").split()]
        stem = slug(os.path.splitext(os.path.basename(path))[0])
        png = os.path.join(folder, f"svgprop_{stem}_{hashlib.md5(open(path, 'rb').read()).hexdigest()[:8]}.png")
        if not os.path.exists(png):
            k = 800 / max(w, h)
            size = {"width": max(int(w * k), 1), "height": max(int(h * k), 1)}
            ET.register_namespace("", "http://www.w3.org/2000/svg")
            root.set("width", str(size["width"])); root.set("height", str(size["height"]))
            with sync_playwright() as p:
                browser = p.chromium.launch()
                try:
                    page = browser.new_page(viewport=size)
                    page.set_content('<body style="margin:0">' + ET.tostring(root, encoding="unicode"))
                    page.screenshot(path=png, omit_background=True)
                finally:
                    browser.close()
        return {"kind": "prop", "name": stem, "path": png, "height_frac": float(root.get("data-height", .4))}
    except Exception as e:
        print("SVG প্রপ আঁকা যায়নি:", name, safe(e))

# ---------------- পরিকল্পনার সাথে মেলানো ----------------
def prepare(plan, folder):
    """চরিত্র/ব্যাকগ্রাউন্ড/প্রপ ঠিক করা (ভাণ্ডার, না পেলে বানানো)। ফল: plan["cutout"] = {chars, bgs, props} (স্থানীয় পথসহ)"""
    os.makedirs(folder, exist_ok=True)
    seed = int(hashlib.md5(plan.get("title", "").encode()).hexdigest()[:6], 16) % 10 ** 6
    cat = catalog(folder)
    cut_ = plan.get("cutout") or {"chars": {}, "bgs": {}, "props": {}}
    import svg_puppet
    svg_puppet.cast(plan["characters"])                          # নিজের SVG থাকলে প্রত্যেকে সেখান থেকেই
    for ch in plan["characters"]:
        cid = ch["id"]
        if cid in cut_["chars"] and os.path.exists(cut_["chars"][cid]["path"]):
            continue
        import svg_puppet
        if svg_puppet.find(ch.get("asset"), ch.get("id"), ch.get("name")):
            e = None
        else:
            e = find(ch.get("asset"), "character") or find(ch.get("name"), "character")
        if e is None:
            e = make_character(ch, seed + len(cut_["chars"]), folder)
        cut_["chars"][cid] = e
        if not ch.get("look") and e.get("look"):
            ch["look"] = e["look"]
        ch["voice"] = ch.get("voice") or e.get("voice") or "male"
    prev_key = None
    for i, sc in enumerate(plan["scenes"]):
        b = sc.get("background") or {}
        if not (b.get("asset") or b.get("prompt")) and prev_key:      # জায়গা না বদলালে আগের দৃশ্যের ব্যাকগ্রাউন্ডই
            key = prev_key
        else:
            key = slug(b.get("asset") or b.get("prompt") or sc.get("visual") or "bg")
        e = cut_["bgs"].get(key)
        if not (e and os.path.exists(e["path"])):
            e = find(b.get("asset"), "background")
            if e is None and b.get("prompt") is None and sc.get("visual"):
                b = {"prompt": sc["visual"]}
            if e is None:
                import scenery                                  # ডিফল্ট: SVG ইন্টারেক্টিভ পরিবেশ (SCENERY=image দিলে আগের ছবি)
                text = b.get("prompt") or sc.get("visual") or "a street"
                if scenery.enabled():
                    size = tuple(round(v * 1.15) for v in frame.size())
                    e = scenery.background(f"{text} {b.get('asset') or ''}", folder, *size, sc.get("time") or "day")
                e = e or make_background(text, seed + i, folder, "other", sc.get("time") or "day")
            cut_["bgs"][key] = e
        sc["bg_key"] = key; prev_key = key
        keys = []
        for j, pr in enumerate((sc.get("props") or [])[:3]):
            pk = slug(pr.get("asset") or pr.get("prompt") or f"p{j}")
            pe = cut_["props"].get(pk)
            if not (pe and os.path.exists(pe["path"])):
                pe = svg_prop(pr.get("asset"), folder) or find(pr.get("asset"), "prop")
                if pe is None and pr.get("prompt"):
                    try:
                        pe = make_prop(pr["prompt"], seed + 50 + i * 3 + j, folder)
                    except Exception as ex:
                        print("প্রপ বানানো যায়নি, বাদ:", safe(ex))
                        continue
                if pe is None:
                    continue
                cut_["props"][pk] = pe
            pr["key"] = pk
            keys.append(pk)
        sc["prop_keys"] = keys
    plan["cutout"] = cut_
    return plan
