"""SVG চরিত্র → অংশের PNG ও জোড়ার তথ্য। ফল puppet.build()-এর মতো: {main|side|back: {parts, joints_of, size, eyes, mouth, ...}}

ফোল্ডার: assets/characters/<নাম>/front.svg, side.svg, back.svg (চারপেয়ে প্রাণীর জন্য শুধু side.svg যথেষ্ট)
প্রতিটি অংশ <g id data-parent data-pivot="x,y" data-z>। মুখ-চোখ: mouth_closed|a|o|e, eyes_open|closed|angry|shock (parent=head)।
<svg>-তে ঐচ্ছিক: data-rig="quadruped", data-facing, data-look, data-voice, data-height (মানুষের তুলনায়), data-mouth="x,y"।"""
import os, copy, glob, hashlib
import wardrobe
import xml.etree.ElementTree as ET
from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(BASE, "assets", "characters")
VIEWS = (("main", "front"), ("side", "side"), ("back", "back"))
NS = "http://www.w3.org/2000/svg"
NEEDED = {"human": ("torso", "head", "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r"),
          "quadruped": ("body", "neck", "head", "leg_fl", "leg_fr", "leg_bl", "leg_br")}

# ---------------- এক ফাইলে সব দিক (view_front, view_side, view_back) ----------------
CACHE = os.path.join(BASE, ".hf_assets")                  # HF থেকে নামানো চরিত্র ও প্রাণী
SHEET_DIRS = [os.path.join(CACHE, "characters"), ROOT, os.path.join(BASE, "assets", "character")]
_fetched = []

