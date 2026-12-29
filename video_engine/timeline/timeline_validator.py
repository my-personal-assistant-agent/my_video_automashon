"""দৃশ্যের action তালিকা যাচাই ও সময়-সারণি (timeline) বানানো। ভুল থাকলে render শুরুর আগেই ধরা পড়ে।
LLM ছাড়া; একই ইনপুটে একই ফল। দৃশ্য থেকে দৃশ্যে অবস্থান, দরজার অবস্থা, হাতের বস্তু বহন হয় (continuity)।
"""
import os, json, copy
from animation import recipes as rc
from behaviors import library, registry, scheduler

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _load(path):
    with open(os.path.join(BASE, *path.split("/")), encoding="utf-8") as f:
        return json.load(f)

ACTIONS = _load("animation/action_library.json")
POSES = _load("animation/pose_library.json")
TYPES = _load("interaction/interaction_points.json")
RULES = _load("interaction/interaction_rules.json")
PRESETS = _load("camera/shot_presets.json")
WORLD = _load("world/walkable_areas.json")
SCHEMA = _load("timeline/scene_schema.json")
RECIPES = rc.load(types=TYPES)                      # রেপোর মূল রেসিপি; HF-এর একই নাম হলে সেটা আগে
SEQUENCES, FX_LIBRARY = {}, {}
_loaded = []

def refresh(force=False):
    """HF assets/ থেকে action, effect ও তোলা-যায় প্রপ যোগ (প্রতি রানে একবার)"""
    if _loaded and not force:
        return
    _loaded[:] = [True]
    for name, spec in pickable_props().items():
        TYPES.setdefault(name, spec)
        for rule in RULES.values():                         # কাপ তোলা গেলে নতুন প্রপটাও
            if "cup" in rule.get("types", []) and name not in rule["types"]:
                rule["types"].append(name)
    enum = SCHEMA["properties"]["objects"]["items"]["properties"]["type"]["enum"]
    enum.extend(n for n in TYPES if n not in enum)
    found, sequences = library.actions(TYPES)
    RECIPES.update(found)
    SEQUENCES.clear(); SEQUENCES.update(sequences)
    FX_LIBRARY.clear(); FX_LIBRARY.update(library.effects())

def pickable_props():
    """assets/props/<নাম>.svg-এ data-pickable="1" data-grip="x,y" data-size="উচ্চতা(চরিত্রের ভাগ)" → হাতে তোলা যায়"""
    import xml.etree.ElementTree as ET
    out = {}
    for name, path in registry.files("props").items():
        try:
            root = ET.parse(path).getroot()
            if root.get("data-pickable") != "1":
                continue
            _, _, w, h = [float(v) for v in root.get("viewBox").split()]
            tall = min(max(float(root.get("data-size", .1)), .02), .6)
            gx, gy = [float(v) for v in root.get("data-grip", f"{w / 2},{h / 2}").replace(",", " ").split()]
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if len(text) > 100_000 or "<script" in text:
                continue
            out[name] = {"size": [round(tall * w / h, 4), tall], "states": ["on_table", "held", "placed"], "default": "on_table",
                         "pickable": True, "points": {"grip": [round((gx - w / 2) / h * tall, 4), round((gy - h) / h * tall, 4)]}, "svg": text}
        except Exception as e:
            print("প্রপ পড়া যায়নি:", name, str(e)[:80])
    return out

def find_recipe(name, who=None, actors=None):
    own = ((actors or {}).get(who) or {}).get("builtin") or {}
    return (own.get("actions") or {}).get(name) or RECIPES.get(name)
PLACE_U = {"door": {"left": .22, "center": .34, "right": .48}, "chair": {"left": .2, "center": .5, "right": .8},
           "table": {"left": .24, "center": .42, "right": .72},
           "plant": {"left": .12, "center": .5, "right": .86},
           "water": {"left": .6, "center": .68, "right": .8}, "joint": {"left": .26, "center": .6, "right": .74}}

