"""এজেন্টের টুল। প্রতিটি টুল JSON নেয়, JSON দেয়। বাইরের এজেন্ট CLI দিয়ে, ভেতরের এজেন্ট agent() দিয়ে।"""
import json
from . import catalog, render, timeline_page
from .project import Project, ID, write

def search(p, query="", kind=None, limit=20):
    return catalog.search(query, kind, limit)

def get(p, kind, name):
    return catalog.get(kind, name)

def set_story(p, title, characters, shots, lines=(), narrator_voice="female"):
    errors, ids = [], set()
    for c in characters:
        if not ID.match(str(c.get("id", ""))) or c["id"] in ids or c["id"] == "narrator":
            errors.append(f"চরিত্রের id ভুল বা দুবার: {c.get('id')}")
        ids.add(c.get("id"))
        try:
            catalog.character(c.get("asset"))
        except ValueError as e:
            errors.append(str(e))
    sids = [s.get("id") for s in shots]
    if len(set(sids)) != len(sids) or not all(ID.match(str(s)) for s in sids):
        errors.append("শটের id অনন্য ও a-z, 0-9, _")
    if any(not str(s.get("summary", "")).strip() or "\n" in str(s.get("summary")) for s in shots):
        errors.append("প্রতি শটে এক লাইনের summary দরকার")
    lids = [ln.get("id") for ln in lines]
    for ln in lines:
        if not ID.match(str(ln.get("id", ""))) or lids.count(ln.get("id")) > 1 or ln.get("shot") not in sids \
                or ln.get("actor") not in ids | {"narrator"} or not str(ln.get("text", "")).strip():
            errors.append(f"সংলাপ ভুল: {ln.get('id')} (id, shot, actor, text)")
    if errors:
        return {"ok": False, "errors": errors}
    write(p.path("story.json"), {"title": title, "narrator_voice": narrator_voice, "characters": characters, "shots": shots, "lines": list(lines)})
    return {"ok": True}

def make_audio(p, lines=None):
    return render.make_audio(p, lines)

def set_shots(p, shots):
    """একবারে সর্বোচ্চ ৫টি শটের JSON; লিখেই যাচাই"""
    known = {s["id"] for s in p.story()["shots"]}
    if not isinstance(shots, list) or not 1 <= len(shots) <= 5:
        return {"ok": False, "errors": ["একবারে ১-৫টি শট"]}
    wrong = [s.get("id") for s in shots if s.get("id") not in known]
    if wrong:
        return {"ok": False, "errors": [f"শট-তালিকায় নেই: {wrong}"]}
    for s in shots:
        write(p.path("shots", s["id"] + ".json"), s)
    return validate(p, [s["id"] for s in shots])

def get_shot(p, id):
    return p.shot(id)

def validate(p, shots=None):
    report = p.validate(shots)
    return {"ok": not any(report.values()), "errors": {s: e for s, e in report.items() if e}}

def preview(p, shots):
    """শুধু বেছে নেওয়া শট, কম রেজোলিউশনে"""
    clips, report = render.render(p, shots, True)
    return {"ok": not any(report.values()), "clips": clips, "errors": {s: e for s, e in report.items() if e}}

def timeline(p):
    return {"html": timeline_page.build(p)}

def render_final(p):
    return render.final(p)

TOOLS = {   # নাম: (ফাংশন, এজেন্টকে দেখানো সই)
    "search": (search, 'search {query?, kind?: character|animal|prop|scene|action|effect|object, limit?}'),
    "get": (get, 'get {kind, name}  # একটার পুরো বিবরণ'),
    "set_story": (set_story, 'set_story {title, narrator_voice?, characters:[{id,asset,voice?}], shots:[{id,summary}], lines:[{id,shot,actor,text,emotion?}]}'),
    "make_audio": (make_audio, 'make_audio {lines?}  # সংলাপ বানিয়ে দৈর্ঘ্য মাপে'),
    "set_shots": (set_shots, 'set_shots {shots:[shot JSON, সর্বোচ্চ ৫]}'),
    "get_shot": (get_shot, 'get_shot {id}'),
    "validate": (validate, 'validate {shots?}'),
    "preview": (preview, 'preview {shots:[id]}'),
    "timeline": (timeline, 'timeline {}'),
    "render_final": (render_final, 'render_final {}'),
}

def call(project, name, args=None):
    if name not in TOOLS:
        return {"ok": False, "errors": [f"টুল নেই: {name}; আছে: {list(TOOLS)}"]}
    try:
        return TOOLS[name][0](project, **(args or {}))
    except Exception as e:                       # ভুল প্যারামিটার বা ফাইল: এজেন্ট পড়ে শুধরাবে
        return {"ok": False, "errors": [f"{type(e).__name__}: {str(e)[:300]}"]}
