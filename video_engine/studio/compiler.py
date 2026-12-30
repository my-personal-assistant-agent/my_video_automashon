"""শট JSON → মঞ্চের timeline। ইঞ্জিন নিজে কাউকে সরায় না বা কিছু যোগ করে না: যা সম্ভব নয় তা ভুল হিসেবে ফেরত যায়।

ভুলের আকার: {"code", "at": "actors.rahim.tracks[1]", "t": [t0, t1], "who", "message"}"""
import copy
from behaviors import scheduler
from timeline import timeline_validator as tv
from . import catalog

ANGLE_K = {"wide": .8, "medium": 1.0, "close": 1.25}
MAX_SPEED = .9            # চরিত্র-উচ্চতা প্রতি সেকেন্ডে
MIN_SPEED = .08
STILL = 3.0
FACES = ("eyes_open", "eyes_closed", "eyes_angry", "eyes_shock", "eyes_happy", "mouth_closed", "mouth_a", "mouth_o", "mouth_e")
VIEWS = ("front", "side", "back", "top", "bottom")
JOINTS = tuple(f"{n}_{d}" for n in ("uarm", "farm", "thigh", "shin") for d in "lr") + ("head", "torso", "neck", "tail")
EMOTIONS = ("neutral", "happy", "sad", "angry", "surprised", "scared", "funny", "tender", "excited")
ALLOW = ("still", "overlap", "repeat", "frame")

SHOT_KEYS = {"id", "duration", "environment", "actors", "dialogue", "effects", "camera", "allow", "transition"}
ENV_KEYS = {"scene", "time", "weather", "scale", "objects"}
ACTOR_KEYS = {"id", "at", "depth", "facing", "view", "emotion", "sitting", "hidden", "holding", "tracks"}
OBJ_KEYS = {"id", "type", "at", "depth", "on", "state"}
TRACK_KEYS = {"t", "do", "to", "depth", "dir", "view", "face", "angles", "height", "hand", "target", "tool", "times"}

def unit_u(bg, scale):
    return bg["person"] * ANGLE_K[scale] * bg["h"] / bg["w"]

