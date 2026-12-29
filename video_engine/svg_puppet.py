"""SVG চরিত্র → অংশের PNG ও জোড়ার তথ্য। ফল puppet.build()-এর মতো: {main|side|back: {parts, joints_of, size, eyes, mouth, ...}}

ফোল্ডার: assets/characters/<নাম>/front.svg, side.svg, back.svg (চারপেয়ে প্রাণীর জন্য শুধু side.svg যথেষ্ট)
প্রতিটি অংশ <g id data-parent data-pivot="x,y" data-z>। মুখ-চোখ: mouth_closed|a|o|e, eyes_open|closed|angry|shock (parent=head)।
<svg>-তে ঐচ্ছিক: data-rig="quadruped", data-facing, data-look, data-voice, data-height (মানুষের তুলনায়), data-mouth="x,y"।"""
import os, copy, glob, json, hashlib
import wardrobe
from behaviors import registry
import xml.etree.ElementTree as ET
from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(BASE, "assets", "characters")
VIEWS = (("main", "front"), ("side", "side"), ("back", "back"), ("top", "top"), ("bottom", "bottom"))
NS = "http://www.w3.org/2000/svg"
NEEDED = {"human": ("torso", "head", "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r"),
          "quadruped": ("body", "neck", "head", "leg_fl", "leg_fr", "leg_bl", "leg_br"),
          "bird": ("body", "head", "leg_l", "leg_r")}

# ---------------- এক ফাইলে সব দিক (view_front, view_side, view_back, view_top, view_bottom) ----------------
CACHE = registry.CACHE                                      # HF থেকে নামানো চরিত্র ও প্রাণী
SHEET_DIRS = [ROOT, os.path.join(BASE, "assets", "character")]
ANIMAL_RIGS = ("quadruped", "bird")

def fetch():
    registry.sync()

FACE = ("eyes_", "mouth_")
ROBOT_LIKE = ("robot", "animal")

def sheets(pending=False):
    """{ফাইলের নাম: পথ} অনুমোদিত চরিত্র। এগুলো থাকলে কেবল এরাই অভিনয় করে। pending=True: এজেন্টের তৈরিগুলো"""
    out = dict(registry.files("characters", pending))
    if not pending:
        for folder in SHEET_DIRS:                              # HF-এরটা আগে
            for path in sorted(glob.glob(os.path.join(folder, "*.svg"))):
                out.setdefault(os.path.splitext(os.path.basename(path))[0].lower(), path)
    return out

def _meta(path):
    return ET.parse(path).getroot().attrib

def find_sheet(*names):
    """নাম, সংখ্যাওয়ালা নাম বা data-name মিলিয়ে; স্থায়ী আগে, তারপর pending"""
    for table in (sheets(), sheets(pending=True)):
        for n in names:
            n = str(n or "").strip().lower()
            if not n:
                continue
            same = registry.variants(n, table)
            if same:
                return table[same[0]]
            for stem, path in table.items():
                if n in (stem.split("_")[0], str(_meta(path).get("data-name", "")).strip().lower()):
                    return path

def animals():
    """{নাম: উৎস}: প্রাণী ও পাখি। উৎস = assets/animal/<নাম>.svg, অথবা পুরোনো ধাঁচের <নাম>/side.svg ফোল্ডার"""
    found = {}
    table = registry.files("animal")
    for stem, path in table.items():
        found[stem] = path
    for base in (os.path.join(CACHE, "animal"), ROOT):
        for path in sorted(glob.glob(os.path.join(base, "*", "side.svg"))):
            found.setdefault(os.path.basename(os.path.dirname(path)).lower(), os.path.dirname(path))
    out = {}
    for stem, source in found.items():
        try:
            if _meta(animal_file(source)).get("data-rig") in ANIMAL_RIGS:
                out[stem] = source
        except (OSError, ET.ParseError) as e:
            print("প্রাণীর SVG পড়া যায়নি:", stem, str(e)[:80])
    return out

def animal_file(source):
    return os.path.join(source, "side.svg") if os.path.isdir(source) else source

def stem_of(source):
    return os.path.splitext(os.path.basename(source))[0].lower()

def find_animal(*names):
    table = animals()
    for n in names:
        n = str(n or "").strip().lower()
        if not n:
            continue
        same = registry.variants(n, table)
        if same:
            return table[same[0]]
        for stem, source in table.items():
            if n == str(_meta(animal_file(source)).get("data-name", "")).lower():
                return source

def dress(source, outfit, folder):
    return wardrobe.dress(source, outfit, folder)

