"""দৃশ্য-পরিকল্পক এজেন্ট: পুরো ভিডিওর জন্য একবার LLM ডেকে ঠিক করে কোথায় কোন বস্তু, আর কোন দৃশ্যে কে কী করবে।
কড়া নিয়ম (STRICT_ACTIONS): পরিকল্পনা না পেলে বা action ভুল হলে শুধরানোর চেষ্টা, তারপরও না হলে ভিডিও বানানো হয় না।"""
import os, json, time, tempfile
from llm import _llm
from learning import skills
from timeline import timeline_validator as tv
from behaviors import library, registry
import svg_puppet
from tools.net import safe

MISSING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "animation", "missing.json")

def recipe_help():
    """LLM-কে দেওয়া রেসিপির তালিকা"""
    rows = [f"{n} (actor: {r['roles']['actor']}, tool: {r['roles'].get('tool')}, target: {r['roles'].get('target')}): {r.get('about', '')}"
            for n, r in tv.RECIPES.items()]
    return ("Recipe actions (ready-made activities, give {actor, type, target, tool, times}; for target 'cloth' write "
            "'<character_id>.lungi'; a quadruped actor must be an animal character visible in the scene): " + "; ".join(rows) + ". ")

def behavior_help(plan):
    """universal action/effect ও প্রতিটি চরিত্রের built-in-এর তালিকা"""
    own = []
    for c in plan.get("characters") or []:
        try:
            path = svg_puppet.find(c.get("asset"), c.get("id"), c.get("name"))
            if path:
                extra = svg_puppet._own(svg_puppet.animal_file(path) if os.path.isdir(path) else path).get("builtin")
                if extra:
                    own.append(f"{c['id']}: {json.dumps(extra)}")
        except Exception as e:
            print("built-in তালিকা পড়া যায়নি:", safe(e))
    return (f"Combined actions: {', '.join(tv.SEQUENCES) or 'none'}. "
            f"Effects (use as an action's \"effect\" field, or as type): {', '.join(tv.FX_LIBRARY) or 'none'}. "
            f"Built-in abilities, ONLY for that character (use the name as type): {'; '.join(own) or 'none'}. "
            "Optional fields: \"hand\": right|left (the character's own hand), \"with\": \"previous\" (happens at the same time as "
            "the action before it; only when they use different body parts). If an effect the story needs does not exist, add "
            "\"new_effects\": [{name, duration, anchor: chest|head|center|hand_r|hand_l, layers: [{kind: glow|aura|emit|smoke|light, "
            "color: \"#rrggbb\", size: 0.01-1, speed: 0-3, gravity: -3..3, count: 1-60, life: 0.1-4}]}]. ")

def keep_effects(res):
    """LLM-এর নতুন effect যাচাই করে assets/pending/effects/-এ; সাথে সাথে ব্যবহারযোগ্য"""
    for e in (res.get("new_effects") or [])[:3]:
        if library.check_effect(e) or e["name"] in tv.FX_LIBRARY:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, e["name"] + ".json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(e, f, ensure_ascii=False, indent=1)
            registry.publish(path, "effects", e["name"] + ".json")
        tv.FX_LIBRARY[e["name"]] = e

def known(name, plan_names=()):
    return name in tv.ACTIONS or name in tv.RECIPES or name in tv.SEQUENCES or name in tv.FX_LIBRARY or name == "effect" or name in plan_names

def builtin_names(plan):
    out = set()
    for c in plan.get("characters") or []:
        try:
            path = svg_puppet.find(c.get("asset"), c.get("id"), c.get("name"))
            if path:
                for names in (svg_puppet._own(svg_puppet.animal_file(path)).get("builtin") or {}).values():
                    out.update(names)
        except Exception:
            pass
    return out