def compile_shot(shot, actors, bg, lines):
    """actors: {id: actor_info (id, tall, rig, parts, anchors, builtin)}; bg: {w,h,ground,person};
    lines: {line_id: {actor, text, duration}} (মাপা অডিও)। ফল: {timeline, talk, errors, spans, duration}"""
    tv.refresh()
    errors, spans = [], []

    def err(code, at, message, t=None, who=None):
        errors.append({"code": code, "at": at, "message": message, "t": t, "who": who})

    def keys(obj, allowed, at):
        for k in set(obj) - allowed:
            err("schema", at, f"অজানা ঘর '{k}'; চলে: {sorted(allowed)}")

    def num(v, lo, hi):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi

    empty = {"timeline": None, "talk": [], "errors": errors, "spans": spans, "duration": 0}
    if not isinstance(shot, dict):
        err("schema", "shot", "শট একটি JSON object"); return empty
    keys(shot, SHOT_KEYS, "shot")
    D = shot.get("duration")
    env, cast = shot.get("environment"), shot.get("actors")
    if not num(D, 1, 30):
        err("schema", "duration", "duration ১-৩০ সেকেন্ড")
    if not isinstance(env, dict) or not env.get("scene"):
        err("schema", "environment", "environment.scene দরকার")
    if not isinstance(cast, list) or not 1 <= len(cast) <= 3 or not all(isinstance(a, dict) for a in cast):
        err("schema", "actors", "১-৩ জন চরিত্র")
    for name in ("dialogue", "effects", "camera", "allow"):
        rows = shot.get(name, [])
        if not isinstance(rows, list) or (name != "allow" and not all(isinstance(r, dict) for r in rows)):
            err("schema", name, f"{name} একটি তালিকা")
    if errors:
        return empty
    keys(env, ENV_KEYS, "environment")
    scale = env.get("scale", "wide")
    if scale not in ANGLE_K or env.get("weather", "none") not in catalog.WEATHER or env.get("time", "day") not in ("day", "dusk", "night"):
        err("schema", "environment", f"scale: {list(ANGLE_K)}, weather: {catalog.WEATHER}, time: day|dusk|night")
        return empty
    U, ground = unit_u(bg, scale), bg["ground"]
    vy = lambda depth: round(ground + depth * .03, 4)

    # ---------- পরিবেশের জিনিস ----------
    world = {}
    rows = env.get("objects", [])
    for i, o in enumerate(sorted(rows if isinstance(rows, list) else [], key=lambda o: "on" in o)):
        at = f"environment.objects[{o.get('id', i)}]"
        keys(o, OBJ_KEYS, at)
        kind, oid = o.get("type"), o.get("id")
        if kind not in tv.TYPES or not isinstance(oid, str) or oid in world:
            err("name", at, f"অনন্য id ও বৈধ type চাই (পেলাম {oid!r}, {kind!r})"); continue
        d = tv.TYPES[kind]
        state = o.get("state", d["default"])
        if state not in d["states"]:
            err("schema", at, f"state হবে {d['states']}")
        base = {"id": oid, "type": kind, "state": state, "lift": 0, "side": 1}
        if d.get("tool"):
            world[oid] = {**base, "u": .5, "v": ground, "state": "stowed"}
        elif d.get("pickable") and o.get("on"):
            t = world.get(o["on"])
            if not t or t["type"] != "table":
                err("name", at, f"on: টেবিলের id দিন, '{o['on']}' নেই"); continue
            top = tv.TYPES["table"]["points"]["top"]
            world[oid] = {**base, "u": round(t["u"] + top[0] * t["side"] * U, 4), "side": t["side"], "v": round(t["v"] + .002, 4), "lift": -top[1], "state": "on_table"}
        else:
            if not num(o.get("at"), 0, 1) or not num(o.get("depth", 0), -1.5, 1):
                err("schema", at, "at (০-১) দরকার"); continue
            side = -1 if kind == "table" and o["at"] > .55 else 1
            world[oid] = {**base, "u": o["at"], "v": round(vy(o.get("depth", 0)) + d.get("depth", 0), 4), "side": side}

    # ---------- চরিত্র ----------
    live, start, out, ids = {}, {}, {}, []
    for a in cast:
        aid = a.get("id")
        at = f"actors.{aid}"
        keys(a, ACTOR_KEYS, at)
        if aid not in actors or aid in live:
            err("name", at, f"চরিত্র '{aid}' গল্পে নেই বা দুবার"); continue
        if not num(a.get("at"), -.3, 1.3) or not num(a.get("depth", 0), -1.5, 1):
            err("schema", at, "at (-0.3..1.3) দরকার, depth -1.5..1"); continue
        if a.get("facing", "right") not in ("left", "right") or a.get("view", "front") not in VIEWS or a.get("emotion", "neutral") not in EMOTIONS:
            err("schema", at, f"facing: left|right, view: {VIEWS}, emotion: {EMOTIONS}")
        hold = a.get("holding")
        if hold:
            o = world.get((hold or {}).get("object"))
            if not o or not tv.TYPES[o["type"]].get("pickable") or hold.get("hand") not in scheduler.SIDE:
                err("name", at, "holding: {object: তোলা-যায় জিনিসের id, hand: left|right}"); hold = None
            else:
                hold = {"object": o["id"], "arm": scheduler.SIDE[hold["hand"]]}
                o.update(state="held", holder=aid, arm=hold["arm"], lift=0)
        live[aid] = {"u": a["at"], "v": vy(a.get("depth", 0)), "sitting": bool(a.get("sitting")), "hidden": bool(a.get("hidden")), "holding": hold}
        start[aid] = {**live[aid], "facing": a.get("facing", "right")}
        out[aid] = []
        ids.append(aid)
    if errors:
        return empty
    start_world = copy.deepcopy(world)
    ops, events, fx_names = [], [], set()

    def window(t, at, who):
        if not (isinstance(t, list) and len(t) == 2 and num(t[0], 0, D) and num(t[1], 0, D) and t[1] > t[0]):
            err("time", at, f"t = [শুরু, শেষ], ০ থেকে {D}-এর ভেতরে; পেলাম {t}", None, who)
            return False
        return True

    def near(who, obj, at, t):
        """হাত পৌঁছানোর মতো কাছে আছে কিনা; না থাকলে কোথায় যেতে হবে জানানো"""
        p, d = live[who], tv.TYPES[obj["type"]]
        k = actors[who].get("tall", 1.0)
        if obj["type"] == "chair":
            spot = obj["u"]
        elif d.get("pickable"):
            spot = obj["u"] + obj["side"] * .24 * k * U
        else:
            point = d["points"].get("handle") or d["points"].get("top") or [0, 0]
            spot = obj["u"] + (point[0] * obj["side"] + obj["side"] * .24 * k) * U
        want = obj["v"] + (.006 if obj["type"] == "chair" else .012 if d.get("pickable") else d["stand"][1])
        if abs(p["u"] - spot) > .05 * U or (obj["type"] != "chair" and abs(p["v"] - want) > .012):
            err("position", at, f"{who} ঠিক জায়গায় নেই; আগে walk দিয়ে to={spot:.3f}, depth={round((want - ground) / .03, 2)}-এ নিন", t, who)
            return False
        return True

    # ---------- ট্র্যাক: সময়ের ক্রমে ----------
    queue = []
    for a in cast:
        for i, tr in enumerate(a.get("tracks") or []):
            at = f"actors.{a['id']}.tracks[{i}]"
            if not isinstance(tr, dict):
                err("schema", at, "track একটি object"); continue
            keys(tr, TRACK_KEYS, at)
            if window(tr.get("t"), at, a["id"]) and isinstance(tr.get("do"), str):
                queue.append((tr["t"][0], ids.index(a["id"]), i, a["id"], tr, at))
    for _, _, _, who, tr, at in sorted(queue, key=lambda q: q[:3]):
        t0, t1 = tr["t"]
        do, p, info, dur = tr["do"], live[who], actors[who], t1 - t0
        own = (info.get("builtin") or {})
        recipe = (own.get("actions") or {}).get(do) or tv.RECIPES.get(do) or tv.SEQUENCES.get(do)
        spec = catalog.CORE.get(do)
        if not spec and not recipe:
            err("name", at, f"'{do}' নামে action নেই; search(kind='action') দিন", tr["t"], who); continue
        if spec and [k for k in spec[1] if tr.get(k) is None]:
            err("schema", at, f"{do}-এর দরকার: {spec[1]}", tr["t"], who); continue
        hand = tr.get("hand")
        if hand is not None and hand not in scheduler.SIDE:
            err("schema", at, "hand: left|right", tr["t"], who); continue
        arm = scheduler.SIDE.get(hand)
        if arm and info.get("parts") and "hand_" + arm not in info["parts"]:
            err("name", at, f"{who}-এর ওই হাত নেই", tr["t"], who); continue
        claim = scheduler.claims({"type": do if do != "walk" else "walk_to", "hand": hand}, None if spec else recipe if "steps" in recipe else None)
        claim |= {"legs"} if do in ("walk", "jump") else {"mouth"} if do == "face" and str(tr.get("face")).startswith("mouth") else \
                 {"eyes"} if do == "face" else {"view"} if do in ("view", "turn") else set()
        if do == "pose":
            claim = {"legs" if n.startswith(("thigh", "shin")) else "hand_" + n[-1] if n[-2:] in ("_l", "_r") else n for n in (tr["angles"] if isinstance(tr["angles"], dict) else {})}
        spans.append({"who": who, "do": do, "t": [t0, t1], "at": at, "claim": claim})
        if p["hidden"] and do != "exit_room":
            err("state", at, f"{who} দৃশ্যে নেই (ভেতরে)", tr["t"], who); continue
        if p["sitting"] and do in ("walk", "jump", "enter_room"):
            err("state", at, "আগে stand_up দরকার", tr["t"], who); continue
        row = lambda typ, **x: out[who].append({"type": typ, "t0": t0, "t1": t1, **x})
        op = lambda kind, **x: ops.append({"kind": kind, "who": who, "t0": t0, "t1": t1, "end": t1, **x})
        obj = world.get(tr.get("target")) if tr.get("target") else None
        if spec and "target" in spec[1]:
            if not obj:
                err("name", at, f"target '{tr.get('target')}' এই শটের objects-এ নেই", tr["t"], who); continue
            rule = tv.RULES.get(do) or {}
            if rule and obj["type"] not in rule["types"]:
                err("state", at, f"{obj['type']}-এ {do} করা যায় না", tr["t"], who); continue
            need = rule.get("requires")
            if need and obj["state"] not in ([need] if isinstance(need, str) else need):
                err("state", at, f"{obj['id']} এখন '{obj['state']}'", tr["t"], who); continue
            if do not in ("stand_up", "exit_room") and not near(who, obj, at, tr["t"]):
                continue

        if do == "walk":
            to, depth = tr["to"], tr.get("depth")
            if not num(to, -.3, 1.3) or (depth is not None and not num(depth, -1.5, 1)):
                err("schema", at, "to (-0.3..1.3), depth (-1.5..1)", tr["t"], who); continue
            v = p["v"] if depth is None else vy(depth)
            speed = (abs(to - p["u"]) + abs(v - p["v"]) * 1.75) / U / dur
            if speed > MAX_SPEED or (speed < MIN_SPEED and dur > 1.5):       # ছোট সরে দাঁড়ানো ধীর হতে পারে
                err("speed", at, f"গতি {speed:.2f} (চলে {MIN_SPEED}-{MAX_SPEED}); এই দূরত্বে সময় {max(speed * dur / .45, .4):.1f}s ভালো", tr["t"], who)
            row("walk_to", to=[to, v], free=True)
            if abs(to - p["u"]) > .001:
                p["facing"] = "right" if to > p["u"] else "left"
            p.update(u=to, v=v)
        elif do == "turn":
            if tr["dir"] not in ("left", "right"):
                err("schema", at, "dir: left|right", tr["t"], who); continue
            row("turn_" + tr["dir"])
        elif do == "view":
            if tr["view"] not in VIEWS:
                err("schema", at, f"view: {VIEWS}", tr["t"], who); continue
            op("view", view=tr["view"])
        elif do == "face":
            if tr["face"] not in FACES:
                err("schema", at, f"face: {FACES}", tr["t"], who); continue
            op("face", face=tr["face"])
        elif do == "pose":
            a = tr["angles"]
            if not isinstance(a, dict) or not a or any(k not in JOINTS or not num(v, -2.5, 2.5) for k, v in a.items()):
                err("schema", at, f"angles: {JOINTS}, মান -2.5..2.5", tr["t"], who); continue
            op("pose", angles=a)
        elif do == "jump":
            h = tr.get("height", .15)
            if not num(h, .02, .5):
                err("schema", at, "height .02-.5", tr["t"], who); continue
            mid = (t0 + t1) / 2
            ops.append({"kind": "root", "who": who, "t0": t0, "t1": mid, "dx": 0, "dy": -h})
            ops.append({"kind": "root", "who": who, "t0": mid, "t1": t1, "dx": 0, "dy": h})
        elif do in ("wave", "point"):
            row(do, arm=arm)
        elif do in ("reach", "knock"):
            row(do, object=obj["id"], point=next(iter(tv.TYPES[obj["type"]]["points"])), arm=arm)
        elif do in ("open_door", "close_door"):
            row(do, object=obj["id"], point="handle", arm=arm)
            events.append({"object": obj["id"], "kind": "open" if do == "open_door" else "close", "t": t0 + dur * .4, "dur": dur * .5})
            obj["state"] = "open" if do == "open_door" else "closed"
        elif do == "pick_up":
            if p["holding"]:
                err("conflict", at, "হাত খালি নেই", tr["t"], who); continue
            row(do, object=obj["id"], point="grip", arm=arm)
            events.append({"object": obj["id"], "kind": "hold", "actor": who, "arm": arm, "t": t0 + dur * .55})
            p["holding"] = {"object": obj["id"], "arm": arm}
            obj.update(state="held", holder=who)
        elif do == "put_down":
            if not p["holding"]:
                err("state", at, "হাতে কিছু নেই", tr["t"], who); continue
            held, top = world[p["holding"]["object"]], tv.TYPES["table"]["points"]["top"]
            row(do, object=obj["id"], point="top", arm=p["holding"]["arm"])
            spot = {"u": round(obj["u"] + top[0] * obj["side"] * U, 4), "v": round(obj["v"] + .002, 4), "lift": -top[1]}
            events.append({"object": held["id"], "kind": "place", "t": t0 + dur * .55, **spot})
            held.update(state="placed", holder=None, **spot)
            p["holding"] = None
        elif do in ("sit_down", "stand_up"):
            if p["sitting"] != (do == "stand_up"):
                err("state", at, "বসা/দাঁড়ানো অবস্থার সাথে মেলে না", tr["t"], who); continue
            to = [obj["u"], round(obj["v"] + .006, 4)]
            row(do, to=to, free=True)
            events.append({"object": obj["id"], "kind": "state", "value": "occupied" if do == "sit_down" else "empty", "t": t0})
            obj["state"] = "occupied" if do == "sit_down" else "empty"
            p.update(u=to[0], v=to[1], sitting=do == "sit_down")
        elif do == "enter_room":
            row(do, object=obj["id"], to=[obj["u"], round(obj["v"] - .008, 4)], free=True)
            p.update(u=obj["u"], hidden=True)
        elif do == "exit_room":
            if not p["hidden"]:
                err("state", at, "exit_room-এর আগে চরিত্রে hidden: true দিন", tr["t"], who); continue
            start[who]["door"] = obj["id"]
            to = [obj["u"], round(obj["v"] + .022, 4)]
            row(do, object=obj["id"], to=to, free=True)
            p.update(u=to[0], v=to[1], hidden=False)
        else:
            _recipe(tr, who, at, actors, ids, live, world, bg, scale, ops, events, fx_names, err)

    # ---------- কথা (দৈর্ঘ্য মাপা অডিও থেকে) ----------
    talk = []
    for i, d in enumerate(shot.get("dialogue") or []):
        at = f"dialogue[{i}]"
        keys(d, {"line", "at"}, at)
        line = lines.get(d.get("line"))
        if not line:
            err("name", at, f"line '{d.get('line')}' নেই বা অডিও হয়নি (make_audio দিন)"); continue
        if not num(d.get("at"), 0, D):
            err("time", at, "at: শটের ভেতরের সেকেন্ড"); continue
        t = [d["at"], round(d["at"] + line["duration"], 3)]
        if t[1] > D + .001:
            err("time", at, f"কথা {t[1]:.2f}s-এ শেষ, শট {D}s; duration বাড়ান বা আগে শুরু করুন", t, line["actor"])
        if line["actor"] != "narrator" and line["actor"] not in live:
            err("name", at, f"বক্তা {line['actor']} এই শটে নেই", t)
        if any(t[0] < x["t1"] and x["t0"] < t[1] for x in talk):
            err("conflict", at, "দুটি কথা একসাথে পড়েছে", t, line["actor"])
        talk.append({"line": d["line"], "actor": line["actor"], "t0": t[0], "t1": t[1], "words": line["text"].split(), "audio": line.get("path")})

    # ---------- ইফেক্ট ----------
    for i, f in enumerate(shot.get("effects") or []):
        at = f"effects[{i}]"
        keys(f, {"effect", "on", "anchor", "t"}, at)
        who = f.get("on")
        if not window(f.get("t"), at, who):
            continue
        info = actors.get(who) or {}
        effect = ((info.get("builtin") or {}).get("effects") or {}).get(f.get("effect")) or tv.FX_LIBRARY.get(f.get("effect"))
        if not effect or who not in live:
            err("name", at, f"effect '{f.get('effect')}' বা চরিত্র '{who}' নেই", f["t"], who); continue
        anchor = f.get("anchor") or effect.get("anchor", "center")
        if anchor not in {"head", "mouth", "chest", "center", "root", "hand_l", "hand_r", *(info.get("anchors") or {})}:
            err("name", at, f"{who}-এর anchor '{anchor}' নেই", f["t"], who); continue
        ops.append({"kind": "fx", "fx": "effect", "name": effect["name"], "layers": effect["layers"], "who": who, "at": {"a": who, "p": anchor}, "t0": f["t"][0], "t1": f["t"][1], "end": f["t"][1]})
        fx_names.add(effect["name"])
        spans.append({"who": who, "do": "effect:" + effect["name"], "t": f["t"], "at": at, "claim": set()})

    # ---------- ক্যামেরা ----------
    cues = []
    for i, c in enumerate(shot.get("camera") or []):
        at = f"camera[{i}]"
        keys(c, {"t", "shot", "target"}, at)
        target = c.get("target") or ids[0]
        if c.get("shot") not in catalog.CAMERA or (target not in live and target not in world) or not num(c.get("t"), 0, D):
            err("name", at, f"{{t, shot: {catalog.CAMERA}, target: এই শটের চরিত্র/জিনিস}}"); continue
        cues.append({"start": c["t"], "type": c["shot"], "target": target})
    cues.sort(key=lambda c: c["start"])
    if not cues or cues[0]["start"] > 0:
        err("schema", "camera", "t=0-তে একটি ক্যামেরা দরকার")

    _check(shot, D, U, cast, ids, start, spans, talk, err)
    if errors:
        return {**empty, "talk": talk, "duration": D}
    timeline = {
        "ops": ops, "marks": [], "effects": sorted(fx_names), "events": sorted(events, key=lambda e: e["t"]), "camera": cues,
        "area": {"u": [-.3, 1.3], "v": [round(ground - .045, 4), round(ground + .03, 4)]},
        "poses": tv.POSES, "presets": tv.PRESETS, "obstacles": [],
        "types": {o["type"]: tv.TYPES[o["type"]] for o in start_world.values()}, "objects": list(start_world.values()),
        "actors": [{"id": aid, "u": s["u"], "v": s["v"], "facing": s["facing"], "sitting": s["sitting"], "hidden": s["hidden"],
                    "holding": s["holding"], "door": s.get("door"), "actions": out[aid]} for aid, s in start.items()],
    }
    return {"timeline": timeline, "talk": talk, "errors": [], "spans": spans, "duration": D}

