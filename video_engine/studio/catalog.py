"""এজেন্টের খোঁজার অংশ: চরিত্র, প্রাণী, প্রপ, পরিবেশ, action, effect, জিনিস, ক্যামেরা। শুধু পড়ে, কিছু বদলায় না।"""
import json, re
import xml.etree.ElementTree as ET
from behaviors import library, registry
from timeline import timeline_validator as tv

# ট্র্যাকে সরাসরি লেখা যায় এমন কাজ: নাম → (বর্ণনা, দরকারি প্যারামিটার, ঐচ্ছিক)
CORE = {
    "walk": ("হেঁটে নতুন জায়গায় যাওয়া", ["to"], ["depth"]),
    "turn": ("বাঁ বা ডান দিকে ঘোরা (পাশের দৃশ্যে ও প্রাণীতে দেখা যায়)", ["dir"], []),
    "view": ("কোন দিক থেকে দেখা যাবে: front side back top bottom", ["view"], []),
    "face": ("মুখ বা চোখের ভাব", ["face"], []),
    "pose": ("জোড়ার কোণ (রেডিয়ান, -2.5..2.5)", ["angles"], []),
    "jump": ("লাফ দিয়ে আবার আগের জায়গায়", [], ["height"]),
    "wave": ("হাত নাড়া", ["hand"], []),
    "point": ("আঙুল দিয়ে দেখানো", ["hand"], []),
    "reach": ("জিনিসের দিকে হাত বাড়ানো", ["target", "hand"], []),
    "knock": ("দরজায় টোকা", ["target", "hand"], []),
    "pick_up": ("টেবিলের জিনিস হাতে নেওয়া", ["target", "hand"], []),
    "put_down": ("হাতের জিনিস টেবিলে রাখা", ["target"], []),
    "open_door": ("দরজা খোলা", ["target", "hand"], []),
    "close_door": ("দরজা বন্ধ করা", ["target", "hand"], []),
    "sit_down": ("চেয়ারে বসা", ["target"], []),
    "stand_up": ("চেয়ার থেকে ওঠা", ["target"], []),
    "enter_room": ("খোলা দরজা দিয়ে ভেতরে যাওয়া", ["target"], []),
    "exit_room": ("খোলা দরজা দিয়ে বেরিয়ে আসা", ["target"], []),
}
CAMERA = tuple(tv.PRESETS)
WEATHER = ("none", "rain", "sparkle", "hearts", "vignette", "speed_lines")
ANIMAL_KINDS = ("animal",)
KINDS = ("character", "animal", "prop", "scene", "action", "effect", "object")
_FOLDER = {"character": "characters", "animal": "animal", "prop": "props", "scene": "scenes"}

def _words(text):
    return set(re.findall(r"[a-z0-9\u0980-\u09ff]{2,}", str(text).lower().replace("_", " ")))

def _root_attrs(path):
    try:
        return dict(ET.parse(path).getroot().attrib)
    except (ET.ParseError, OSError):
        return None

def _svg_rows(kind):
    for name, path in registry.files(_FOLDER[kind]).items():
        a = _root_attrs(path)
        if a is None:
            continue
        about = a.get("data-about") or ", ".join(x for x in (a.get("data-name"), a.get("data-look"), a.get("data-type"), a.get("data-dress"), a.get("data-role")) if x)
        yield {"kind": kind, "name": name, "about": about, "tags": a.get("data-tags", "")}

def _rows(kind):
    tv.refresh()
    if kind in _FOLDER:
        return list(_svg_rows(kind))
    if kind == "object":
        return [{"kind": "object", "name": n, "about": f"states: {', '.join(d['states'])}" + ("; হাতে তোলা যায়" if d.get("pickable") else "") + ("; হাতিয়ার" if d.get("tool") else ""), "tags": ""}
                for n, d in tv.TYPES.items()]
    if kind == "action":
        rows = [{"kind": "action", "name": n, "about": d[0], "tags": "core"} for n, d in CORE.items()]
        for n, r in {**tv.RECIPES, **tv.SEQUENCES}.items():
            if n not in CORE:
                rows.append({"kind": "action", "name": n, "about": r.get("about", ""), "tags": " ".join(r.get("tags") or [])})
        return rows
    if kind == "effect":
        return [{"kind": "effect", "name": n, "about": e.get("about", ""), "tags": " ".join(e.get("tags") or [])} for n, e in tv.FX_LIBRARY.items()]
    raise ValueError(f"kind হবে {KINDS}")