def fetch():
    """HF dataset-এর assets/characters/ ও assets/animal/ থেকে SVG নামানো (প্রতি রানে একবার)"""
    if _fetched:
        return
    _fetched.append(True)
    try:
        from tools import hf_tools as store
        if not store.enabled():
            return
        for remote, local in (("assets/characters", "characters"), ("assets/animal", "animal"), ("assets/animals", "animal")):
            for item in store.list_files(remote):
                rel = item["path"][len(remote) + 1:]
                if not rel.lower().endswith(".svg") or ".." in rel:
                    continue
                if local == "animal" and "/" not in rel:          # animal/cow.svg → cow/side.svg
                    rel = f"{rel[:-4]}/side.svg"
                dest = os.path.join(CACHE, local, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                store.get_file(item["path"], dest)
    except Exception as e:
        print("HF থেকে চরিত্র আনা যায়নি:", type(e).__name__, str(e)[:120])
FACE = ("eyes_", "mouth_")
ROBOT_LIKE = ("robot", "animal")

def sheets():
    """{ফাইলের নাম (ছোট হাতের): পথ}। এগুলো থাকলে কেবল এরাই অভিনয় করে"""
    fetch()
    out = {}
    for folder in SHEET_DIRS:                                   # HF-এরটা আগে, একই নাম থাকলে সেটাই
        for path in sorted(glob.glob(os.path.join(folder, "*.svg"))):
            out.setdefault(os.path.splitext(os.path.basename(path))[0].lower(), path)
    return out

def _meta(path):
    return ET.parse(path).getroot().attrib

def find_sheet(*names):
    table = sheets()
    for n in names:
        n = str(n or "").strip().lower()
        if not n:
            continue
        for stem, path in table.items():
            if n in (stem, stem.split("_")[0], str(_meta(path).get("data-name", "")).strip().lower()):
                return path

def animals():
    """{নাম: ফোল্ডার}: চারপেয়ে রিগের প্রাণী-পাখি (assets/characters/<নাম>/side.svg)"""
    fetch()
    out = {}
    for base in (os.path.join(CACHE, "animal"), ROOT):
        for path in sorted(glob.glob(os.path.join(base, "*", "side.svg"))):
            if _meta(path).get("data-rig") == "quadruped":
                out.setdefault(os.path.basename(os.path.dirname(path)).lower(), os.path.dirname(path))
    return out

def find_animal(*names):
    table = animals()
    for n in names:
        n = str(n or "").strip().lower()
        for stem, folder in table.items():
            if n and n in (stem, str(_meta(os.path.join(folder, "side.svg")).get("data-name", "")).lower()):
                return folder

def dress(source, outfit, folder):
    return wardrobe.dress(source, outfit, folder)

def cast_brief():
    """লেখকের জন্য: কারা আছে"""
    rows = []
    for stem, path in sheets().items():
        a = _meta(path)
        rows.append({"id": stem.split("_")[0], "name": a.get("data-name", stem), "voice": a.get("data-voice") or "male",
                     "look": ", ".join(x for x in (a.get("data-type"), a.get("data-dress")) if x), "role": a.get("data-role", ""),
                     "outfits": [] if wardrobe.locked(stem, a) else sorted(wardrobe.PRESETS)})
    if rows:                                          # নিজের মানুষ-চরিত্র থাকলে প্রাণীরাও তালিকায়
        for stem, folder in animals().items():
            a = _meta(os.path.join(folder, "side.svg"))
            rows.append({"id": stem, "name": a.get("data-name", stem), "voice": a.get("data-voice") or "child",
                         "look": a.get("data-look", stem), "role": "animal", "outfits": []})
    return rows

def cast(characters):
    """পরিকল্পনার প্রতিটি চরিত্রকে আপনার কোনো SVG দেওয়া: নাম মিললে সেটাই, না হলে কম ব্যবহৃত ও গলা মেলে এমনটা"""
    table = sheets()
    if not table:
        return characters
    used = {}
    for ch in characters:
        animal = find_animal(ch.get("asset"), ch.get("id"), ch.get("name"))
        if animal:                                    # প্রাণীকে মানুষের রিগ দেওয়া হবে না
            ch["asset"] = os.path.basename(animal).lower()
            continue
        path = find_sheet(ch.get("asset"), ch.get("id"), ch.get("name"))
        if path:
            ch["asset"] = os.path.splitext(os.path.basename(path))[0].lower()
            used[ch["asset"]] = used.get(ch["asset"], 0) + 1
        else:
            ch.pop("asset", None)
    for ch in characters:
        if "asset" in ch:
            continue
        def score(stem):
            a = _meta(table[stem])
            return (used.get(stem, 0), a.get("data-voice") != ch.get("voice"), a.get("data-type") in ROBOT_LIKE, stem)
        ch["asset"] = min(table, key=score)
        used[ch["asset"]] = used.get(ch["asset"], 0) + 1
    return characters

def split_sheet(path):
    """এক ফাইলের SVG → {view: (svg, {অংশ: <g>}, ধরন)}, বাকি রিগের বোঝার আকারে (নাম, অভিভাবক, স্তর)"""
    ET.register_namespace("", NS)
    root = ET.parse(path).getroot()
    views = {g.get("id"): g for g in root if g.tag == f"{{{NS}}}g" and str(g.get("id", "")).startswith("view_")}
    shared = [c for c in root if c.tag in (f"{{{NS}}}defs", f"{{{NS}}}style")]
    out = {}
    for view, stem in VIEWS:
        box = views.get(f"view_{stem}")
        if box is None:
            continue
        svg = ET.Element(f"{{{NS}}}svg", {"width": "600", "height": "1000", "viewBox": "0 0 600 1000"})
        for key in ("data-height", "data-voice", "data-facing"):
            if root.get(key):
                svg.set(key, root.get(key))
        svg.extend(shared)
        inherited = {k: v for k, v in box.attrib.items() if k not in ("id", "transform")}
        raw = [(c, str(c.get("id", ""))) for c in box if c.tag == f"{{{NS}}}g"]
        parts = {i[len(stem) + 1:]: c for c, i in raw if i.startswith(stem + "_")}
        if "head" not in parts or "torso" not in parts:
            raise ValueError(f"{path}: view_{stem}-এ head/torso নেই")
        groups = {}
        for name, node in parts.items():
            g = copy.deepcopy(node)
            for k, v in inherited.items():
                g.attrib.setdefault(k, v)
            limb, _, hand = name.rpartition("_")
            far = -1 if stem == "side" and hand == "l" else 1          # পাশ থেকে বাঁ অঙ্গ পেছনে
            parent, z = {"torso": ("root", 0), "head": ("torso", 2), "uarm": ("torso", 3 * far), "farm": (f"uarm_{hand}", 1),
                         "hand": (f"farm_{hand}", 1), "thigh": ("root", -2 if far < 0 else -1), "shin": (f"thigh_{hand}", 1),
                         "foot": (f"shin_{hand}", 1), "skirt": ("root", -1)}.get(limb or name, (None, None))
            if name.startswith(FACE):
                parent, z = "head", 4
                g.set("data-pivot", parts["head"].get("data-pivot"))
            own = str(node.get("data-parent") or "")                  # ফাইলে দেওয়া থাকলে সেটাই চূড়ান্ত
            if own:
                own = own[len(stem) + 1:] if own.startswith(stem + "_") else own
                if not name.startswith("thigh_") and (own == "root" or own in parts):   # রিগে ঊরু শরীরের মূলে থাকে (হাঁটা/বসা)
                    parent = own
            if node.get("data-z") is not None:
                z = float(node.get("data-z"))
            g.attrib.pop("display", None)                             # লুকানো ভঙ্গি আলাদা করে আঁকা হয়, দেখানো ঠিক করে রিগ
            g.attrib.pop("visibility", None)
            if parent is None or not g.get("data-pivot") or not len(g):
                continue
            g.set("id", name)
            g.set("data-parent", parent)
            g.set("data-z", str(z))
            groups[name] = g
            svg.append(g)
        missing = [n for n in NEEDED["human"] if n not in groups]
        if missing:
            raise ValueError(f"{path}: view_{stem}-এ অংশ নেই {missing}")
        out[view] = (svg, groups, "human")
    if "main" not in out:
        raise ValueError(f"{path}: view_front নেই")
    return out

def find(*names):
    """নামগুলোর কোনোটির SVG ফাইল বা ফোল্ডার থাকলে তার পথ"""
    if sheets():                                   # নিজের এক-ফাইল চরিত্র থাকলে পুরোনো ফোল্ডারগুলো বাদ
        return find_sheet(*names) or find_animal(*names)
    for n in names:
        n = os.path.basename(str(n or "").strip().lower())
        folder = os.path.join(ROOT, n)
        if n and any(os.path.exists(os.path.join(folder, f"{v}.svg")) for _, v in VIEWS):
            return folder

def listing():
    """লেখক-এজেন্টের জন্য SVG চরিত্রের তালিকা"""
    if sheets():
        return [{"name": c["id"], "kind": "character", "look": c["look"], "voice": c["voice"], "emotions": []} for c in cast_brief()]
    rows = []
    for n in sorted(os.listdir(ROOT)) if os.path.isdir(ROOT) else []:
        if find(n):
            a = ET.parse(_first(find(n))).getroot().attrib
            rows.append({"name": n, "kind": "character", "look": a.get("data-look", n), "voice": a.get("data-voice"), "emotions": []})
    return rows

def _first(folder):
    return next(p for p in (os.path.join(folder, f"{v}.svg") for _, v in VIEWS) if os.path.exists(p))

def _xy(text):
    return [float(v) for v in text.replace(",", " ").split()]        # "x,y" বা "x y"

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
    if os.path.isfile(source):                              # এক ফাইলে সব দিক
        with open(source, "rb") as f:
            digest = hashlib.md5(f.read()).hexdigest()[:8]
        views = [(view, f"{digest}{view}", data) for view, data in split_sheet(source).items()]
    else:
        views = []
        for view, stem in VIEWS:
            path = os.path.join(source, f"{stem}.svg")
            if os.path.exists(path):
                with open(path, "rb") as f:
                    views.append((view, hashlib.md5(f.read()).hexdigest()[:10], parse(path)))
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            for view, key, (svg, groups, kind) in views:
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
    elif "mouth_closed" in groups and groups["mouth_closed"].get("data-pivot") == groups["head"].get("data-pivot"):
        m = images["mouth_closed"].getbbox()
        entry["points"]["mouth"] = [(m[0] + m[2]) / 2 - head[0], (m[1] + m[3]) / 2 - head[1]]
    elif "mouth_closed" in groups:
        q = _xy(groups["mouth_closed"].get("data-pivot"))
        entry["points"]["mouth"] = [q[0] - head[0], q[1] - head[1]]
    entry["preview"] = os.path.join(folder, f"svg_{key}_preview.png")
    full.crop((int(x0), int(y0), int(x0) + size[0], bottom)).save(entry["preview"])
    return entry