def note_missing(types):
    """যে কাজের রেসিপি নেই সেটা টুকে রাখা (recipe_lab.py দিয়ে পরে বানানো যায়)"""
    try:
        with open(MISSING, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    for t in types:
        data[t] = data.get(t, 0) + 1
    with open(MISSING, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

SKILLS = ("environment_interaction", "character_acting", "scene_continuity", "camera_language")

BATCH = 24      # এক অনুরোধে দৃশ্য; কোনো দৃশ্য আর কাটা পড়ে না

def plan_actions(plan):
    if os.environ.get("SCENE_ACTIONS") == "0":
        return plan
    tv.refresh()
    lines = [{"i": i, "location": tv.location(s), "speaker": s.get("speaker"), "visible": s.get("shot"),
              "line": s.get("narration_bn"), "visual": s.get("visual")} for i, s in enumerate(plan["scenes"])]
    prompt = (
        "You block the acting for a 2D cut-out cartoon. Add movement and object use ONLY where the story calls for it; most "
        "scenes need 0-1 actions, never more than 3, and movement before a line should stay short. "
        f"Actions: {', '.join(tv.ACTIONS)}. Object types: {', '.join(tv.TYPES)}. " + recipe_help() + behavior_help(plan) +
        "Use a plant (foreground decoration) only if it fits the place. "
        "Never place two visible standing characters at the same position; use left, center and right spacing, and keep at least "
        "0.16 world units between them. If a scene has no explicit interaction, prefer 0 actions and stable separated blocking. "
        "walk_to target is an object id or left|center|right. put_down target is a table id. cup/book/phone need \"on\": a table id. "
        "A closed door needs open_door before enter_room. After enter_room the character is hidden: give it no further action "
        "unless exit_room comes first. 'speak' marks when the line starts (actions before it happen first). "
        "Objects belong to a location: copy the location string exactly; max 2 furniture objects per location.\n"
        "Return JSON {\"objects\": [{id, type, location, place: left|center|right, on, state}], "
        "\"scenes\": [{\"i\": 0, \"actions\": [{actor, type, target}]}]}.\n"
        f"SKILLS:\n{skills.read(SKILLS, 3500)}\n" + (plan.get("visual_profile", "") + "\n" if plan.get("visual_profile") else ""))
    res = {"objects": [], "scenes": [], "new_effects": []}
    for start in range(0, len(lines), BATCH):
        before = (f"Objects already placed (reuse their ids, do not add duplicates): {json.dumps(res['objects'], ensure_ascii=False)}\n"
                  if res["objects"] else "")
        part = _ask(prompt + before + f"SCENES: {json.dumps(lines[start:start + BATCH], ensure_ascii=False)}")
        if part is None:
            return plan
        ids = {o.get("id") for o in res["objects"] if isinstance(o, dict)}
        res["objects"] += [o for o in part.get("objects") or [] if isinstance(o, dict) and o.get("id") not in ids]
        res["scenes"] += part["scenes"]
        res["new_effects"] += part.get("new_effects") or []
    return _apply(plan, res)

def _ask(prompt):
    for attempt in range(3):
        try:
            res = _llm(prompt)
            if not isinstance(res.get("scenes"), list):
                raise ValueError("উত্তরে scenes তালিকা নেই")
            break
        except Exception as e:
            print("দৃশ্য-পরিকল্পনা পাওয়া যায়নি:", safe(e))
            if attempt == 2:
                if os.environ.get("STRICT_ACTIONS") != "0":
                    raise RuntimeError("দৃশ্য-পরিকল্পনা ছাড়া ভিডিও বানানো হবে না (ছাড় দিতে STRICT_ACTIONS=0)")
                return None
            time.sleep(30)
    return res

def _apply(plan, res):
    keep_effects(res)
    plan["objects"] = _objects(res)
    own = builtin_names(plan)
    rows = {r["i"]: r.get("actions") for r in res["scenes"] if isinstance(r, dict) and isinstance(r.get("i"), int)}
    for i, scene in enumerate(plan["scenes"]):
        scene["actions"] = _actions(rows.get(i), own)         # কিছু ছাঁটা হয় না; ভুল থাকলে validator ধরবে
    return plan

def _objects(res):
    rows = [o for o in res.get("objects") or [] if isinstance(o, dict) and o.get("type") in tv.TYPES and o.get("id")]
    by_place = {}
    for o in rows:                                  # প্রতি জায়গা আলাদাভাবে ঠিক করা
        by_place.setdefault(str(o.get("location", "")), []).append(o)
    return [o for group in by_place.values() for o in tv.clean_objects(group)]

def _actions(rows, own=()):
    out, unknown = [], []
    for a in rows or []:
        if not isinstance(a, dict):
            continue
        row = {k: str(a[k]) for k in ("actor", "type", "target", "tool", "hand", "with", "effect", "item") if a.get(k)}
        if str(a.get("times", "")).isdigit() and int(a["times"]) > 0:
            row["times"] = int(a["times"])
        if row.get("type") and not known(row["type"], own):
            unknown.append(row["type"])                   # অচেনা কাজ: ভিডিও আটকাবে না, তালিকায় যাবে
        else:
            out.append(row)
    if unknown:
        print("রেসিপি নেই, বাদ:", unknown)
        note_missing(unknown)
    return out

def repair(plan, i, problems):
    """i নম্বর দৃশ্যের ব্যর্থ action ভুলের বিবরণ দেখিয়ে আবার লেখানো। বদলাতে পারলে True"""
    tv.refresh()
    scene = plan["scenes"][i]
    loc = tv.location(scene)
    try:
        res = _llm(
            "This cartoon scene's blocking failed validation. Keep the same story intent and fix it; do not simply delete "
            f"the actions the story needs. Actions: {', '.join(tv.ACTIONS)}. Object types: {', '.join(tv.TYPES)}. " + recipe_help() + behavior_help(plan) +
            "A closed door needs open_door before enter_room; pick_up needs a cup/book/phone that is on a table. "
            "An object's place is exactly one of left, center, right (never a room name).\n"
            f"Line: {scene.get('narration_bn')}\nSpeaker: {scene.get('speaker')}\nVisible: {scene.get('shot')}\n"
            f"Actions: {json.dumps(scene.get('actions'), ensure_ascii=False)}\nObjects here: "
            f"{json.dumps([o for o in plan.get('objects') or [] if o.get('location') == loc], ensure_ascii=False)}\n"
            f"Problems: {problems[:5]}\nReturn JSON {{\"actions\": [{{actor, type, target}}], \"objects\": [{{id, type, place, on, state}}]}} "
        "(objects = the complete list for this location). Also return optional positions {character_id: left|center|right} when "
        "the current blocking overlaps; do not make characters walk through each other.")
        keep_effects(res)
        actions = _actions(res.get("actions"), builtin_names(plan))
    except Exception as e:
        print("পরিকল্পনা শুধরানো যায়নি:", safe(e))
        return False
    if not actions and scene.get("actions"):                   # সব মুছে দেওয়া "শুধরানো" নয়
        return False
    scene["actions"] = actions
    if _objects(res):
        plan["objects"] = [o for o in plan.get("objects") or [] if o.get("location") != loc] + [{**o, "location": loc} for o in _objects(res)]
    return True
