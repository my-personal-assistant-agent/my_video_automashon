"""এজেন্টের Remotion মোশন: কী কী বেছে নিতে পারে, উত্তর যাচাই, আর উত্তর না পেলে আবেগ অনুযায়ী সাধারণ মান।
এজেন্ট কোড লেখে না — শুধু এই তথ্য (JSON) দেয়, আঁকে remotion/src/-এর React কম্পোনেন্ট।"""
import re

CAPTIONS = ("karaoke", "pop", "box", "typewriter")
ENTERS = ("none", "fade", "wipe", "slide", "zoom", "iris", "flash")
CAMERAS = ("none", "punch", "shake", "drift")
GRADES = ("none", "warm", "cold", "noir", "dream")
PARTICLES = ("none", "confetti", "fireflies", "leaves", "snow")
LAYERS = ("text", "emoji", "circle", "ring", "rect", "burst")
EASES = ("spring", "smooth", "linear")

GUIDE = (f"Also direct the Remotion motion design of each line as \"motion\": {{\"caption\": one of {CAPTIONS}, \"enter\": one of {ENTERS}, "
         f"\"camera\": one of {CAMERAS}, \"grade\": one of {GRADES}, \"particles\": one of {PARTICLES}, "
         "\"title\": short Bengali on-screen title or null (only for a new place, time jump or big moment), "
         f"\"layers\": up to 4 custom animated graphics, each {{\"type\": one of {LAYERS}, \"text\": for text/emoji, \"color\": \"#rrggbb\", "
         "\"size\": fraction of frame width 0.02-0.4, \"at\": start seconds, \"dur\": seconds, "
         f"\"ease\": one of {EASES}, \"from\": {{\"x\",\"y\": 0-1 of frame, \"scale\", \"rotate\": degrees, \"opacity\"}}, \"to\": same keys}}}}. "
         "Vary the choices to fit the drama's mood; keep faces (middle of frame) and captions (bottom quarter) clear.")

def _num(v, low, high, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return min(max(v, low), high) if v == v else default

def _pick(v, options, default):
    return v if v in options else default

def default(emotion, i):
    """LLM ছাড়া: তবু ভিডিওতে বৈচিত্র্য থাকে"""
    look = {"joy": ("pop", "punch", "warm", "none"), "laugh": ("pop", "punch", "warm", "none"), "excited": ("box", "punch", "none", "confetti"),
            "sad": ("typewriter", "drift", "cold", "none"), "tender": ("karaoke", "drift", "dream", "fireflies"),
            "fear": ("box", "shake", "cold", "none"), "panic": ("box", "shake", "cold", "none"), "shock": ("pop", "shake", "none", "none"),
            "anger": ("box", "shake", "warm", "none")}.get(emotion, (CAPTIONS[i % 2 * 2], "none", "none", "none"))
    return {"caption": look[0], "enter": ENTERS[1 + i % 5] if i else "fade", "camera": look[1], "grade": look[2],
            "particles": look[3], "title": None, "layers": []}

def clean(raw, emotion, i):
    """LLM-এর উত্তর → নিরাপদ, সীমার ভেতরের মান"""
    base = default(emotion, i)
    if not isinstance(raw, dict):
        return base
    out = {"caption": _pick(raw.get("caption"), CAPTIONS, base["caption"]), "enter": _pick(raw.get("enter"), ENTERS, base["enter"]),
           "camera": _pick(raw.get("camera"), CAMERAS, base["camera"]), "grade": _pick(raw.get("grade"), GRADES, base["grade"]),
           "particles": _pick(raw.get("particles"), PARTICLES, base["particles"]),
           "title": str(raw["title"]).strip()[:40] or None if isinstance(raw.get("title"), str) else None, "layers": []}
    layers = raw.get("layers") if isinstance(raw.get("layers"), list) else []
    for L in layers[:4]:
        if not isinstance(L, dict) or L.get("type") not in LAYERS:
            continue
        text = str(L.get("text") or "")[:30]
        if L["type"] in ("text", "emoji") and not text:
            continue
        def pose(p, fallback):
            p = p if isinstance(p, dict) else {}
            return {k: _num(p.get(k), lo, hi, fallback[k]) for k, lo, hi in
                    (("x", -.2, 1.2), ("y", -.2, 1.2), ("scale", 0, 4), ("rotate", -1080, 1080), ("opacity", 0, 1))}
        start = pose(L.get("from"), {"x": .5, "y": .25, "scale": 1, "rotate": 0, "opacity": 1})
        color = str(L.get("color") or "")
        out["layers"].append({"type": L["type"], "text": text, "color": color if re.fullmatch("#[0-9a-fA-F]{6}", color) else "#ffd60a",
                              "size": _num(L.get("size"), .02, .4, .08), "at": _num(L.get("at"), 0, 30, 0), "dur": _num(L.get("dur"), .2, 30, 2),
                              "ease": _pick(L.get("ease"), EASES, "smooth"), "from": start, "to": pose(L.get("to"), start)})
    return out
