"""দৃশ্য-পরিকল্পক এজেন্ট: পুরো ভিডিওর জন্য একবারই LLM ডেকে ঠিক করে কোথায় কোন বস্তু, আর কোন দৃশ্যে কে কী করবে।
উত্তর যাচাই হয়; যে দৃশ্যের action ভুল সেটা আগের মতো (action ছাড়া) রেন্ডার হয়।"""
import os, json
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
        "walk_to target is an object id or left|center|right. put_down target is a table id. cup/book/phone need \"on\": a table id. "
        "A closed door needs open_door before enter_room. 'speak' marks when the line starts (actions before it happen first). "
        "Objects belong to a location: copy the location string exactly; max 2 furniture objects per location.\n"
        "Return JSON {\"objects\": [{id, type, location, place: left|center|right, on, state}], "
        "\"scenes\": [{\"i\": 0, \"actions\": [{actor, type, target}]}]}.\n"
        f"SKILLS:\n{skills.read(SKILLS, 3500)}\nSCENES: {json.dumps(lines, ensure_ascii=False)[:6000]}")
    try:
        res = _llm(prompt)
        objects = [o for o in res.get("objects", []) if isinstance(o, dict) and o.get("type") in tv.TYPES and o.get("id")][:12]
        rows = {r["i"]: r.get("actions") for r in res.get("scenes", []) if isinstance(r, dict) and isinstance(r.get("i"), int)}
    except Exception as e:
        print("দৃশ্য-পরিকল্পনা পাওয়া যায়নি, action ছাড়া চলবে:", safe(e))
        return plan
    for i, scene in enumerate(plan["scenes"]):
        acts = [a for a in (rows.get(i) or []) if isinstance(a, dict)][:4]
        scene["actions"] = [{k: str(a[k]) for k in ("actor", "type", "target") if a.get(k)} for a in acts]
    plan["objects"] = objects
    return plan