def search(query="", kind=None, limit=20):
    want, hits = _words(query), []
    for k in ([kind] if kind else KINDS):
        for row in _rows(k):
            score = 3 * len(want & _words(row["name"])) + len(want & _words(row["about"] + " " + row["tags"]))
            if score or not want:
                hits.append((-score, row["kind"], row["name"], row))
    rows = [h[3] for h in sorted(hits, key=lambda h: h[:3])]
    return {"total": len(rows), "results": rows[:limit]}

def character(name):
    """চরিত্র বা প্রাণীর SVG থেকে: রিগ, কোন দিক আছে, নিজের অংশ, anchor, নিজস্ব action/effect"""
    import svg_puppet
    path = registry.files("characters").get(name) or registry.files("animal").get(name)
    if not path:
        raise ValueError(f"'{name}' নামে চরিত্র বা প্রাণী নেই; search দিয়ে নাম খুঁজুন")
    root = ET.parse(path).getroot()
    ids = [str(n.get("id", "")) for n in root.iter()]
    rig = root.get("data-rig", "human")
    if rig == "human":
        views = [v for v in ("front", "side", "back", "top", "bottom") if f"view_{v}" in ids]
        parts = sorted({i.split("_", 1)[1] for i in ids if re.match(r"(front|side|back)_", i) and "_anchor_" not in i})
        anchors = sorted({i.split("_anchor_")[1] for i in ids if "_anchor_" in i})
    else:
        views, parts = ["side"], sorted(n.get("id") for n in root.iter() if n.get("data-pivot") and n.get("id"))
        anchors = sorted(i[7:] for i in ids if i.startswith("anchor_"))
    meta = svg_puppet.metadata(root)
    return {"name": name, "rig": rig, "voice": root.get("data-voice"), "height": float(root.get("data-height", 1)), "views": views,
            "parts": parts, "anchors": ["head", "mouth", "chest", "center", "hand_l", "hand_r"] + anchors,
            "actions": sorted(meta.get("actions") or {}), "effects": sorted(meta.get("effects") or {})}

def scene(name):
    path = registry.files("scenes").get(name)
    if not path:
        raise ValueError(f"'{name}' নামে পরিবেশ নেই")
    a = _root_attrs(path)
    root = ET.parse(path).getroot()
    react = sorted({w for n in root for w in str(n.get("data-react", "")).split()})
    return {"name": name, "tags": a.get("data-tags", ""), "ground": float(a.get("data-ground", .84)), "person": float(a.get("data-person", .38)), "reacts": react}

def get(kind, name):
    if kind in ("character", "animal"):
        return character(name)
    if kind == "scene":
        return scene(name)
    tv.refresh()
    if kind == "action":
        if name in CORE:
            d = CORE[name]
            return {"name": name, "about": d[0], "required": d[1], "optional": d[2]}
        r = tv.RECIPES.get(name) or tv.SEQUENCES.get(name)
        if r:
            return r
    if kind == "effect" and name in tv.FX_LIBRARY:
        return tv.FX_LIBRARY[name]
    if kind == "object" and name in tv.TYPES:
        return {"name": name, **{k: v for k, v in tv.TYPES[name].items() if k != "svg"}}
    if kind == "prop":
        for row in _svg_rows("prop"):
            if row["name"] == name:
                return {**row, **{k: v for k, v in _root_attrs(registry.files("props")[name]).items() if k.startswith("data-")}}
    raise ValueError(f"{kind} '{name}' পাওয়া যায়নি")