def check_schema(value, schema=SCHEMA, at="scene"):
    """JSON Schema-র যে অংশ আমরা ব্যবহার করি: type, required, properties, items, enum, minimum"""
    kinds = {"object": dict, "array": list, "string": str, "number": (int, float)}
    if not isinstance(value, kinds[schema["type"]]) or isinstance(value, bool):
        return [f"{at}: {schema['type']} হওয়ার কথা"]
    errors = [f"{at}: '{k}' নেই" for k in schema.get("required", []) if k not in value]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{at}: অজানা মান {value!r}")
    if "minimum" in schema and value < schema["minimum"]:
        errors.append(f"{at}: {value} খুব ছোট/ঋণাত্মক")
    for k, sub in schema.get("properties", {}).items():
        if isinstance(value, dict) and value.get(k) is not None:
            errors += check_schema(value[k], sub, f"{at}.{k}")
    if "items" in schema and isinstance(value, list):
        for i, item in enumerate(value):
            errors += check_schema(item, schema["items"], f"{at}[{i}]")
    return errors

def clean_objects(rows):
    """LLM কখনো place: "room"/"middle"/"back-left" লেখে। এর জন্য পুরো ভিডিও বাতিল না করে কোডেই ঠিক মানে বসানো হয়"""
    if not isinstance(rows, list):
        return rows
    rows = [dict(o) if isinstance(o, dict) else o for o in rows]
    good = ("left", "center", "right")
    taken, loose, tables = set(), [], []
    for o in rows:
        if not isinstance(o, dict):
            continue
        kind = o.get("type") if isinstance(o.get("type"), str) else None
        if "state" in o and not isinstance(o["state"], str):
            del o["state"]
        if "on" in o and not isinstance(o["on"], str):
            del o["on"]
        if kind == "table":
            tables.append(o.get("id"))
        if kind not in TYPES or TYPES[kind].get("pickable") or TYPES[kind].get("tool"):
            o.pop("place", None)                       # হাতে তোলার জিনিস টেবিলের ওপর বসে, place লাগে না
            continue
        word = str(o.get("place") or "").lower()
        side = next((g for g in ("left", "right") if g in word), None)
        side = side or ("center" if "cent" in word or "middle" in word else None)
        if side:
            o["place"] = side
            taken.add(side)
        else:
            loose.append(o)
    for o in loose:                                    # অজানা জায়গা: যেটা এখনো খালি
        order = ("left", "center", "right") if o["type"] == "door" else ("right", "left", "center") if o["type"] == "plant" else good
        o["place"] = next((g for g in order if g not in taken), order[0])
        taken.add(o["place"])
    for o in rows:                                     # টেবিল একটাই থাকলে ভুল "on" সেটাতেই
        if isinstance(o, dict) and o.get("type") in TYPES and TYPES[o["type"]].get("pickable") and len(tables) == 1 and o.get("on") != tables[0]:
            o["on"] = tables[0]
    return rows

def recipe_objects(actions, objects):
    """রেসিপির দরকারি জিনিস পরিকল্পনায় না থাকলে নিজে যোগ করা (এজন্য ভিডিও আটকায় না)"""
    objects = [dict(o) if isinstance(o, dict) else o for o in objects] if isinstance(objects, list) else objects
    if not isinstance(objects, list):
        return objects
    have = lambda kind: any(isinstance(o, dict) and o.get("type") == kind for o in objects)
    for act in actions if isinstance(actions, list) else []:
        r = (act.get("_recipe") or RECIPES.get(act.get("type"))) if isinstance(act, dict) else None
        for role in ("tool", "target"):
            kind = (r or {}).get("roles", {}).get(role)
            if not kind or kind not in TYPES or have(kind):
                continue
            if TYPES[kind].get("pickable"):
                if not have("table"):
                    objects.append({"id": "table", "type": "table", "place": "center"})
                table = next(o for o in objects if o.get("type") == "table")
                objects.append({"id": kind, "type": kind, "on": table["id"]})
            else:
                objects.append({"id": kind, "type": kind, "place": "center"})
    return objects

def location(scene):
    b = scene.get("background") or {}
    b = b if isinstance(b, dict) else {"prompt": b}
    return " ".join(str(b.get("asset") or b.get("prompt") or scene.get("visual") or "").lower().split())[:120]

