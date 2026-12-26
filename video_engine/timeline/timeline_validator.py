"""দৃশ্যের action তালিকা যাচাই ও সময়-সারণি (timeline) বানানো। ভুল থাকলে render শুরুর আগেই ধরা পড়ে।
LLM ছাড়া; একই ইনপুটে একই ফল। দৃশ্য থেকে দৃশ্যে অবস্থান, দরজার অবস্থা, হাতের বস্তু বহন হয় (continuity)।
"""
import os, json, copy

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
PLACE_U = {"door": {"left": .22, "center": .34, "right": .48}, "chair": {"left": .2, "center": .5, "right": .8},
           "table": {"left": .24, "center": .42, "right": .72},
           "plant": {"left": .12, "center": .5, "right": .86}}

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
        if kind not in TYPES or TYPES[kind].get("pickable"):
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

def location(scene):
    b = scene.get("background") or {}
    b = b if isinstance(b, dict) else {"prompt": b}
    return " ".join(str(b.get("asset") or b.get("prompt") or scene.get("visual") or "").lower().split())[:120]

def _objects(rows, ground, unit_u):
    out = {}
    for o in rows:
        d = TYPES[o["type"]]
        if d.get("pickable"):
            continue
        u = PLACE_U[o["type"]][o.get("place") or "center"]
        state = o.get("state") if o.get("state") in d["states"] else d["default"]
        side = -1 if o["type"] == "table" and u > .55 else 1          # ডান দিকের টেবিলে জিনিস বাঁ কিনারে (চরিত্র সেদিকে দাঁড়ায়)
        out[o["id"]] = {"id": o["id"], "type": o["type"], "u": u, "v": round(ground + d["depth"], 4), "state": state, "lift": 0, "side": side}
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
    objects = clean_objects(objects)          # পুরোনো checkpoint-এর পরিকল্পনাতেও কাজ করে
    errors = check_schema({"actions": actions, "objects": objects})
    if errors:
        return {"timeline": None, "lead": 0.0, "duration": speech, "errors": errors, "state": state}
    ground = bg["ground"]
    unit_u = bg["person"] * angle_k * bg["h"] / bg["w"]        # এক চরিত্র-উচ্চতা = কতটা u
    area = {"u": WORLD["default"]["u"], "v": [round(ground - WORLD["default"]["above"], 4), round(ground + WORLD["default"]["below"], 4)]}
    state = copy.deepcopy(state) if state else {"objects": _objects(objects, ground, unit_u), "actors": {}}
    world, start_world = state["objects"], copy.deepcopy(state["objects"])
    count_k = {1: 1, 2: .9, 3: .78}.get(len(actors), .78)
    live = {}
    for a in actors:
        old = state["actors"].get(a["id"])
        live[a["id"]] = {"u": a["x"], "v": ground, "sitting": False, "hidden": False, "holding": None, **(old or {}),
                         "k": count_k * a.get("tall", 1.0)}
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

    speak_done = False
    for n, act in enumerate(actions):
        who, typ, target = act["actor"], act["type"], act.get("target")
        where = f"action[{n}] {typ}"
        if typ not in ACTIONS:
            errors.append(f"{where}: অজানা action"); continue
        if who not in live:
            errors.append(f"{where}: অজানা চরিত্র {who}"); continue
        p, spec = live[who], ACTIONS[typ]
        dur = float(act.get("duration") or spec["duration"])
        obj = world.get(target) if target else None
        if typ == "speak":
            if p["hidden"]:
                errors.append(f"{where}: বক্তা দৃশ্যে নেই")
            lead, speak_done = clock, True
            add(who, "speak", speech)
            continue
        if p["hidden"] and typ != "exit_room":
            errors.append(f"{where}: চরিত্র ঘরের ভেতরে (অদৃশ্য)"); continue
        if typ in ("walk", "walk_to") and target in WORLD["markers"]:
            if p["sitting"]:
                errors.append(f"{where}: বসা অবস্থায় হাঁটা যায় না"); continue
            go(who, [round(WORLD["markers"][target], 4), ground], act.get("duration"), free=target.startswith("offscreen"))
            continue
        rule = RULES.get(typ)
        if rule or spec["target"]:
            if typ == "put_down":
                if not p["holding"]:
                    errors.append(f"{where}: হাতে কিছু নেই"); continue
            if not obj:
                errors.append(f"{where}: লক্ষ্য '{target}' দৃশ্যে নেই"); continue
            if rule:
                need = rule.get("requires")
                if obj["type"] not in rule["types"]:
                    errors.append(f"{where}: {obj['type']}-এ এটা করা যায় না"); continue
                if need and obj["state"] not in ([need] if isinstance(need, str) else need):
                    errors.append(f"{where}: {target} এখন '{obj['state']}'"); continue
                if rule.get("actor") == "empty_hand" and p["holding"]:
                    errors.append(f"{where}: হাত খালি নেই"); continue
                if rule.get("actor") == "sitting" and not p["sitting"]:
                    errors.append(f"{where}: চরিত্র বসে নেই"); continue
        if p["sitting"] and typ not in ("stand_up", "wave", "point", "turn_left", "turn_right", "idle", "stop"):
            errors.append(f"{where}: আগে stand_up দরকার"); continue
        if obj and typ not in ("stand_up", "exit_room", "wave", "point"):      # দূরে থাকলে আগে নিজে হেঁটে যায়
            go(who, stand(obj, who, typ))
        if typ in ("walk", "walk_to"):
            continue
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
            arm = arm_for(who, obj["u"])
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
            add(who, typ, dur, arm=arm_for(who, .5) if typ in ("wave", "point") else None)

    if not speak_done and speaker in live and live[speaker]["hidden"]:
        errors.append("বক্তা দৃশ্যে নেই")
    if errors:
        return {"timeline": None, "lead": 0.0, "duration": speech, "errors": errors, "state": state}
    if not speak_done and speaker in live and not live[speaker]["hidden"]:
        lead = clock
        add(speaker, "speak", speech)
    elif lead is None:
        lead = clock if speaker == "narrator" else 0.0
    duration = max(clock, lead + speech)
    if lead > 6 or duration - lead - speech > 5:
        return {"timeline": None, "lead": 0.0, "duration": speech, "state": state,
                "errors": [f"কথার আগে ({lead:.1f}s) বা পরে ({duration - lead - speech:.1f}s) action অনেক লম্বা; কিছু action অন্য দৃশ্যে দিন"]}

    # ক্যামেরা: কেউ নড়লে তাকে follow, কথা শুরু হলে বক্তার medium
    mover = next((aid for aid, rows in out.items() if any(r.get("to") for r in rows)), None)
    if mover:
        cues.append({"start": 0, "type": "follow", "target": mover})
    cues.append({"start": round(lead if mover else 0, 3), "type": "medium" if mover else "wide", "target": speaker if speaker in live else (mover or next(iter(live)))})

    state["actors"] = {aid: {k: v for k, v in p.items() if k != "k"} for aid, p in live.items()}
    timeline = {
        "area": area, "poses": POSES, "types": TYPES, "presets": PRESETS, "events": events, "camera": cues,
        "objects": list(start_world.values()),
        "obstacles": [{"u": o["u"], "v": o["v"], "w": round(TYPES[o["type"]]["footprint"][0] * unit_u, 4), "d": TYPES[o["type"]]["footprint"][1]}
                      for o in start_world.values() if o["type"] in ("table", "chair")],
        "actors": [{"id": aid, "u": s["u"], "v": s["v"], "sitting": s["sitting"], "hidden": s["hidden"], "holding": s["holding"], "door": s.get("door"),
                    "actions": out[aid]} for aid, s in start.items()],
    }
    return {"timeline": timeline, "lead": round(lead, 3), "duration": round(duration, 3), "errors": [], "state": state}
