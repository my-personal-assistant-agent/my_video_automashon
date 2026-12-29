"""শরীরের অংশ-লক ও sequence খোলা। একই হাত একসাথে দুই কাজ করে না; হাঁটা+কথা, glow+smoke একসাথে চলে।"""
ARM = ("wave", "point")
HAND_OBJECT = ("pick_up", "put_down", "reach", "knock", "open_door", "close_door")
LEGS = ("walk", "walk_to", "sit_down", "stand_up", "enter_room", "exit_room", "turn_left", "turn_right")
SIDE = {"right": "l", "left": "r"}          # চরিত্রের নিজের ডান হাত = সামনে থেকে ছবির বাঁ দিক (_l)
BOTH = {"hand_l", "hand_r"}

def arm(row):
    return SIDE.get(str(row.get("hand", "")).lower())

def claims(row, recipe=None):
    """এই কাজ কোন কোন অংশ আটকে রাখে"""
    mine = {"hand_" + arm(row)} if arm(row) else set(BOTH)
    typ = row.get("type")
    if recipe is None:
        if typ in LEGS:
            return {"legs"}
        if typ in ARM:
            return mine
        if typ in HAND_OBJECT:
            return mine | {"legs"}
        return {"mouth"} if typ == "speak" else set()
    out = set()
    roles = recipe.get("roles") or {}
    if roles.get("tool") or roles.get("target"):
        out |= {"legs"} | mine
    def walk(steps):
        for s in steps:
            walk(s.get("together") or [])
            walk(s.get("steps") or [])
            role, _, name = str(s.get("part", "")).partition(".")
            if s.get("do") == "view":
                out.update({"legs", "view"})
            elif s.get("do") == "face":
                out.add(str(s.get("face", "")).split("_")[0])
            elif s.get("do") == "pose":
                for n in s.get("angles") or {}:
                    out.add("legs" if n.startswith(("thigh", "shin")) else "hand_" + n[-1] if n[-2:] in ("_l", "_r") else n)
            elif role == "actor" and name:
                if name == "root":
                    out.add("legs")
                elif name == "hand":
                    out.update(mine)
                elif name == "hand2":
                    out.update(BOTH - mine if len(mine) == 1 else BOTH)
                else:
                    out.add(name)
    walk(recipe.get("steps") or [])
    return out

def effect_recipe(name, effect, anchors, parts=(), duration=None):
    """শুধু একটা effect → এক ধাপের রেসিপি"""
    at = effect.get("anchor", "center")
    hand = at.startswith("hand_") and (not parts or at in parts)     # হাত নেই এমন চরিত্রে শরীরের মাঝে
    if at not in anchors and not hand and at not in ("mouth", "head", "chest", "center", "root"):
        at = "center"
    return {"name": name, "roles": {"actor": "any"}, "steps": [
        {"do": "effect", "name": name, "at": "actor." + at, "time": float(duration or effect.get("duration", 2))}]}

def expand(rows, actors, engine, recipes, sequences, effects):
    """action তালিকা → ইঞ্জিন-action ও রেসিপি (row['_recipe'])। ফল: (rows, errors)
    খোঁজার ক্রম: ইঞ্জিনের action → চরিত্রের built-in → universal → built-in effect → universal effect"""
    out, errors = [], []

    def add(row, depth):
        who, typ = row.get("actor"), row.get("type")
        info = actors.get(who) or {}
        own = info.get("builtin") or {}
        extra = row.get("effect")
        if typ == "effect":
            typ = str(row.get("target"))
            row = {**row, "type": typ}
        row = {k: v for k, v in row.items() if k != "effect"}
        action = (own.get("actions") or {}).get(typ) or recipes.get(typ) or sequences.get(typ)
        if typ in engine:
            out.append(row)
        elif action and "sequence" in action:
            if depth >= 3:
                return errors.append(f"{typ}: sequence খুব গভীর (বা নিজেকেই ডাকছে)")
            for i, part in enumerate(action["sequence"]):
                sub = {k: (row.get(v[1:]) if isinstance(v, str) and v.startswith("$") else v) for k, v in part.items()}
                sub = {k: v for k, v in sub.items() if v is not None}
                sub["actor"] = who
                if i == 0 and row.get("with"):
                    sub["with"] = row["with"]
                add(sub, depth + 1)
        elif action:
            out.append({**row, "_recipe": action})
        else:
            effect = (own.get("effects") or {}).get(typ) or effects.get(typ)
            if effect:
                out.append({**row, "_recipe": effect_recipe(typ, effect, info.get("anchors") or {}, info.get("parts") or (), row.get("duration")), "_effect_only": True})
            else:
                out.append(row)                     # অজানা: validator ভুল জানাবে
        if extra:
            add({"actor": who, "type": str(extra), "with": "previous"}, depth + 1)

    for row in rows:
        add(row, 0)
        if len(out) > 40:
            errors.append("এক দৃশ্যে action অনেক বেশি")
            break
    return out, errors
