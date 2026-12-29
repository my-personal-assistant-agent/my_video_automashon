"""Universal action/effect (assets/actions, assets/effects) ও চরিত্রের built-in (SVG-র ভেতরে) পড়া ও যাচাই।
সব শুধু ডেটা; কোনো কোড চালানো হয় না।

Effect:   {"name", "about", "duration": 2, "anchor": "chest", "layers": [{"kind": glow|aura|emit|smoke|light, "color": "#3aa0ff", ...}]}
Action:   রেসিপি ({"name","roles","steps"}) অথবা ছোট কাজ জুড়ে বড় কাজ ({"name","sequence":[{type,target,...}]})"""
import re, json
from behaviors import registry
from animation import recipes as rc

LAYERS = ("glow", "aura", "emit", "smoke", "light")
LIMITS = {"size": (.005, 1.5), "speed": (0, 3), "gravity": (-3, 3), "count": (1, 60), "life": (.1, 4), "alpha": (.02, 1)}
NAME = re.compile(r"^[a-z0-9_]{1,40}$")

def check_effect(e):
    if not isinstance(e, dict) or not NAME.match(str(e.get("name", ""))):
        return ["name দরকার (a-z, 0-9, _)"]
    layers = e.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= 6:
        return ["layers: ১ থেকে ৬টি"]
    errors = []
    d = e.get("duration", 2)
    if not isinstance(d, (int, float)) or not 0 < d <= 6:
        errors.append("duration: ০-৬ সেকেন্ড")
    for layer in layers:
        if not isinstance(layer, dict) or layer.get("kind") not in LAYERS:
            errors.append(f"layer kind হবে {LAYERS}")
            continue
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(layer.get("color", "#ffffff"))):
            errors.append("color হবে #rrggbb")
        for key, (lo, hi) in LIMITS.items():
            v = layer.get(key)
            if v is not None and not (isinstance(v, (int, float)) and lo <= v <= hi):
                errors.append(f"{key}: {lo} থেকে {hi}")
    return errors

def check_sequence(a):
    if not isinstance(a, dict) or not NAME.match(str(a.get("name", ""))):
        return ["name দরকার (a-z, 0-9, _)"]
    seq = a.get("sequence")
    if not isinstance(seq, list) or not 1 <= len(seq) <= 10 or not all(isinstance(s, dict) and isinstance(s.get("type"), str) for s in seq):
        return ["sequence: ১-১০টি {type, target} ধাপ"]
    return []

def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print("JSON পড়া যায়নি:", path, str(e)[:80])

def effects():
    out = {}
    for stem, path in registry.files("effects").items():
        e = _read(path)
        errors = check_effect(e) if e else ["খালি"]
        if errors:
            print("effect বাদ:", stem, errors[:3])
        else:
            out[e["name"]] = e
    return out

def actions(types):
    """(রেসিপি, sequence) — HF থেকে"""
    recipes, sequences = {}, {}
    for stem, path in registry.files("actions").items():
        a = _read(path)
        if a is None:
            continue
        is_seq = isinstance(a, dict) and "sequence" in a
        errors = check_sequence(a) if is_seq else rc.validate(a, types)
        if errors:
            print("action বাদ:", stem, errors[:3])
        else:
            (sequences if is_seq else recipes)[a["name"]] = a
    return recipes, sequences

def builtin(meta, types, parts, anchors):
    """চরিত্রের SVG-র <metadata id="behaviors"> → {"actions": {}, "effects": {}}; ভুলগুলো বাদ ও জানানো"""
    out = {"actions": {}, "effects": {}}
    if not isinstance(meta, dict):
        return out
    for name, e in (meta.get("effects") or {}).items():
        e = {**e, "name": name} if isinstance(e, dict) else e
        errors = check_effect(e)
        if errors:
            print("built-in effect বাদ:", name, errors[:3])
        else:
            out["effects"][name] = e
    for name, a in (meta.get("actions") or {}).items():
        if not isinstance(a, dict):
            continue
        a = {**a, "name": name}
        if "sequence" in a:
            errors = check_sequence(a)
        else:
            a.setdefault("roles", {"actor": "any"})
            errors = rc.validate(a, types, parts=parts, anchors=anchors)
        if errors:
            print("built-in action বাদ:", name, errors[:3])
        else:
            out["actions"][name] = a
    return out
