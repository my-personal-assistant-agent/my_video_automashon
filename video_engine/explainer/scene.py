"""LLM-এর দেওয়া দৃশ্য-নকশাকে নিরাপদ spec-এ আনা। ভুল মান এলে ভিডিও বাতিল হয় না, কাছের ঠিক মান বসে।"""
import unicodedata

# layout: (সর্বনিম্ন, সর্বোচ্চ item, কখন ব্যবহার)
LAYOUTS = {
    "hero": (1, 4, "one big idea or the hook; extra items orbit it"),
    "flow": (2, 4, "steps of a process, top to bottom with arrows"),
    "compare": (2, 2, "two things side by side (optional note)"),
    "list": (2, 5, "several examples or tips appearing one by one"),
    "stat": (1, 1, "one number that matters: value, prefix, suffix"),
    "bars": (2, 4, "compare amounts: each item has a value"),
    "cycle": (3, 5, "something that repeats in a loop"),
    "hub": (3, 6, "first item is the centre, the rest connect to it"),
    "transfer": (2, 3, "sender, receiver, optional third item = the thing travelling between them"),
    "stack": (2, 5, "layers built on top of each other, first is the bottom"),
    "timeline": (2, 5, "events in order"),
    "crowd": (1, 1, "many of something: value = how many icons (6-48)"),
}
ENTERS = ("pop", "slide", "rise", "drop", "zoom", "flip", "roll")
MOTIONS = ("float", "pulse", "shake", "spin", "swing", "bounce", "none")
THEMES = ("indigo", "teal", "plum", "ocean", "forest", "slate")

def _short(value, limit):
    words = " ".join(str(value or "").split())
    if len(words) <= limit:
        return words
    return words[:limit].rsplit(" ", 1)[0]

def _icon(value):
    """একটাই ইমোজি; লেখা এলে সাধারণ চিহ্ন"""
    s = str(value or "").strip().split(" ")[0]
    if not s or not any(unicodedata.category(c) == "So" for c in s):
        return "💡"
    return s[:8]

def _number(value):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n < 1e12 else None

def clean(raw, index):
    raw = raw if isinstance(raw, dict) else {}
    items = []
    for o in raw.get("items") if isinstance(raw.get("items"), list) else []:
        if isinstance(o, dict):
            items.append({"icon": _icon(o.get("icon")), "label": _short(o.get("label"), 28), "value": _number(o.get("value")),
                          "prefix": _short(o.get("prefix"), 4), "suffix": _short(o.get("suffix"), 8), "note": _short(o.get("note"), 40)})
    layout = raw.get("layout") if raw.get("layout") in LAYOUTS else "list"
    if layout in ("stat", "bars") and (not items or any(o["value"] is None for o in items[:LAYOUTS[layout][1]])):
        layout = "list"                                   # সংখ্যা ছাড়া চার্ট বানানো হয় না (আন্দাজে সংখ্যা নয়)
    if len(items) < LAYOUTS[layout][0]:
        layout = "hero"
    items = items[:LAYOUTS[layout][1]] or [{"icon": "💡", "label": "", "value": None, "prefix": "", "suffix": "", "note": ""}]
    for o in items:
        o["value"] = o["value"] or 0
    pick = lambda key, choices, shift: raw.get(key) if raw.get(key) in choices else choices[(index + shift) % len(choices)]
    return {"layout": layout, "items": items, "headline": _short(raw.get("headline"), 42), "theme": pick("theme", THEMES, 0),
            "action": " ".join(str(raw.get("action") or "").split())[:600], "enter": pick("enter", ENTERS, 0), "motion": pick("motion", MOTIONS, 0), "zoom": "out" if index % 2 else "in"}

def clean_all(raws):
    """পরপর একই layout+enter দেখতে একঘেয়ে, তাই enter বদলে দেওয়া; থিম পুরো ভিডিওতে একটাই"""
    out = [clean(r, i) for i, r in enumerate(raws)]
    for i, spec in enumerate(out):
        spec["theme"] = out[0]["theme"]
        if i and (spec["layout"], spec["enter"]) == (out[i - 1]["layout"], out[i - 1]["enter"]):
            spec["enter"] = ENTERS[(ENTERS.index(spec["enter"]) + 1) % len(ENTERS)]
    return out