def _recipe(tr, who, at, actors, ids, live, world, bg, scale, ops, events, fx_names, err):
    """রেসিপি/sequence: পুরোনো যাচাইকারী দিয়েই ধাপ বানানো, তারপর চাওয়া সময়ে বসানো। সে নিজে হাঁটাতে চাইলে সেটা ভুল।"""
    t0, t1 = tr["t"]
    action = {"actor": who, "type": tr["do"], **{k: tr[k] for k in ("target", "tool", "times", "hand") if tr.get(k) is not None}}
    state = {"objects": copy.deepcopy(world), "actors": {a: {k: v for k, v in live[a].items() if k != "facing"} for a in ids}}
    objects = [{"id": o["id"], "type": o["type"], **({"place": "center"} if not tv.TYPES[o["type"]].get("pickable") else {})} for o in world.values()]
    res = tv.build([action], objects, [{**actors[a], "x": live[a]["u"]} for a in ids], "narrator", .1,
                   {**bg}, ANGLE_K[scale], state)
    if res["errors"]:
        return err("state", at, "; ".join(res["errors"][:2]), tr["t"], who)
    tl = res["timeline"]
    extra = {o["id"] for o in tl["objects"]} - set(world)
    if extra:
        return err("name", at, f"এই action-এর জন্য environment.objects-এ {sorted(extra)} যোগ করুন", tr["t"], who)
    for a in tl["actors"]:
        walks = [r for r in a["actions"] if r.get("to")]
        if walks:
            to = walks[-1]["to"]
            depth = round((to[1] - bg["ground"]) / .03, 2)
            return err("position", at, f"আগে {a['id']}-কে walk দিয়ে to={to[0]:.3f}, depth={depth}-এ নিন (বা শুরুর at/depth তাই দিন)", tr["t"], a["id"])
    natural = max([r["t1"] for a in tl["actors"] for r in a["actions"]] + [o.get("end", o["t1"]) for o in tl["ops"]] + [.001])
    k = (t1 - t0) / natural
    if not .5 <= k <= 2:
        return err("time", at, f"{tr['do']} স্বাভাবিকভাবে {natural:.1f}s; {natural / 2:.1f}-{natural * 2:.1f}s দিন", tr["t"], who)
    move = lambda t: round(t0 + t * k, 3)
    for o in tl["ops"]:
        ops.append({**o, **{n: move(o[n]) for n in ("t0", "t1", "end") if n in o}})
    for e in tl["events"]:
        events.append({**e, "t": move(e["t"])})
    fx_names.update(tl["effects"])
    for oid, o in res["state"]["objects"].items():
        world[oid].update(o)

