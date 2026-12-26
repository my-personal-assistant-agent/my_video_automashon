"""দৃশ্য-পরিকল্পক এজেন্ট: পুরো ভিডিওর জন্য একবার LLM ডেকে ঠিক করে কোথায় কোন বস্তু, আর কোন দৃশ্যে কে কী করবে।
কড়া নিয়ম (STRICT_ACTIONS): পরিকল্পনা না পেলে বা action ভুল হলে শুধরানোর চেষ্টা, তারপরও না হলে ভিডিও বানানো হয় না।"""
import os, json, time
from llm import _llm
from learning import skills
from timeline import timeline_validator as tv
from tools.net import safe

SKILLS = ("environment_interaction", "character_acting", "scene_continuity", "camera_language")

def plan_actions(plan):
    if os.environ.get("SCENE_ACTIONS") == "0":
        return plan
    lines = [{"i": i, "location": tv.location(s), "speaker": s.get("speaker"), "visible": s.get("shot"),
              "line": s.get("narration_bn"), "visual": s.get("visual")} for i, s in enumerate(plan["scenes"])]
    prompt = (
        "You block the acting for a 2D cut-out cartoon. Add movement and object use ONLY where the story calls for it; most "
        "scenes need 0-1 actions, never more than 3, and movement before a line should stay short. "
        f"Actions: {', '.join(tv.ACTIONS)}. Object types: {', '.join(tv.TYPES)}. "
        "Use a plant (foreground decoration) only if it fits the place. "
        "Never place two visible standing characters at the same position; use left, center and right spacing, and keep at least "
        "0.16 world units between them. If a scene has no explicit interaction, prefer 0 actions and stable separated blocking. "
        "walk_to target is an object id or left|center|right. put_down target is a table id. cup/book/phone need \"on\": a table id. "
        "A closed door needs open_door before enter_room. 'speak' marks when the line starts (actions before it happen first). "
        "Objects belong to a location: copy the location string exactly; max 2 furniture objects per location.\n"
        "Return JSON {\"objects\": [{id, type, location, place: left|center|right, on, state}], "
        "\"scenes\": [{\"i\": 0, \"actions\": [{actor, type, target}]}]}.\n"
        f"SKILLS:\n{skills.read(SKILLS, 3500)}\nSCENES: {json.dumps(lines, ensure_ascii=False)[:6000]}")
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
                return plan
            time.sleep(30)
    plan["objects"] = _objects(res)
    rows = {r["i"]: r.get("actions") for r in res["scenes"] if isinstance(r, dict) and isinstance(r.get("i"), int)}
    for i, scene in enumerate(plan["scenes"]):
        scene["actions"] = _actions(rows.get(i))              # কিছু ছাঁটা হয় না; ভুল থাকলে validator ধরবে
    return plan

def _objects(res):
    rows = [o for o in res.get("objects") or [] if isinstance(o, dict) and o.get("type") in tv.TYPES and o.get("id")]
    by_place = {}
    for o in rows:                                  # প্রতি জায়গা আলাদাভাবে ঠিক করা
        by_place.setdefault(str(o.get("location", "")), []).append(o)
    return [o for group in by_place.values() for o in tv.clean_objects(group)]

def _actions(rows):
    return [{k: str(a[k]) for k in ("actor", "type", "target") if a.get(k)} for a in rows or [] if isinstance(a, dict)]

def repair(plan, i, problems):
    """i নম্বর দৃশ্যের ব্যর্থ action ভুলের বিবরণ দেখিয়ে আবার লেখানো। বদলাতে পারলে True"""
    scene = plan["scenes"][i]
    loc = tv.location(scene)
    try:
        res = _llm(
            "This cartoon scene's blocking failed validation. Keep the same story intent and fix it; do not simply delete "
            f"the actions the story needs. Actions: {', '.join(tv.ACTIONS)}. Object types: {', '.join(tv.TYPES)}. "
            "A closed door needs open_door before enter_room; pick_up needs a cup/book/phone that is on a table. "
            "An object's place is exactly one of left, center, right (never a room name).\n"
            f"Line: {scene.get('narration_bn')}\nSpeaker: {scene.get('speaker')}\nVisible: {scene.get('shot')}\n"
            f"Actions: {json.dumps(scene.get('actions'), ensure_ascii=False)}\nObjects here: "
            f"{json.dumps([o for o in plan.get('objects') or [] if o.get('location') == loc], ensure_ascii=False)}\n"
            f"Problems: {problems[:5]}\nReturn JSON {{\"actions\": [{{actor, type, target}}], \"objects\": [{{id, type, place, on, state}}]}} "
        "(objects = the complete list for this location). Also return optional positions {character_id: left|center|right} when "
        "the current blocking overlaps; do not make characters walk through each other.")
        actions = _actions(res.get("actions"))
    except Exception as e:
        print("পরিকল্পনা শুধরানো যায়নি:", safe(e))
        return False
    if not actions and scene.get("actions"):                   # সব মুছে দেওয়া "শুধরানো" নয়
        return False
    scene["actions"] = actions
    if _objects(res):
        plan["objects"] = [o for o in plan.get("objects") or [] if o.get("location") != loc] + [{**o, "location": loc} for o in _objects(res)]
    return True