def cast_brief():
    """লেখকের জন্য: কারা আছে। goat, goat_2 একই নামে একবার"""
    rows, seen = [], set()
    for stem, path in sheets().items():
        a = _meta(path)
        ident = registry.base_name(stem).split("_")[0]
        if ident in seen:
            ident = stem
        seen.add(ident)
        rows.append({"id": ident, "name": a.get("data-name", stem), "voice": a.get("data-voice") or "male",
                     "look": ", ".join(x for x in (a.get("data-type"), a.get("data-dress")) if x), "role": a.get("data-role", ""),
                     "outfits": [] if wardrobe.locked(stem, a) else sorted(wardrobe.PRESETS), **_own(path)})
    if rows:                                          # নিজের মানুষ-চরিত্র থাকলে প্রাণীরাও তালিকায়
        for stem, source in animals().items():
            path = animal_file(source)
            a = _meta(path)
            rows.append({"id": stem, "name": a.get("data-name", stem), "voice": a.get("data-voice") or "child",
                         "look": a.get("data-look", stem), "role": "animal", "outfits": [], **_own(path)})
    return rows

def metadata(root):
    """<metadata id="behaviors">{JSON}</metadata> → dict"""
    for node in root.iter(f"{{{NS}}}metadata"):
        if node.get("id") == "behaviors":
            try:
                data = json.loads(node.text or "{}")
                return data if isinstance(data, dict) else {}
            except ValueError as e:
                print("behaviors metadata-র JSON ভুল:", str(e)[:80])
    return {}

def _own(path):
    """চরিত্রের নিজের action/effect-এর নাম (পরিকল্পকের জন্য)"""
    meta = metadata(ET.parse(path).getroot())
    out = {k: sorted(meta[k]) for k in ("actions", "effects") if isinstance(meta.get(k), dict) and meta[k]}
    return {"builtin": out} if out else {}

def cast(characters):
    """পরিকল্পনার প্রতিটি চরিত্রকে SVG দেওয়া: নাম মিললে সেটাই (goat, goat_2 পালা করে), না হলে কম ব্যবহৃত ও গলা মেলে এমনটা"""
    table, extra, zoo = sheets(), sheets(pending=True), animals()
    used = {}

    def take(names, pool):
        best = None
        for n in names:
            same = registry.variants(n, pool)
            if same:
                best = min(same, key=lambda s: used.get(s, 0))
                break
        if best:
            used[best] = used.get(best, 0) + 1
        return best

    for ch in characters:
        names = [str(x).strip().lower() for x in (ch.get("asset"), ch.get("id"), ch.get("name")) if x]
        animal = take(names, zoo) or (stem_of(find_animal(*names)) if find_animal(*names) else None)
        if animal:                                    # প্রাণীকে মানুষের রিগ দেওয়া হবে না
            ch["asset"] = animal
            continue
        stem = take(names, table) or take(names, extra)
        if not stem:
            path = find_sheet(*names)
            stem = stem_of(path) if path else None
        if stem:
            ch["asset"] = stem
        elif table:
            ch.pop("asset", None)
    for ch in characters:
        if "asset" in ch or not table:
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
        need = NEEDED["human"] if stem not in ("top", "bottom") else ("torso", "head")   # ওপর/নিচ: হাত-পা ঐচ্ছিক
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
            if parent is None and own:                                # চরিত্রের নিজের বাড়তি অংশ (প্যানেল, অ্যান্টেনা...)
                z = 1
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
        missing = [n for n in need if n not in groups]
        if missing:
            raise ValueError(f"{path}: view_{stem}-এ অংশ নেই {missing}")
        anchors = {}                                              # <circle id="front_anchor_chest" data-parent="front_torso" cx cy/>
        for node in box.iter():
            ident = str(node.get("id", ""))
            if ident.startswith(f"{stem}_anchor_"):
                parent = str(node.get("data-parent") or "torso")
                parent = parent[len(stem) + 1:] if parent.startswith(stem + "_") else parent
                anchors[ident[len(stem) + 8:]] = (parent, float(node.get("cx", 0)), float(node.get("cy", 0)))
        out[view] = (svg, groups, "human", anchors)
    if "main" not in out:
        raise ValueError(f"{path}: view_front নেই")
    return out

