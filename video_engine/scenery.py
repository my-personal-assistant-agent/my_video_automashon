"""SVG দিয়ে ইন্টারেক্টিভ পরিবেশ (ব্যাকগ্রাউন্ড ছবির বদলে)। সব SVG থাকে HF dataset-এ, কোডের সাথে নয়।

  assets/scenes/*.svg           : আপনার অনুমোদিত (স্থায়ী) পরিবেশ, সবার আগে
  assets/pending/scenes/*.svg   : LLM-এর আঁকা; সাথে সাথেই ব্যবহার হয়, পরের ভিডিওতেও। আপনি assets/scenes/-এ সরালে স্থায়ী
<svg viewBox data-ground="0.84" data-person="0.38" data-tags="village yard ...">
ওপরের স্তরের <g> যা যা করতে পারে:
  data-anim  : sway bob pulse spin blink fall drift (সবসময় নড়ে)
  data-react : shake bend hop ripple glow flee      (চরিত্র/প্রাণী কাছে গেলে সাড়া)
  data-pivot="x,y" data-amp data-speed data-phase data-radius(চওড়ার ভাগ) data-parallax
  data-front="1" (চরিত্রের সামনে)   data-when="night" বা "day"
"""
import os, re, glob, copy, json, hashlib
import xml.etree.ElementTree as ET
from PIL import Image
from behaviors import registry

E = os.environ.get
BASE = os.path.dirname(os.path.abspath(__file__))
NS = "http://www.w3.org/2000/svg"
ANIMS = ("sway", "bob", "pulse", "spin", "blink", "fall", "drift")
REACTS = ("shake", "bend", "hop", "ripple", "glow", "flee")
TAGS = {"svg", "g", "defs", "linearGradient", "radialGradient", "stop", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "clipPath"}
DEFAULT = "village_yard"

def enabled():
    return (E("SCENERY") or "svg").lower() == "svg"

def check(text):
    """নিরাপদ ও ব্যবহারযোগ্য SVG কিনা। ফল: ভুলের তালিকা"""
    if len(text) > 300_000 or "<!DOCTYPE" in text or "<!ENTITY" in text:
        return ["ফাইল বড় বা নিষিদ্ধ ঘোষণা"]
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        return [f"XML ভুল: {e}"]
    errors = []
    if root.tag != f"{{{NS}}}svg" or len(str(root.get("viewBox") or "").split()) != 4:
        return ["<svg xmlns viewBox> চাই"]
    for n in root.iter():
        name = n.tag.rsplit("}", 1)[-1]
        if name not in TAGS:
            errors.append(f"নিষিদ্ধ ট্যাগ {name}")
        for k, v in n.attrib.items():
            if k.rsplit("}", 1)[-1] == "href" or k.startswith("on") or re.search(r"url\((?!#)", v):
                errors.append(f"নিষিদ্ধ অ্যাট্রিবিউট {k}")
    return errors[:5]

APPROVED, PENDING = "assets/scenes", "assets/pending/scenes"
STOP = {"the", "and", "with", "for", "from", "near", "some", "very", "empty", "place", "view", "wide", "small", "big", "old", "new",
        "day", "night", "time", "background", "scene", "that", "this", "into", "under", "over"}

def local_pending():
    return os.path.join(BASE, ".hf_assets", "pending_scenes")

def library(folder, sub=APPROVED):
    """{নাম: স্থানীয় পথ} HF dataset-এর একটি ফোল্ডার থেকে; যাচাইয়ে আটকানো ফাইল বাদ"""
    out = {}
    if sub == PENDING:                                  # HF না থাকলেও এই মেশিনে আঁকাগুলো আবার ব্যবহার হয়
        out = {os.path.splitext(os.path.basename(p))[0]: p for p in sorted(glob.glob(os.path.join(local_pending(), "*.svg")))}
    for name, path in registry.files("scenes", pending=sub == PENDING).items():
        try:
            with open(path, encoding="utf-8") as f:
                bad = check(f.read())
        except (OSError, UnicodeError) as e:
            bad = [str(e)]
        if bad:
            print("পরিবেশ বাদ:", name, bad)
        else:
            out[name] = path
    return out

def _words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z\u0980-\u09ff]{3,}", str(text).lower())} - STOP