def _objects(rows, ground, unit_u):
    out = {}
    for o in rows:
        d = TYPES[o["type"]]
        if d.get("pickable") or d.get("tool"):
            continue
        u = PLACE_U[o["type"]][o.get("place") or "center"]
        state = o.get("state") if o.get("state") in d["states"] else d["default"]
        side = -1 if o["type"] == "table" and u > .55 else 1          # ডান দিকের টেবিলে জিনিস বাঁ কিনারে (চরিত্র সেদিকে দাঁড়ায়)
        out[o["id"]] = {"id": o["id"], "type": o["type"], "u": u, "v": round(ground + d["depth"], 4), "state": state, "lift": 0, "side": side}
    for o in rows:                                             # হাতিয়ার: হাতে না নেওয়া পর্যন্ত অদৃশ্য
        if TYPES[o["type"]].get("tool"):
            out[o["id"]] = {"id": o["id"], "type": o["type"], "u": .5, "v": ground, "state": "stowed", "lift": 0, "side": 1}
    for o in rows:                                             # ছোট জিনিস টেবিলের ওপর
        d = TYPES[o["type"]]
        if not d.get("pickable"):
            continue
        t = out.get(o.get("on"))
        if t and t["type"] == "table":
            top = TYPES["table"]["points"]["top"]
            out[o["id"]] = {"id": o["id"], "type": o["type"], "u": round(t["u"] + top[0] * t["side"] * unit_u, 4), "side": t["side"], "v": round(t["v"] + .002, 4),
                            "state": "on_table", "lift": -top[1]}
    return out

