"""রেসিপি (শুধু ডেটা, কোনো কোড নয়) পড়া, যাচাই ও মৌলিক ধাপে ভাঙা।

animation/recipes/<নাম>.json: {name, about, roles: {actor, tool?, target?}, params: {times}, steps: [...]}
ধাপ: move(part, to|by, time) attach(part, to) detach(part) pose(angles, time) face(face, time)
     link(from, to) particles(type, at) light(at, flicker) trail(at, keep) smoke(at) color_shift(at, color)
     show(part) hide(part) rotate(part, angle) scale(part, size) shift(part, by) view(view) effect(name, at)
     together: [...]  |  repeat(times, steps)
actor.<অংশ> বা actor.<anchor>: চরিত্রের নিজের অংশ (built-in action-এ)। roles.actor "any" হলে যেকোনো চরিত্র।"""
import os, json, glob

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recipes")
EFFECTS = ("particles", "light", "trail", "smoke", "color_shift", "effect")
PART_STEPS = ("show", "hide", "rotate", "scale", "shift")
TIMED = ("move", "pose", "view") + PART_STEPS          # এগুলো ঘড়ি এগিয়ে দেয়
VIEWS = ("front", "side", "back", "top", "bottom")
STEPS = ("move", "attach", "detach", "pose", "face", "link", "repeat", "view") + PART_STEPS + EFFECTS
FACES = ("eyes_open", "eyes_closed", "eyes_angry", "eyes_shock", "mouth_closed", "mouth_a", "mouth_o", "mouth_e")
PARTICLES = ("spark", "water", "crumb", "dust")
ANGLES = ("torso", "head", "neck", "tail", "uarm_l", "farm_l", "uarm_r", "farm_r", "thigh_l", "thigh_r", "shin_l", "shin_r")
ACTOR_POINTS = {"human": ("hand", "hand_l", "hand_r", "hand2", "mouth", "head", "chest", "center", "hem", "root"),
                "quadruped": ("mouth", "head", "center", "root"), "bird": ("mouth", "head", "center", "root"),
                "any": ("hand", "hand_l", "hand_r", "hand2", "mouth", "head", "chest", "center", "root")}
TARGET_POINTS = ("hem", "mouth", "head", "hand_l", "hand_r", "root")        # target একজন চরিত্র হলে

def load(folder=FOLDER, types=None):
    """অনুমোদিত রেসিপি (pending/ নয়)। ভাঙা ফাইল বাদ যায়, রান থামে না"""
    types = types or _types()
    out = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                r = json.load(f)
            errors = validate(r, types)
        except (OSError, ValueError) as e:
            errors = [str(e)]
        if errors:
            print("রেসিপি বাদ:", os.path.basename(path), errors[:3])
        else:
            out[r["name"]] = r
    return out

def _types():
    with open(os.path.join(os.path.dirname(FOLDER), "..", "interaction", "interaction_points.json"), encoding="utf-8") as f:
        return json.load(f)

_HUMAN = tuple(f"{n}_{d}" for n in ("uarm", "farm", "hand", "thigh", "shin", "foot") for d in "lr") + ("head", "torso", "skirt")
_QUAD = ("body", "neck", "head", "tail", "leg_fl", "leg_fr", "leg_bl", "leg_br")
_BIRD = ("body", "head", "tail", "leg_l", "leg_r", "wing_l", "wing_r")
RIG_PARTS = {"human": _HUMAN, "quadruped": _QUAD, "bird": _BIRD, "any": _HUMAN + _QUAD + _BIRD}