def _check(shot, D, U, cast, ids, start, spans, talk, err):
    """অংশের সংঘাত, ফ্রেম, ঢাকা পড়া, স্থিরতা"""
    allow = set(shot.get("allow") or ())
    for x in allow - set(ALLOW):
        err("schema", "allow", f"allow-এ চলে {ALLOW}, '{x}' নয়")
    for i, a in enumerate(spans):
        for b in spans[i + 1:]:
            both = a["claim"] & b["claim"]
            if a["who"] == b["who"] and both and a["t"][0] < b["t"][1] - .001 and b["t"][0] < a["t"][1] - .001:
                t = [max(a["t"][0], b["t"][0]), min(a["t"][1], b["t"][1])]
                err("conflict", b["at"], f"{a['do']} ও {b['do']} একই অংশে ({', '.join(sorted(both))}) একসাথে", t, a["who"])

    def path(aid):
        """t মুহূর্তে u (ঢাকা পড়া ও ফ্রেম মাপার জন্য)"""
        u, keys = start[aid]["u"], []
        for tr in sorted((tr for c in cast if c["id"] == aid for tr in c.get("tracks") or []
                          if isinstance(tr, dict) and tr.get("do") == "walk" and isinstance(tr.get("to"), (int, float))), key=lambda x: x["t"][0]):
            keys.append((tr["t"][0], tr["t"][1], u, tr["to"]))
            u = tr["to"]

        def at(t):
            x = start[aid]["u"]
            for a, b, p, q in keys:
                if t >= a:
                    x = p + (q - p) * min((t - a) / (b - a), 1)
            return x
        return at

    pos = {aid: path(aid) for aid in ids}
    times = [i / 4 for i in range(int(D * 4) + 1)]
    for aid in ids:
        if "frame" not in allow and not start[aid]["hidden"]:
            bad = [t for t in times if not .03 <= pos[aid](t) <= .97]
            walking = lambda t: any(s["who"] == aid and s["do"] == "walk" and s["t"][0] <= t <= s["t"][1] for s in spans)
            bad = [t for t in bad if not walking(t)]
            if bad:
                err("frame", f"actors.{aid}", "দাঁড়িয়ে থাকা অবস্থায় ফ্রেমের বাইরে (ইচ্ছাকৃত হলে allow: frame)", [bad[0], bad[-1]], aid)
        if "still" not in allow and not start[aid]["hidden"]:
            busy = sorted([tuple(s["t"]) for s in spans if s["who"] == aid] + [(x["t0"], x["t1"]) for x in talk if x["actor"] == aid])
            clock = 0
            for a, b in busy + [(D, D)]:
                if a - clock > STILL + .001:
                    err("still", f"actors.{aid}", f"{clock:.1f}-{a:.1f}s একদম স্থির (সীমা {STILL:.0f}s)", [clock, a], aid)
                clock = max(clock, b)
    if "overlap" not in allow:
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if start[a]["hidden"] or start[b]["hidden"]:
                    continue
                run = []
                for t in times:
                    run = run + [t] if abs(pos[a](t) - pos[b](t)) < .24 * U else []
                    if len(run) >= 4:
                        err("overlap", f"actors.{b}", f"{a} ও {b} একে অন্যকে ঢাকছে", [run[0], run[-1]], b)
                        break

def signature(shot):
    """পুনরাবৃত্তি ধরার ছাপ: ক্যামেরা, পরিবেশ, কে কোথায়, কী করে"""
    try:
        return (shot["environment"]["scene"], tuple(c.get("shot") for c in shot.get("camera") or []),
                tuple(sorted((a["id"], round(a["at"], 1), tuple(t.get("do") for t in a.get("tracks") or [])) for a in shot["actors"])))
    except (KeyError, TypeError, AttributeError):
        return None
