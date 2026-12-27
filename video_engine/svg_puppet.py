"""SVG চরিত্র → অংশের PNG ও জোড়ার তথ্য। ফল puppet.build()-এর মতো: {main|side|back: {parts, joints_of, size, eyes, mouth, ...}}

ফোল্ডার: assets/characters/<নাম>/front.svg, side.svg, back.svg (চারপেয়ে প্রাণীর জন্য শুধু side.svg যথেষ্ট)
প্রতিটি অংশ <g id data-parent data-pivot="x,y" data-z>। মুখ-চোখ: mouth_closed|a|o|e, eyes_open|closed|angry|shock (parent=head)।
<svg>-তে ঐচ্ছিক: data-rig="quadruped", data-facing, data-look, data-voice, data-height (মানুষের তুলনায়), data-mouth="x,y"।"""
import os, hashlib
import xml.etree.ElementTree as ET
from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(BASE, "assets", "characters")
VIEWS = (("main", "front"), ("side", "side"), ("back", "back"))
NS = "http://www.w3.org/2000/svg"
NEEDED = {"human": ("torso", "head", "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r"),
          "quadruped": ("body", "neck", "head", "leg_fl", "leg_fr", "leg_bl", "leg_br")}

def find(*names):
    """নামগুলোর কোনোটির SVG ফোল্ডার থাকলে তার পথ"""
    for n in names:
        n = os.path.basename(str(n or "").strip().lower())
        folder = os.path.join(ROOT, n)
        if n and any(os.path.exists(os.path.join(folder, f"{v}.svg")) for _, v in VIEWS):
            return folder

def listing():
    """লেখক-এজেন্টের জন্য SVG চরিত্রের তালিকা"""
    rows = []
    for n in sorted(os.listdir(ROOT)) if os.path.isdir(ROOT) else []:
        if find(n):
            a = ET.parse(_first(find(n))).getroot().attrib
            rows.append({"name": n, "kind": "character", "look": a.get("data-look", n), "voice": a.get("data-voice"), "emotions": []})
    return rows

def _first(folder):
    return next(p for p in (os.path.join(folder, f"{v}.svg") for _, v in VIEWS) if os.path.exists(p))

def _xy(text):
    return [float(v) for v in text.split(",")]

def parse(path):
    """যাচাইসহ পড়া: (root উপাদান, {id: উপাদান}, ধরন)"""
    ET.register_namespace("", NS)
    svg = ET.parse(path).getroot()
    groups = {g.get("id"): g for g in svg.iter(f"{{{NS}}}g") if g.get("data-pivot")}
    kind = svg.get("data-rig", "human")
    missing = [n for n in NEEDED[kind] if n not in groups]
    if missing:
        raise ValueError(f"{path}: অংশ নেই {missing}")
    for n, g in groups.items():
        parent = g.get("data-parent", "root")
        if parent != "root" and parent not in groups:
            raise ValueError(f"{path}: {n}-এর অভিভাবক '{parent}' নেই")
    return svg, groups, kind

def render(page, svg, groups, folder, key):
    """প্রতিটি অংশ আলাদা করে স্বচ্ছ PNG"""
    width, height = int(float(svg.get("width"))), int(float(svg.get("height")))
    page.set_viewport_size({"width": width, "height": height})
    images = {}
    for name in groups:
        path = os.path.join(folder, f"svg_{key}_{name}.png")
        if not os.path.exists(path):
            doc = ET.Element(f"{{{NS}}}svg", {k: svg.get(k) for k in ("width", "height", "viewBox")})
            doc.extend([c for c in svg if c.tag != f"{{{NS}}}g"] + [groups[name]])
            page.set_content('<body style="margin:0">' + ET.tostring(doc, encoding="unicode"))
            page.screenshot(path=path, omit_background=True, clip={"x": 0, "y": 0, "width": width, "height": height})
        with Image.open(path) as im:
            images[name] = im.convert("RGBA")
    return images

def build(source, folder):
    from playwright.sync_api import sync_playwright
    os.makedirs(folder, exist_ok=True)
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            for view, stem in VIEWS:
                path = os.path.join(source, f"{stem}.svg")
                if not os.path.exists(path):
                    continue
                with open(path, "rb") as f:
                    key = hashlib.md5(f.read()).hexdigest()[:10]
                svg, groups, kind = parse(path)
                out[view] = _entry(svg, groups, kind, render(page, svg, groups, folder, key), folder, key)
        finally:
            browser.close()
    if "main" not in out:                                   # চারপেয়ে: পাশের ছবিই প্রধান
        out = {"main": out["side"]}
    return out

def _entry(svg, groups, kind, images, folder, key):
    order, left = [], dict(groups)
    while left:                                             # অভিভাবক সবসময় সন্তানের আগে
        ready = [n for n, g in left.items() if g.get("data-parent", "root") not in left]
        if not ready:
            raise ValueError("অংশগুলোর অভিভাবক-সম্পর্ক ঘুরে নিজের কাছে এসেছে")
        order += ready
        for n in ready:
            left.pop(n)
    hidden = [n for n in order if n.startswith(("mouth_", "eyes_")) and n not in ("mouth_closed", "eyes_open")]
    full = Image.new("RGBA", images[order[0]].size)
    for n in sorted((n for n in order if n not in hidden), key=lambda n: float(groups[n].get("data-z", 0))):
        full.alpha_composite(images[n])
    box = full.getbbox()
    cx, bottom = float(svg.get("viewBox").split()[2]) / 2, box[3]
    size = [int(round(2 * max(cx - box[0], box[2] - cx))), bottom - box[1]]
    x0, y0 = cx - size[0] / 2, box[1]
    entry = {"parts": {}, "joints_of": {}, "size": size, "skirt": "skirt" in groups, "kind": kind,
             "facing": svg.get("data-facing", "front"), "height_frac": float(svg.get("data-height", 1)),
             "eyes": [], "eye_size": 0, "mouth": None, "skin": None, "points": {}}
    for n in order:
        b = images[n].getbbox()
        if not b:
            raise ValueError(f"অংশ '{n}' খালি")
        part = os.path.join(folder, f"svg_{key}_{n}_cut.png")
        images[n].crop(b).save(part)
        pivot = _xy(groups[n].get("data-pivot"))
        entry["parts"][n] = part
        entry["joints_of"][n] = {"pivot": [pivot[0] - b[0], pivot[1] - b[1]], "joint": [pivot[0] - x0, pivot[1] - y0],
                                 "parent": groups[n].get("data-parent", "root"), "z": float(groups[n].get("data-z", 0))}
    head = _xy(groups["head"].get("data-pivot"))
    if svg.get("data-mouth"):
        q = _xy(svg.get("data-mouth"))
        entry["points"]["mouth"] = [q[0] - head[0], q[1] - head[1]]
    elif "mouth_closed" in groups:
        q = _xy(groups["mouth_closed"].get("data-pivot"))
        entry["points"]["mouth"] = [q[0] - head[0], q[1] - head[1]]
    entry["preview"] = os.path.join(folder, f"svg_{key}_preview.png")
    full.crop((int(x0), int(y0), int(x0) + size[0], bottom)).save(entry["preview"])
    return entry