def match(prompt, lib):
    """(নাম, মিল কত)। নাম ও data-tags-এর সাথে বর্ণনার শব্দ মেলানো; লাইব্রেরি খালি হলে (None, 0)"""
    want = _words(prompt)
    scored = []
    for name, path in lib.items():
        tags = ET.parse(path).getroot().get("data-tags", "")
        scored.append((len(want & (_words(tags) | _words(name.replace("_", " ")))), name))
    if not scored:
        return None, 0
    score, name = max(scored, key=lambda x: (x[0], x[1] == DEFAULT))
    return (name, score) if score else (DEFAULT if DEFAULT in lib else name, 0)

SHAPE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1242 2208" width="1242" height="2208" data-ground="0.84" '
         'data-person="0.38" data-tags="village yard tree">sky and far things first, ground from y=1560 down, then e.g.\n'
         '<g data-anim="sway" data-react="shake" data-pivot="1060,1640" data-amp="1.2">a tree</g>\n'
         '<g data-anim="sway" data-react="bend" data-pivot="70,2110" data-front="1" data-amp="5">grass tuft</g>\n'
         '<g data-react="flee" data-pivot="690,1760" data-radius=".2">a bird</g>\n'
         '<g data-when="night">lit windows</g></svg>')

def propose(prompt, example=None):
    """মিল না থাকলে LLM নতুন পরিবেশ আঁকে → assets/pending/scenes/। ফল: স্থানীয় পথ বা None"""
    name = "scene_" + hashlib.md5(prompt.encode()).hexdigest()[:8]
    local = os.path.join(local_pending(), name + ".svg")
    try:
        from llm import _llm
        from tools import hf_tools as store
        if example:
            with open(example, encoding="utf-8") as f:
                example = f.read()[:9000]
        ask = ("Draw a detailed, colourful 2D cartoon background as SVG for this place (no people; keep the ground in the lower "
               f"middle empty): {prompt}\nUse viewBox 0 0 1242 2208. Put moving or reacting things in their own top-level <g> with "
               f"data-anim ({ANIMS}), data-react ({REACTS}) and data-pivot; include at least 4 of them. data-tags = English words "
               "naming the place. Only basic shapes and gradients; no text, image, script or external link. "
               'Return JSON {"svg": "..."}.\nShape to follow:\n' + (example or SHAPE))
        for _ in range(2):
            text = str(_llm(ask).get("svg") or "")
            errors = check(text) if text else ["খালি"]
            if not errors and len(re.findall(r"data-(?:anim|react)=", text)) < 2:
                errors = ["নড়ার অংশ নেই (data-anim / data-react)"]
            if not errors:
                break
            ask += f"\nYour previous SVG was rejected: {errors}. Fix it."
        else:
            print("নতুন পরিবেশ বাতিল:", errors)
            return None
        ET.register_namespace("", NS)
        root = ET.fromstring(text)                     # বর্ণনার শব্দ ট্যাগে যোগ: পরের ভিডিওতে খুঁজে পাওয়ার জন্য
        root.set("data-tags", " ".join(sorted(_words(root.get("data-tags", "")) | _words(prompt))))
        os.makedirs(os.path.dirname(local), exist_ok=True)
        ET.ElementTree(root).write(local, encoding="utf-8")
        if store.enabled():
            try:
                store.put_file(local, f"{PENDING}/{name}.svg")
                print(f"নতুন পরিবেশ: {PENDING}/{name}.svg (রাখতে চাইলে {APPROVED}/-এ সরান)")
            except Exception as e:
                print("নতুন পরিবেশ HF-এ রাখা যায়নি:", type(e).__name__)
        return local
    except Exception as e:
        print("নতুন পরিবেশ আঁকা যায়নি:", type(e).__name__, str(e)[:100])

def _split(path):
    """ওপরের স্তর ভাগ: পরপর স্থির অংশ একসাথে, নড়া/সাড়া/সামনের/রাতের অংশ আলাদা"""
    ET.register_namespace("", NS)
    root = ET.parse(path).getroot()
    shared = [c for c in root if c.tag.rsplit("}", 1)[-1] in ("defs",)]
    groups, still = [], []
    for node in root:
        if node in shared:
            continue
        a = node.attrib
        if any(a.get("data-" + k) for k in ("anim", "react", "front", "when", "parallax")):
            if still:
                groups.append((still, {}))
                still = []
            groups.append(([node], {k[5:]: v for k, v in a.items() if k.startswith("data-")}))
        else:
            still.append(node)
    if still:
        groups.append((still, {}))
    return root, shared, groups