def find(*names):
    """নামগুলোর কোনোটির SVG ফাইল বা ফোল্ডার থাকলে তার পথ"""
    hit = find_animal(*names) or find_sheet(*names)
    if hit or sheets():                            # নিজের এক-ফাইল চরিত্র থাকলে পুরোনো ফোল্ডারগুলো বাদ
        return hit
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
    for stem, path in sheets(pending=True).items():
        a = _meta(path)
        rows.append({"name": stem, "kind": "character", "look": a.get("data-look", stem), "voice": a.get("data-voice"), "emotions": []})
    for stem, source in animals().items():
        a = _meta(animal_file(source))
        rows.append({"name": stem, "kind": "character", "look": a.get("data-look", stem), "voice": a.get("data-voice"), "emotions": []})
    for n in sorted(os.listdir(ROOT)) if os.path.isdir(ROOT) else []:
        if find(n):
            a = ET.parse(_first(find(n))).getroot().attrib
            rows.append({"name": n, "kind": "character", "look": a.get("data-look", n), "voice": a.get("data-voice"), "emotions": []})
    return list({r["name"]: r for r in rows}.values())

def _first(folder):
    if os.path.isfile(folder):
        return folder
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
    behaviors = {}
    if os.path.isfile(source) and _meta(source).get("data-rig") in ANIMAL_RIGS:     # প্রাণী/পাখি: এক ফাইল, পাশ থেকে
        with open(source, "rb") as f:
            digest = hashlib.md5(f.read()).hexdigest()[:10]
        views = [("side", digest, (*parse(source), _anchors(source)))]
        behaviors = metadata(ET.parse(source).getroot())
    elif os.path.isfile(source):                            # এক ফাইলে সব দিক
        with open(source, "rb") as f:
            digest = hashlib.md5(f.read()).hexdigest()[:8]
        views = [(view, f"{digest}{view}", data) for view, data in split_sheet(source).items()]
        behaviors = metadata(ET.parse(source).getroot())
    else:
        views = []
        for view, stem in VIEWS:
            path = os.path.join(source, f"{stem}.svg")
            if os.path.exists(path):
                with open(path, "rb") as f:
                    views.append((view, hashlib.md5(f.read()).hexdigest()[:10], (*parse(path), _anchors(path))))
                behaviors = behaviors or metadata(ET.parse(path).getroot())
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            for view, key, (svg, groups, kind, anchors) in views:
                out[view] = _entry(svg, groups, kind, render(page, svg, groups, folder, key), folder, key, anchors)
        finally:
            browser.close()
    if "main" not in out:                                   # চারপেয়ে: পাশের ছবিই প্রধান
        out = {"main": out["side"]}
    out["main"]["behaviors"] = behaviors
    return out

def _anchors(path):
    """প্রাণীর ফাইল: <circle id="anchor_back" data-parent="body" cx cy/>"""
    out = {}
    for node in ET.parse(path).getroot().iter():
        ident = str(node.get("id", ""))
        if ident.startswith("anchor_"):
            out[ident[7:]] = (node.get("data-parent") or "body", float(node.get("cx", 0)), float(node.get("cy", 0)))
    return out

def _entry(svg, groups, kind, images, folder, key, anchors=None):
    order, left = [], dict(groups)
    while left:                                             # অভিভাবক সবসময় সন্তানের আগে
        ready = [n for n, g in left.items() if g.get("data-parent", "root") not in left]
        if not ready:
            raise ValueError("অংশগুলোর অভিভাবক-সম্পর্ক ঘুরে নিজের কাছে এসেছে")
        order += ready
        for n in ready:
            left.pop(n)
    own_hidden = [n for n in order if groups[n].get("data-hidden") == "1"]      # action ছাড়া দেখা যায় না
    hidden = own_hidden + [n for n in order if n.startswith(("mouth_", "eyes_")) and n not in ("mouth_closed", "eyes_open")]
    full = Image.new("RGBA", images[order[0]].size)
    for n in sorted((n for n in order if n not in hidden), key=lambda n: float(groups[n].get("data-z", 0))):
        full.alpha_composite(images[n])
    box = full.getbbox()
    cx, bottom = float(svg.get("viewBox").split()[2]) / 2, box[3]
    size = [int(round(2 * max(cx - box[0], box[2] - cx))), bottom - box[1]]
    x0, y0 = cx - size[0] / 2, box[1]
    entry = {"parts": {}, "joints_of": {}, "size": size, "skirt": "skirt" in groups, "kind": kind,
             "facing": svg.get("data-facing", "front"), "height_frac": float(svg.get("data-height", 1)),
             "eyes": [], "eye_size": 0, "mouth": None, "skin": None, "points": {}, "hidden": own_hidden, "anchors": {}}
    for name, (part_name, ax, ay) in (anchors or {}).items():                    # অংশের pivot থেকে দূরত্ব
        if part_name in groups:
            q = _xy(groups[part_name].get("data-pivot"))
            entry["anchors"][name] = {"part": part_name, "at": [ax - q[0], ay - q[1]]}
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