def validate(r, types, parts=None, anchors=None):
    """parts/anchors: built-in action হলে ওই চরিত্রের নিজের অংশ ও anchor-এর নাম"""
    if not isinstance(r, dict) or not str(r.get("name", "")).replace("_", "").isalnum():
        return ["name দরকার (a-z, _)"]
    roles, errors = r.get("roles") or {}, []
    actor = roles.get("actor")
    if actor not in ACTOR_POINTS:
        return ["roles.actor হবে human, quadruped, bird বা any"]
    tool, target = roles.get("tool"), roles.get("target")
    if tool and not (tool in types and types[tool].get("tool")):
        errors.append(f"অজানা হাতিয়ার {tool}")
    if target and target != "cloth" and target not in types:
        errors.append(f"অজানা target {target}")

    def point(ref, part_step=False):
        role, _, name = str(ref).partition(".")
        if role == "actor":
            if part_step and name in RIG_PARTS[actor]:           # দেখানো/ঘোরানো/সরানোয় রিগের নিজস্ব অংশ (neck, body...)
                return True
            return name in ACTOR_POINTS[actor] or name in (anchors or ()) or name in (parts or ())
        if role == "tool":
            return bool(tool) and name in types.get(tool, {}).get("points", {})
        if role == "target" and target:
            return name in (TARGET_POINTS if target == "cloth" else types.get(target, {}).get("points", {}))
        return False

    def walk(steps, depth=0):
        if not isinstance(steps, list) or not steps or depth > 3:
            errors.append("steps তালিকা ভুল বা খুব গভীর")
            return
        for s in steps:
            if not isinstance(s, dict):
                errors.append("ধাপ অবজেক্ট হওয়ার কথা"); continue
            if "together" in s:
                walk(s["together"], depth + 1); continue
            do = s.get("do")
            if do not in STEPS:
                errors.append(f"অজানা do: {do} — ধাপ: {str(s)[:150]}"); continue
            t = s.get("time")
            if t is not None and not (isinstance(t, (int, float)) and 0 < t <= 6):
                errors.append(f"{do}: সময় ০-৬ সেকেন্ডের হতে হবে")
            for key in ("part", "to", "at", "from"):
                if key in s and not point(s[key], key == "part" and do in PART_STEPS):
                    errors.append(f"{do}: অঙ্গ/বিন্দু নেই '{s[key]}'")
            if do == "repeat":
                walk(s.get("steps"), depth + 1)
            elif do == "move":
                by = s.get("by")
                ok = isinstance(by, list) and len(by) == 2 and all(isinstance(v, (int, float)) and abs(v) <= .5 for v in by)
                if not s.get("part") or not t or not (s.get("to") or ok):
                    errors.append("move: part, time এবং to অথবা by চাই")
            elif do in ("attach", "link") and not (s.get("to") and (s.get("part") or s.get("from"))):
                errors.append(f"{do}: দুই প্রান্ত চাই")
            elif do == "pose":
                a = s.get("angles")
                if not isinstance(a, dict) or any(k not in ANGLES or not isinstance(v, (int, float)) or abs(v) > 2.5 for k, v in a.items()):
                    errors.append(f"pose: angles ভুল — {str(a)[:120]} (জোড়া: {', '.join(ANGLES)}; মান -2.5..2.5)")
            elif do in PART_STEPS:
                role, _, name = str(s.get("part")).partition(".")
                if role != "actor" or not name:
                    errors.append(f"{do}: part হবে actor.<অংশ>")
                elif do == "rotate" and not (isinstance(s.get("angle"), (int, float)) and abs(s["angle"]) <= 13):
                    errors.append("rotate: angle (রেডিয়ান) চাই")
                elif do == "scale" and not (isinstance(s.get("size"), (int, float)) and 0 <= s["size"] <= 4):
                    errors.append("scale: size ০-৪")
                elif do == "shift" and not (isinstance(s.get("by"), list) and len(s["by"]) == 2 and all(isinstance(v, (int, float)) and abs(v) <= 1 for v in s["by"])):
                    errors.append("shift: by [x, y]")
            elif do == "view" and s.get("view") not in VIEWS:
                errors.append(f"view: হবে {VIEWS}")
            elif do == "effect" and not (isinstance(s.get("name"), str) and s.get("at")):
                errors.append("effect: name ও at চাই")
            elif do == "face" and s.get("face") not in FACES:
                errors.append(f"face: অজানা {s.get('face')} — ধাপ: {str(s)[:150]}")
            elif do in EFFECTS and not s.get("at"):
                errors.append(f"{do}: at চাই")
            if do == "particles" and s.get("type") not in PARTICLES:
                errors.append(f"particles: type হবে {PARTICLES}")
    walk(r.get("steps"))
    return errors

def times_of(recipe, value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = int((recipe.get("params") or {}).get("times", 1))
    return max(1, min(n, 5))

def flatten(recipe, times):
    """together ও repeat খুলে সময়সহ সমতল তালিকা: ([(t0, t1, ধাপ)], মোট সময়)"""
    out = []
    def run(steps, clock):
        for s in steps:
            if "together" in s:
                end = max([clock] + [run([x], clock) for x in s["together"] if x.get("do") not in EFFECTS])
                end = max([end] + [clock + x.get("time", 0) for x in s["together"]])
                for x in s["together"]:
                    if x.get("do") in EFFECTS:
                        out.append((clock, clock + x.get("time", end - clock or .5), x))
                clock = end
            elif s["do"] == "repeat":
                n = times if s.get("times") in (None, "$times") else max(1, min(int(s["times"]), 5))
                for _ in range(n):
                    clock = run(s["steps"], clock)
            else:
                d = s.get("time", .5 if s["do"] in EFFECTS else 0)
                out.append((clock, clock + d, s))
                clock += d if s["do"] in TIMED or s["do"] in EFFECTS else 0
        return clock
    total = run(recipe["steps"], 0.0)
    return out, total