def build(actions, objects, actors, speaker, speech, bg, angle_k=1.0, state=None, fps=30):
    """actors: [{id, x, tall}] ; bg: {w, h, ground, person} ; state: আগের দৃশ্য থেকে (একই জায়গা হলে)।
    ফল: {timeline, lead, duration, errors, state}। errors থাকলে timeline=None"""
    refresh()
    errors = check_schema({"actions": actions, "objects": []})
    info = {a["id"]: a for a in actors}
    if not errors:
        actions, errors = scheduler.expand(actions, info, ACTIONS, RECIPES, SEQUENCES, FX_LIBRARY)
    objects = clean_objects(recipe_objects(actions, objects))          # পুরোনো checkpoint-এর পরিকল্পনাতেও কাজ করে
    errors = errors or check_schema({"actions": actions, "objects": objects})
    if errors:
        return {"timeline": None, "lead": 0.0, "duration": speech, "errors": errors, "state": state}
    ground = bg["ground"]
    unit_u = bg["person"] * angle_k * bg["h"] / bg["w"]        # এক চরিত্র-উচ্চতা = কতটা u
    area = {"u": WORLD["default"]["u"], "v": [round(ground - WORLD["default"]["above"], 4), round(ground + WORLD["default"]["below"], 4)]}
    state = copy.deepcopy(state) if state else {"objects": _objects(objects, ground, unit_u), "actors": {}}
    for oid, o in _objects(objects, ground, unit_u).items():    # এই দৃশ্যে নতুন আসা জিনিস
        state["objects"].setdefault(oid, o)
    world, start_world = state["objects"], copy.deepcopy(state["objects"])
    marks, ops, expects = list(state.get("marks") or []), [], []
    recipe_start = None
    count_k = {1: 1, 2: .9, 3: .78}.get(len(actors), .78)
    live = {}
    for a in actors:
        old = state["actors"].get(a["id"])
        live[a["id"]] = {"u": a["x"], "v": ground, "sitting": False, "hidden": False, "holding": None, **(old or {}),
                         "k": count_k * a.get("tall", 1.0), "rig": a.get("rig", "human")}
    solid = [(o["u"], TYPES[o["type"]]["footprint"][0] * unit_u / 2 + .03) for o in world.values() if o["type"] in ("table", "chair")]
    for p in live.values():                                    # আসবাবের ভেতর থেকে শুরু নয়: কাছের ফাঁকা জায়গা
        if p["hidden"] or p["sitting"]:
            continue
        spots = [p["u"]] + [p["u"] + sign * k * .02 for k in range(1, 40) for sign in (1, -1)]
        p["u"] = next((round(u, 4) for u in spots if area["u"][0] <= u <= area["u"][1] and all(abs(u - c) >= h for c, h in solid)), p["u"])
    start = copy.deepcopy(live)
    out = {aid: [] for aid in live}
    events, clock, lead, cues = [], 0.0, None, []
    clamp_u = lambda u: round(min(max(u, area["u"][0]), area["u"][1]), 4)

    def stand(obj, who, typ):
        """বস্তুর পাশে যেখানে দাঁড়ালে হাত পৌঁছায়"""
        d = TYPES[obj["type"]]
        if obj["type"] == "chair":
            return [clamp_u(obj["u"]), round(obj["v"] + d["stand"][1], 4)]
        side = obj.get("side", 1)
        if d.get("pickable"):
            dx, dv = 0.0, .012
        else:
            dx, dv = (d["points"].get("handle") or d["points"].get("top"))[0] * side, d["stand"][1]
        u = obj["u"] + (dx + side * .24 * live[who]["k"]) * unit_u
        return [clamp_u(u), round(obj["v"] + dv, 4)]

    def add(who, typ, dur, **extra):
        nonlocal clock
        row = {"type": typ, "t0": round(clock, 3), "t1": round(clock + dur, 3), **{k: v for k, v in extra.items() if v is not None}}
        out[who].append(row)
        clock += dur
        return row

    def stand_at_door(obj):
        return [obj["u"], round(obj["v"] + .02, 4)]

    def go(who, to, dur=None, free=False):
        p = live[who]
        gap = .22 * unit_u                                    # দুজন একই জায়গায় দাঁড়াবে না: অন্যজন আগে সরে
        for other, q in live.items():
            if other != who and not q["hidden"] and not q["sitting"] and not free and abs(q["u"] - to[0]) < gap and abs(q["v"] - to[1]) < .03:
                side = 1 if to[0] + gap * 1.2 <= area["u"][1] else -1
                aside = [clamp_u(to[0] + side * gap * 1.2), q["v"]]
                add(other, "walk_to", .7, to=aside)
                q["u"], q["v"] = aside
        dist = abs(to[0] - p["u"]) + abs(to[1] - p["v"]) * 4
        if dist < .02:
            return
        add(who, "walk_to", dur or min(max(dist / (.45 * unit_u), .5), 2.4), to=to, free=free or None)
        p["u"], p["v"] = to

    def arm_for(who, u):
        return "l" if u < live[who]["u"] else "r"

    def recipe(n, act, who):
        """রেসিপি → t0, t1-সহ মৌলিক ধাপ"""
        nonlocal clock, recipe_start
        r, p, where = act["_recipe"], live[who], f"action[{n}] {act['type']}"
        roles, me = r["roles"], info.get(who) or {}
        uses = bool(roles.get("target") or roles.get("tool"))
        have, anchors = set(me.get("parts") or ()), me.get("anchors") or {}
        own = me.get("builtin") or {}
        if roles["actor"] not in ("any", p["rig"]):
            return errors.append(f"{where}: এটা {roles['actor']}-এর কাজ, {who} তা নয়")
        if p["hidden"] or p["sitting"] and (uses or "legs" in scheduler.claims(act, r)):
            return errors.append(f"{where}: চরিত্রকে দাঁড়ানো ও দৃশ্যে থাকতে হবে")
        pick = lambda kind, given: world.get(given) if given and world.get(given, {}).get("type") == kind else \
            next((o for o in world.values() if o["type"] == kind), None)
        tool = pick(roles["tool"], act.get("tool")) if roles.get("tool") else None
        obj = other = None
        if roles.get("target") == "cloth":
            other = str(act.get("target") or "").split(".")[0]
            if other not in live or other == who or live[other]["hidden"]:
                return errors.append(f"{where}: target '{act.get('target')}' দৃশ্যের অন্য চরিত্র হতে হবে")
        elif roles.get("target"):
            obj = pick(roles["target"], act.get("target"))
            if not obj:
                return errors.append(f"{where}: {roles['target']} দৃশ্যে নেই")
        if tool and p["holding"]:
            return errors.append(f"{where}: হাত খালি নেই")
        # কোথায় দাঁড়াবে
        if other:
            goal = live[other]
            side = 1 if p["u"] >= goal["u"] else -1
            to = [clamp_u(goal["u"] + side * (.5 if p["rig"] == "quadruped" else .35) * unit_u * goal["k"]), goal["v"]]
        elif obj and TYPES[obj["type"]].get("pickable"):
            side = obj.get("side", 1)
            to = stand(obj, who, act["type"])
        else:
            side = -1
            to = [clamp_u(obj["u"] - TYPES[obj["type"]]["stand"][0] * unit_u * p["k"]), ground] if obj else [p["u"], p["v"]]
        if uses:
            go(who, to)                                 # আসবাব ঘুরে হাঁটা
        ref_u = live[other]["u"] if other else obj["u"] if obj else p["u"] + .1
        face = 1 if ref_u >= p["u"] else -1
        arm = scheduler.arm(act) or ("l" if face < 0 or not uses else "r")
        steps, total = rc.flatten(r, rc.times_of(r, act.get("times")))
        t0, end = clock, round(clock + total, 3)
        if not act.get("_effect_only"):
            recipe_start = t0 if recipe_start is None else recipe_start

        def missing(text):                              # এই চরিত্রের সেই অঙ্গ আছে তো?
            role, _, name = str(text).partition(".")
            if role != "actor" or not have:
                return False
            name = {"hand": "hand_" + arm, "hand2": "hand_" + ("r" if arm == "l" else "l")}.get(name, name)
            if name == "root" or name in anchors or name in have:
                return False
            return not (name in ("mouth", "head", "chest", "center") and "head" in have)
        for _, _, s in steps:
            for key in ("part", "to", "at", "from"):
                if key in s and missing(s[key]):
                    return errors.append(f"{where}: {who}-এর '{s[key]}' অঙ্গ নেই")

        def ref(text):
            role, _, name = text.partition(".")
            if role == "actor" or (role == "target" and other):
                aid = who if role == "actor" else other
                name = {"hand": "hand_" + arm, "hand2": "hand_" + ("r" if arm == "l" else "l")}.get(name, name)
                return {"a": aid, "p": name}
            o = tool if role == "tool" else obj
            return {"o": o["id"], "p": name}

        def world_point(text):
            o = obj if text.startswith("target.") else None
            if not o:
                return None
            q = TYPES[o["type"]]["points"][text.split(".")[1]]
            return [round(o["u"] + q[0] * unit_u, 4), o["v"], q[1] - o.get("lift", 0)]

        if uses:
            ops.append({"kind": "dir", "who": who, "dir": face, "t0": round(t0, 3), "t1": end})
        if tool:
            events.append({"object": tool["id"], "kind": "hold", "actor": who, "arm": arm, "t": round(t0, 3)})
            events.append({"object": tool["id"], "kind": "stow", "t": end + .3})
        last, attached = {}, {}
        for a, b, s in steps:
            do, a, b = s["do"], round(t0 + a, 3), round(t0 + b, 3)
            row = {"t0": a, "t1": b, "end": end}
            if do == "move":
                role, _, name = s["part"].partition(".")
                if name == "root":
                    ops.append({**row, "kind": "root", "who": who, "dx": s["by"][0] * face * p["k"], "dy": s["by"][1] * p["k"]})
                    continue
                limb = "hand_" + arm if role == "tool" else ref(s["part"])["p"]
                op = {**row, "kind": "move", "who": who, "limb": limb, "to": ref(s["to"])} if s.get("to") else None
                if op is None:
                    continue
                if role == "tool":
                    op["use"] = {"o": tool["id"], "p": name}
                    point = world_point(s["to"])
                    if point:
                        last[s["part"]] = point
                ops.append(op)
            elif do == "attach":
                attached[s["part"]] = len(ops)
                ops.append({**row, "kind": "attach", "who": who, "limb": ref(s["part"])["p"], "to": ref(s["to"]), "t1": end})
            elif do == "detach" and s["part"] in attached:
                ops[attached[s["part"]]]["t1"] = a
            elif do == "pose":
                ops.append({**row, "kind": "pose", "who": who, "angles": s["angles"], "t1": b})
            elif do == "face":
                aid = ref(s["part"])["a"] if s.get("part") else who
                ops.append({**row, "kind": "face", "who": aid, "face": s["face"]})
            elif do in rc.PART_STEPS:
                till = b if do in ("show", "hide") and s.get("time") else end
                ops.append({**row, "kind": "part", "who": who, "do": do, "part": s["part"].split(".", 1)[1], "t1": b, "end": till,
                            "angle": s.get("angle"), "size": s.get("size"), "by": s.get("by")})
            elif do == "view":
                ops.append({**row, "kind": "view", "who": who, "view": s["view"], "t1": b})
            elif do == "effect":
                effect = (own.get("effects") or {}).get(s["name"]) or FX_LIBRARY.get(s["name"])
                if not effect:
                    return errors.append(f"{where}: effect '{s['name']}' নেই")
                ops.append({**row, "kind": "fx", "fx": "effect", "name": s["name"], "layers": effect["layers"], "at": ref(s["at"])})
                expects.append(s["name"])
            elif do == "link":
                ops.append({**row, "kind": "link", "a": ref(s["from"]), "b": ref(s["to"]), "t1": end})
            else:                                                    # ইফেক্ট
                fx = {**row, "kind": "fx", "fx": do, "at": ref(s["at"]), "type": s.get("type"), "flicker": bool(s.get("flicker")), "color": s.get("color")}
                if do == "trail":
                    # একই দলের move-এর আগের ও পরের বিন্দু = দাগের দুই প্রান্ত
                    moves = [(x, y) for x, y, m in steps if m.get("do") == "move" and m.get("part") == s["at"]]
                    this = next((i for i, (x, _) in enumerate(moves) if round(t0 + x, 3) == a), None)
                    goals = [world_point(m["to"]) for _, _, m in steps if m.get("do") == "move" and m.get("part") == s["at"] and m.get("to")]
                    if this is None or this < 1 or not goals[this - 1] or not goals[this]:
                        continue
                    fx.update({"from": goals[this - 1], "to_point": goals[this], "keep": bool(s.get("keep"))})
                    if s.get("keep"):
                        marks.append({"from": goals[this - 1], "to": goals[this]})
                ops.append(fx)
                expects.append(do)
        out[who].append({"type": act["type"], "t0": round(t0, 3), "t1": end})
        clock = end

    speak_done = False
    have_parts = lambda who: set((info.get(who) or {}).get("parts") or ())

    def step(n, act):
        nonlocal clock, lead, speak_done
        who, typ, target = act["actor"], act["type"], act.get("target")
        where = f"action[{n}] {typ}"
        if who == "narrator" and who not in live:       # বর্ণনাকারী পর্দায় নেই: speak = শুধু কথা শুরুর মুহূর্ত
            if typ == "speak":
                lead, speak_done = clock, True
            return
        if typ not in ACTIONS and "_recipe" not in act:
            errors.append(f"{where}: অজানা action"); return
        if who not in live:
            errors.append(f"{where}: অজানা চরিত্র {who}"); return
        if "_recipe" in act:
            recipe(n, act, who)
            return
        p, spec = live[who], ACTIONS[typ]
        dur = float(act.get("duration") or spec["duration"])
        obj = world.get(target) if target else None
        if typ == "speak":
            if p["hidden"]:
                errors.append(f"{where}: বক্তা দৃশ্যে নেই")
            lead, speak_done = clock, True
            add(who, "speak", speech)
            return
        if p["hidden"] and typ != "exit_room":
            errors.append(f"{where}: চরিত্র ঘরের ভেতরে (অদৃশ্য)"); return
        if typ in ("walk", "walk_to") and target in WORLD["markers"]:
            if p["sitting"]:
                errors.append(f"{where}: বসা অবস্থায় হাঁটা যায় না"); return
            go(who, [round(WORLD["markers"][target], 4), ground], act.get("duration"), free=target.startswith("offscreen"))
            return
        rule = RULES.get(typ)
        if rule or spec["target"]:
            if typ == "put_down":
                if not p["holding"]:
                    errors.append(f"{where}: হাতে কিছু নেই"); return
            if not obj:
                errors.append(f"{where}: লক্ষ্য '{target}' দৃশ্যে নেই"); return
            if rule:
                need = rule.get("requires")
                if obj["type"] not in rule["types"]:
                    errors.append(f"{where}: {obj['type']}-এ এটা করা যায় না"); return
                if need and obj["state"] not in ([need] if isinstance(need, str) else need):
                    errors.append(f"{where}: {target} এখন '{obj['state']}'"); return
                if rule.get("actor") == "empty_hand" and p["holding"]:
                    errors.append(f"{where}: হাত খালি নেই"); return
                if rule.get("actor") == "sitting" and not p["sitting"]:
                    errors.append(f"{where}: চরিত্র বসে নেই"); return
        if p["sitting"] and typ not in ("stand_up", "wave", "point", "turn_left", "turn_right", "idle", "stop"):
            errors.append(f"{where}: আগে stand_up দরকার"); return
        if obj and typ not in ("stand_up", "exit_room", "wave", "point"):      # দূরে থাকলে আগে নিজে হেঁটে যায়
            go(who, stand(obj, who, typ))
        if typ in ("walk", "walk_to"):
            return
        if typ in ("open_door", "close_door"):
            row = add(who, typ, dur, object=target, point="handle", arm=arm_for(who, obj["u"] + .17 * unit_u))
            events.append({"object": target, "kind": "open" if typ == "open_door" else "close", "t": round(row["t0"] + dur * .4, 3), "dur": round(dur * .5, 3)})
            obj["state"] = "open" if typ == "open_door" else "closed"
        elif typ in ("knock", "reach"):
            point = next(iter(TYPES[obj["type"]]["points"]))
            add(who, typ, dur, object=target, point=point, arm=arm_for(who, obj["u"]))
        elif typ == "enter_room":
            go(who, stand_at_door(obj))
            add(who, typ, dur, object=target, to=[obj["u"], round(obj["v"] - .008, 4)], free=True)
            p.update(u=obj["u"], v=round(obj["v"] - .008, 4), hidden=True, door=target)
        elif typ == "exit_room":
            if not p["hidden"]:                                                # দৃশ্যের শুরুতেই ঘরের ভেতরে
                p.update(u=obj["u"], v=round(obj["v"] - .008, 4), hidden=True, door=target)
                start[who].update(u=p["u"], v=p["v"], hidden=True, door=target)
            to = stand(obj, who, typ)
            add(who, typ, dur, object=target, to=to, free=True)
            p.update(u=to[0], v=to[1], hidden=False, door=None)
        elif typ == "sit_down":
            to = [clamp_u(obj["u"]), round(obj["v"] + .006, 4)]
            row = add(who, typ, dur, to=to, free=True)
            events.append({"object": target, "kind": "state", "value": "occupied", "t": row["t0"]})
            p.update(u=to[0], v=to[1], sitting=True); obj["state"] = "occupied"
        elif typ == "stand_up":
            row = add(who, typ, dur, to=stand(obj, who, typ), free=True)
            events.append({"object": target, "kind": "state", "value": "empty", "t": row["t0"]})
            p.update(u=row["to"][0], v=row["to"][1], sitting=False); obj["state"] = "empty"
        elif typ == "pick_up":
            arm = scheduler.arm(act) or arm_for(who, obj["u"])
            if have_parts(who) and "hand_" + arm not in have_parts(who):
                errors.append(f"{where}: {who}-এর ওই হাত নেই"); return
            row = add(who, typ, dur, object=target, point="grip", arm=arm)
            events.append({"object": target, "kind": "hold", "actor": who, "arm": arm, "t": round(row["t0"] + dur * .55, 3)})
            p["holding"] = {"object": target, "arm": arm}; obj.update(state="held", holder=who, arm=arm)
        elif typ == "put_down":
            held = world[p["holding"]["object"]]
            top = TYPES["table"]["points"]["top"]
            row = add(who, typ, dur, object=target, point="top", arm=p["holding"]["arm"])
            spot = {"u": round(obj["u"] + top[0] * obj["side"] * unit_u, 4), "v": round(obj["v"] + .002, 4), "lift": -top[1]}
            events.append({"object": held["id"], "kind": "place", "t": round(row["t0"] + dur * .55, 3), **spot})
            held.update(state="placed", holder=None, **spot); p["holding"] = None
        else:
            add(who, typ, dur, arm=(scheduler.arm(act) or arm_for(who, .5)) if typ in ("wave", "point") else None)

    group = None                                       # একসাথে চলা কাজের দল: শুরু, শেষ, কার কোন অংশ ব্যস্ত
    for n, act in enumerate(actions):
        who, mine = act.get("actor"), scheduler.claims(act, act.get("_recipe"))
        joined = group is not None and act.get("with") == "previous" and not (group["busy"].get(who, set()) & mine)
        if joined:
            clock = group["t0"]
        else:
            group = {"t0": clock, "end": clock, "busy": {}}
        step(n, act)
        group["end"] = clock = max(group["end"], clock)
        group["busy"].setdefault(who, set()).update(mine)

    if not speak_done and speaker in live and live[speaker]["hidden"]:
        errors.append("বক্তা দৃশ্যে নেই")
    if errors:
        return {"timeline": None, "lead": 0.0, "duration": speech, "errors": errors, "state": state}
    if not speak_done and speaker in live and not live[speaker]["hidden"]:
        lead = clock
        add(speaker, "speak", speech)
    elif lead is None:
        lead = clock if speaker == "narrator" else 0.0
    if recipe_start is not None and speaker == "narrator" and not speak_done:
        lead = min(recipe_start, 6.0)                        # রেসিপি চলার সাথে সাথেই বর্ণনা
    duration = max(clock, lead + speech)
    if lead > 6 or duration - lead - speech > (8 if ops else 5):
        return {"timeline": None, "lead": 0.0, "duration": speech, "state": state,
                "errors": [f"কথার আগে ({lead:.1f}s) বা পরে ({duration - lead - speech:.1f}s) action অনেক লম্বা; কিছু action অন্য দৃশ্যে দিন"]}

    # ক্যামেরা: কেউ নড়লে তাকে follow, কথা শুরু হলে বক্তার medium
    mover = next((aid for aid, rows in out.items() if any(r.get("to") for r in rows)), None)
    if mover:
        cues.append({"start": 0, "type": "follow", "target": mover})
    cues.append({"start": round(lead if mover else 0, 3), "type": "medium" if mover else "wide", "target": speaker if speaker in live else (mover or next(iter(live)))})

    state["actors"] = {aid: {k: v for k, v in p.items() if k not in ("k", "rig")} for aid, p in live.items()}
    old_marks, state["marks"] = list(state.get("marks") or []), marks[-40:]
    timeline = {
        "ops": ops, "marks": old_marks, "effects": sorted(set(expects)),
        "area": area, "poses": POSES, "types": {o["type"]: TYPES[o["type"]] for o in start_world.values()}, "presets": PRESETS, "events": events, "camera": cues,
        "objects": list(start_world.values()),
        "obstacles": [{"u": o["u"], "v": o["v"], "w": round(TYPES[o["type"]]["footprint"][0] * unit_u, 4), "d": TYPES[o["type"]]["footprint"][1]}
                      for o in start_world.values() if o["type"] in ("table", "chair")],
        "actors": [{"id": aid, "u": s["u"], "v": s["v"], "sitting": s["sitting"], "hidden": s["hidden"], "holding": s["holding"], "door": s.get("door"),
                    "actions": out[aid]} for aid, s in start.items()],
    }
    return {"timeline": timeline, "lead": round(lead, 3), "duration": round(duration, 3), "errors": [], "state": state}
