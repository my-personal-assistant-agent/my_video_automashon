"""SVG দিয়ে ইন্টারেক্টিভ পরিবেশ (ব্যাকগ্রাউন্ড ছবির বদলে)।

কোথায় থাকে: HF dataset assets/scenes/*.svg (আগে), তারপর রেপোর assets/scenes/*.svg।
<svg viewBox data-ground="0.84" data-person="0.38" data-tags="village yard ...">
ওপরের স্তরের <g> যা যা করতে পারে:
  data-anim  : sway bob pulse spin blink fall drift (সবসময় নড়ে)
  data-react : shake bend hop ripple glow flee      (চরিত্র/প্রাণী কাছে গেলে সাড়া)
  data-pivot="x,y" data-amp data-speed data-phase data-radius(চওড়ার ভাগ) data-parallax
  data-front="1" (চরিত্রের সামনে)   data-when="night" (শুধু রাতে)
LLM-এর বানানো পরিবেশ assets/pending/scenes/-এ যায়; আপনি দেখে assets/scenes/-এ সরালে তবেই ব্যবহার হয়।"""
import os, re, glob, copy, json, hashlib
import xml.etree.ElementTree as ET
from PIL import Image

E = os.environ.get
BASE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(BASE, "assets", "scenes")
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

def library(folder):
    """{নাম: স্থানীয় পথ}। HF-এর ফাইল একই নামের রেপো-ফাইলকে ছাপিয়ে যায়। pending/ কখনো নয়"""
    out = {os.path.splitext(os.path.basename(p))[0]: p for p in sorted(glob.glob(os.path.join(FOLDER, "*.svg")))}
    try:
        from tools import hf_tools as store
        if store.enabled():
            for path, _ in store.list_dir("assets/scenes"):
                if path.lower().endswith(".svg"):
                    local = os.path.join(folder, "hf_scenes", os.path.basename(path))
                    if not os.path.exists(local):
                        os.makedirs(os.path.dirname(local), exist_ok=True)
                        store.get_file(path, local)
                    with open(local, encoding="utf-8") as f:
                        bad = check(f.read())
                    if bad:
                        print("পরিবেশ বাদ:", path, bad)
                    else:
                        out[os.path.splitext(os.path.basename(path))[0]] = local
    except Exception as e:
        print("HF পরিবেশ পড়া যায়নি:", type(e).__name__)
    return out

def _words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z\u0980-\u09ff]{3,}", str(text).lower())}

def match(prompt, lib):
    """(নাম, মিল কত)। নাম ও data-tags-এর সাথে বর্ণনার শব্দ মেলানো"""
    want = _words(prompt)
    scored = []
    for name, path in lib.items():
        tags = ET.parse(path).getroot().get("data-tags", "")
        scored.append((len(want & (_words(tags) | _words(name.replace("_", " ")))), name))
    score, name = max(scored, key=lambda x: (x[0], x[1] == DEFAULT))
    return (name, score) if score else (DEFAULT if DEFAULT in lib else name, 0)

def propose(prompt, lib):
    """মিল না থাকলে LLM নতুন পরিবেশ আঁকে → assets/pending/scenes/ (রিভিউয়ের জন্য)। ফল: স্থানীয় পথ বা None"""
    name = "scene_" + hashlib.md5(prompt.encode()).hexdigest()[:8]
    local = os.path.join(BASE, "assets", "pending", "scenes", name + ".svg")
    if os.path.exists(local):
        return local
    try:
        from llm import _llm
        from tools import hf_tools as store
        with open(lib.get(DEFAULT) or next(iter(lib.values())), encoding="utf-8") as f:
            example = f.read()
        out = _llm("Draw a 2D cartoon background as SVG for this place (no people, keep the ground in the lower middle empty): "
                   f"{prompt}\nFollow the example's structure exactly: same viewBox, data-ground, data-person, data-tags, top-level <g> "
                   f"elements with data-anim ({ANIMS}) and data-react ({REACTS}) and data-pivot. Only basic shapes and gradients; "
                   'no text, image, script or external link. Return JSON {"svg": "..."}.\nExample:\n' + example[:9000])
        text = str(out.get("svg") or "")
        errors = check(text)
        if errors:
            print("নতুন পরিবেশ বাতিল:", errors)
            return None
        os.makedirs(os.path.dirname(local), exist_ok=True)
        with open(local, "w", encoding="utf-8") as f:
            f.write(text)
        if store.enabled():
            store.put_file(local, f"assets/pending/scenes/{name}.svg")
        print("নতুন পরিবেশ রিভিউয়ের জন্য রাখা হলো: assets/pending/scenes/" + name + ".svg")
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
    meta = {"ground_y": (float(root.get("data-ground", .84)) * h * k + oy) / height,
            "person_height": float(root.get("data-person", .38)) * h * k / height}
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
    """make_background-এর বদলি। ব্যর্থ হলে None (তখন আগের ছবি-পদ্ধতি)"""
    lib = library(folder)
    if not lib:
        return None
    name, score = match(prompt, lib)
    path = lib[name]
    if not score:
        new = propose(prompt, lib)
        if new and E("SCENE_AUTO_USE") == "1":
            path, name = new, os.path.splitext(os.path.basename(new))[0]
    try:
        r = render(path, folder, width, height)
    except Exception as e:
        print("SVG পরিবেশ আঁকা যায়নি:", type(e).__name__, str(e)[:100])
        return None
    return {"kind": "background", "name": name, "path": r["image"], "place": "other", "time": "day", "ground_y": r["ground_y"],
            "person_height": r["person_height"], "description": prompt[:120], "scenery": r["layers"]}