def _meta(root, key, low, high, default):
    """data-ground / data-person সীমার বাইরে বা ভাঙা হলে স্বাভাবিক মান"""
    try:
        v = float(root.get(key, default))
    except ValueError:
        v = None
    if v is not None and low <= v <= high:
        return v
    print(f"পরিবেশ SVG-র {key}={root.get(key)} ভুল ({low}-{high} হওয়ার কথা), {default} ধরা হলো")
    return default

def render(path, folder, width, height):
    """SVG → স্থির ভিত্তি-ছবি + আলাদা স্তরের PNG ও তাদের নড়ার তথ্য (ব্যাকগ্রাউন্ডের পিক্সেল মাপে)"""
    from playwright.sync_api import sync_playwright
    with open(path, "rb") as f:
        key = hashlib.md5(f.read() + f"{width}x{height}".encode()).hexdigest()[:10]
    root, shared, groups = _split(path)
    vx, vy, w, h = [float(v) for v in root.get("viewBox").split()]
    k = max(width / w, height / h)                      # পুরো পর্দা ভরা; নিচের দিক (মাটি) রাখা হয়
    ox, oy = (width - w * k) / 2, height - h * k
    base = os.path.join(folder, f"scene_{key}.jpg")
    info = os.path.join(folder, f"scene_{key}.json")
    meta = {"ground_y": (_meta(root, "data-ground", .5, .97, .84) * h * k + oy) / height,
            "person_height": _meta(root, "data-person", .1, .8, .38) * h * k / height}
    if os.path.exists(info) and os.path.exists(base):
        with open(info, encoding="utf-8") as f:
            return json.load(f)
    os.makedirs(folder, exist_ok=True)
    layers = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": width, "height": height})
            def shot(nodes, out, transparent):
                svg = ET.Element(f"{{{NS}}}svg", {"width": str(width), "height": str(height), "viewBox": root.get("viewBox"),
                                                  "preserveAspectRatio": "xMidYMax slice"})
                svg.extend([copy.deepcopy(n) for n in shared + nodes])
                page.set_content('<body style="margin:0">' + ET.tostring(svg, encoding="unicode"))
                page.screenshot(path=out, omit_background=transparent)
            first = bool(groups) and not groups[0][1]
            shot(groups[0][0] if first else [], base + ".png", False)
            with Image.open(base + ".png") as im:
                im.convert("RGB").save(base, "JPEG", quality=92)
            os.remove(base + ".png")
            for i, (nodes, m) in enumerate(groups[1 if first else 0:]):
                out = os.path.join(folder, f"scene_{key}_{i}.png")
                shot(nodes, out, True)
                with Image.open(out) as im:
                    box = im.getchannel("A").getbbox()
                    if not box:
                        continue
                    im.crop(box).save(out)
                px, py = ([float(v) for v in m["pivot"].replace(",", " ").split()] if m.get("pivot") else
                          (None, None))
                layer = {"png": out, "x": box[0], "y": box[1], "px": (box[0] + box[2]) / 2 if px is None else (px - vx) * k + ox,
                         "py": box[3] if py is None else (py - vy) * k + oy,
                         "anim": [a for a in m.get("anim", "").split() if a in ANIMS],
                         "react": [a for a in m.get("react", "").split() if a in REACTS],
                         "front": m.get("front") == "1", "when": m.get("when")}
                for name in ("amp", "speed", "phase", "radius", "parallax"):
                    if m.get(name):
                        layer[name] = float(m[name])
                layers.append(layer)
        finally:
            browser.close()
    out = {**meta, "image": base, "layers": layers}
    with open(info, "w", encoding="utf-8") as f:
        json.dump(out, f)
    return out

def background(prompt, folder, width, height, time="day"):
    """make_background-এর বদলি। ক্রম: অনুমোদিত → আগের আঁকা (pending) → নতুন আঁকা → যেকোনো অনুমোদিত। কিছুই না হলে None"""
    approved = library(folder)
    name, score = match(prompt, approved)
    path = approved.get(name) if score else None
    if not path:
        pending = library(folder, PENDING)
        other, found = match(prompt, pending)
        path = pending.get(other) if found else propose(prompt, approved.get(name))
        if not path:
            path = approved.get(name) or pending.get(other)
    if not path:
        return None
    try:
        r = render(path, folder, width, height)
    except Exception as e:
        print("SVG পরিবেশ আঁকা যায়নি:", type(e).__name__, str(e)[:100])
        return None
    return {"kind": "background", "name": os.path.splitext(os.path.basename(path))[0], "path": r["image"], "place": "other", "time": "day",
            "ground_y": r["ground_y"], "person_height": r["person_height"], "description": prompt[:120], "scenery": r["layers"]}
