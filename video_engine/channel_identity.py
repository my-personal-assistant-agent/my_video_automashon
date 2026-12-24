"""Persistent channel identity and recurring cast lock for v18."""
import os, json, re, hashlib

BASE = os.path.dirname(os.path.abspath(__file__))
CAST_PATH = os.path.join(BASE, "channel_cast.json")

CHANNEL_BIBLE = {
    "version": 18,
    "format": "toon3d",
    "visual_style": "polished stylized 3D cartoon, expressive Bangladeshi characters, detailed colorful South Asian street and shop environments, cinematic soft lighting, clean vertical 9:16 composition",
    "palette": ["warm golden yellow", "teal", "brick red", "leaf green", "sky blue", "warm cream"],
    "world": "recognizable everyday Bangladesh: bazaar, tea stall, village road, shop, home, school and neighborhood",
    "story_style": "fast, clear, emotionally expressive Bangla storytelling; immediate hook, escalating complication, satisfying twist; natural conversational dialogue",
    "camera_rules": "wide establishing opening; alternate wide, medium, close, profile and low angles; avoid repeating the same angle in consecutive scenes; purposeful camera motion",
    "caption_rules": "short readable Bangla captions, high contrast, no more than 9 words per caption",
    "continuity": "Recurring characters retain the same name, face design, clothing colors and voice across episodes. Story-specific guest characters are allowed."
}


def _slug(value):
    s = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    return s[:32] or "character"


def _stable_seed(name):
    return int(hashlib.sha256(name.encode("utf-8")).hexdigest()[:8], 16)


def _read_cast():
    try:
        with open(CAST_PATH, encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def apply(plan):
    """Lock channel-wide format/style while preserving story-specific content."""
    if not isinstance(plan, dict):
        return plan
    # This channel's approved reference is 3D cartoon storytelling.
    if not plan.get("natok"):
        plan["format"] = "toon3d"
    plan["channel_identity"] = CHANNEL_BIBLE
    plan["style_bible"] = CHANNEL_BIBLE["visual_style"] + "; " + CHANNEL_BIBLE["palette"].__str__()
    plan["music_intensity"] = "soft"

    if plan.get("format") == "toon3d":
        world = plan.setdefault("world", {})
        if not isinstance(world, dict):
            world = {}; plan["world"] = world
        world.setdefault("set", "street")
        world.setdefault("time", "day")

    cast = _read_cast()
    used = set()
    id_map = {}
    for c in plan.get("characters", []):
        original_id = c.get("id")
        name = str(c.get("name") or c.get("id") or "Character").strip()
        key = name.casefold()
        old = cast.get(key)
        if old:
            c["look"] = old.get("look", c.get("look", ""))
            c["voice"] = old.get("voice", c.get("voice", "male"))
            c["id"] = old.get("id", c.get("id", _slug(name)))
            c["design_seed"] = old.get("design_seed", _stable_seed(key))
        else:
            c["id"] = _slug(c.get("id") or name)
            c["design_seed"] = _stable_seed(key)
            cast[key] = {"name": name, "id": c["id"], "look": c.get("look", ""),
                         "voice": c.get("voice", "male"), "design_seed": c["design_seed"]}
        # Avoid duplicate IDs in one cast without changing a known registry identity.
        if c["id"] in used:
            c["id"] = _slug(name) + "_" + str(len(used) + 1)
        used.add(c["id"])
        if original_id:
            id_map[str(original_id)] = c["id"]

    # Rewrite scene references when a recurring character ID is restored.
    for sc in plan.get("scenes", []):
        if sc.get("speaker") in id_map:
            sc["speaker"] = id_map[sc["speaker"]]
        if isinstance(sc.get("shot"), list):
            sc["shot"] = [id_map.get(x, x) for x in sc["shot"]]

    # Preserve continuity for later episodes; only append newly encountered characters.
    try:
        tmp = CAST_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cast, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CAST_PATH)
    except OSError as e:
        print("চরিত্রের ধারাবাহিকতা সংরক্ষণ হয়নি:", type(e).__name__)

    scenes = plan.get("scenes") or []
    angles = ("wide", "medium", "close", "profile", "low", "medium", "close")
    cameras = ("zoom_in", "pan_left", "zoom_out", "pan_right", "zoom_in", "tilt_up")
    for i, sc in enumerate(scenes):
        if plan.get("format") == "toon3d":
            if not sc.get("angle") or (i and sc.get("angle") == scenes[i-1].get("angle")):
                sc["angle"] = angles[i % len(angles)]
            if not sc.get("camera"):
                sc["camera"] = cameras[i % len(cameras)]
            sc.setdefault("gesture", "talk")
            sc.setdefault("action", "character reacts naturally while speaking")
            sc.setdefault("visual", "Bangladeshi neighborhood street or shop, expressive 3D cartoon scene")
    return plan
