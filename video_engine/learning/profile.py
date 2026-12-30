"""দুটো প্রোফাইল (LLM কল নেই): লেখক ও ভিজুয়াল+সাউন্ড পরিকল্পক।

ফাইল বড় হয় না: ভিডিওর তালিকা নয়, প্রতি প্যাটার্নে শুধু যোগফল [সংখ্যা, স্কোর] থাকে; রোজ পুরোনো ওজন কমে।
প্রতি প্রোফাইলে দিনে বড়জোর একটা বদল। নিজের ভিডিওতে যে প্যাটার্ন থাকলে ভিউ ২০%+ বেশি সেটা locked (মিল, প্রমাণ নয়)।"""
import datetime, statistics
from learning import strategy

FILE = "knowledge/writer_profile.json"
VISUAL_FILE = "knowledge/visual_profile.json"
MIN_N, LOCK_RATIO, DECAY, MAX_VALUES, MAX_SEEN, MIN_AGE = 4.5, 1.2, .995, 12, 2000, 7

WRITER = {   # None = মান ডেটা থেকে আসে
    "cast": None,
    "conflict": ("food", "money", "competition", "fear"),
    "pace": ("fast", "medium", "slow"),
    "first3s": ("action", "question", "surprise", "danger", "face_closeup"),
    "stop_reason": ("curiosity", "emotion", "humor", "conflict", "visual_surprise"),
}
VISUAL = {
    "shot_angle": ("wide", "medium", "close"),
    "camera": ("zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "static"),
    "transition": ("cut", "flash", "blur", "fade"),
    "movement": ("still", "some", "busy"),
    "places": ("one", "few", "many"),
    "cut_style": ("on_action", "reaction", "zoom", "hard_cut", "long_take"),
    "text_style": ("caption_only", "speech_bubble", "word_by_word", "big_headline"),
    "sound_hit": ("on_hook", "on_twist", "on_action", "none"),
    "music_mood": ("tense", "happy", "sad", "calm", "funny"),
    "sfx_density": ("none", "sparse", "dense"),
}
KINDS = {"writer": (WRITER, "Writer profile"), "visual": (VISUAL, "Visual and sound profile")}
WORDS = {"food": "খাবার খিদে ভাত মিষ্টি চকলেট মাছ রান্না পিঠা আম", "money": "টাকা পয়সা দাম ঋণ বেতন ধার",
         "competition": "প্রতিযোগিতা জিত হার বাজি পরীক্ষা খেলা", "fear": "ভয় ভূত চোর অন্ধকার বিপদ"}

def features(plan, seconds=None):
    """নিজের ভিডিওর প্ল্যান থেকে মাপা যায় এমন বৈশিষ্ট্য"""
    scenes = plan.get("scenes") or plan.get("plan") or []
    seconds = seconds or (plan.get("brief") or {}).get("target_seconds")
    voices = {c.get("id"): c.get("voice") or c.get("id") for c in plan.get("characters") or []}
    cast = sorted({str(voices.get(i, i)) for s in scenes for i in s.get("shot") or []})
    words = [w.strip("।,?!\"'") for s in scenes for w in str(s.get("narration_bn", "")).split()]
    hits = {k: sum(w.startswith(x) if len(x) > 2 else w == x for w in words for x in v.split()) for k, v in WORDS.items()}
    top = max(hits, key=hits.get)
    common = lambda key, rows: statistics.mode([s[key] for s in rows if s.get(key)]) if any(s.get(key) for s in rows) else None
    out = {"seconds": seconds, "cast": "+".join(cast) or None, "conflict": top if hits[top] else "other",
           "text_style": "speech_bubble" if any(s.get("bubble") for s in scenes) else "caption_only",
           "shot_angle": common("angle", scenes[1:]), "camera": common("camera", scenes),
           "transition": common("transition", scenes)}
    if scenes:
        places = len({str((s.get("background") or {}).get("prompt", "")) for s in scenes} - {""})
        if places:
            out["places"] = "one" if places == 1 else "few" if places <= 3 else "many"
        if any("actions" in s for s in scenes):
            each = sum(len(s.get("actions") or []) for s in scenes) / len(scenes)
            out["movement"] = "still" if each < .3 else "some" if each <= 1 else "busy"
    if seconds and scenes:
        each = seconds / len(scenes)
        out["pace"] = "fast" if each < 4 else "medium" if each <= 6 else "slow"
    return out

def retention_3s(curve, seconds):
    """curve = [[অনুপাত, দর্শক-অনুপাত]]; ৩ সেকেন্ডের সবচেয়ে কাছের বিন্দু"""
    if not curve or not seconds:
        return None
    return round(float(min(curve, key=lambda r: abs(r[0] - 3 / seconds))[1]), 3)

def _add(table, value, *amounts):
    row = table.setdefault(value, [0.0] * len(amounts))
    for k, x in enumerate(amounts):
        row[k] += x

def _trim(table):
    """কাস্টের মতো খোলা তালিকাও সীমার ভেতরে"""
    for value in sorted(table, key=lambda v: -table[v][0])[MAX_VALUES:]:
        del table[value]

def _fade(tables):
    for table in tables.values():
        for row in table.values():
            row[:] = [round(x * DECAY, 4) for x in row]

def _learn_own(state, dims, records, videos, now):
    """নতুন পাকা ভিডিও (৭ দিন+) একবারই যোগ হয়"""
    ripe = {}
    for v in videos.values():
        age = strategy._age_days(v.get("published"), now)
        if age is not None and age >= MIN_AGE and isinstance(v.get("views"), (int, float)):
            ripe[f"{str(v.get('platform', '')).lower()}:{v.get('id')}"] = v["views"]
    medians = {p: statistics.median([x for k, x in ripe.items() if k.split(":")[0] == p]) for p in {k.split(":")[0] for k in ripe}}
    seen = set(state["seen"])
    for rec in records:
        keys = [f"{p.lower()}:{i}" for p, i in (rec.get("ids") or {}).items()]
        new = [k for k in keys if k in ripe and k not in seen and medians[k.split(":")[0]]]
        if not new or any(k in seen for k in keys):
            continue
        score = min(sum(ripe[k] / medians[k.split(":")[0]] for k in new) / len(new), 5)
        f = rec.get("features") or features(rec)
        held = retention_3s(rec.get("retention_curve"), f.get("seconds"))
        for dim in dims:
            if f.get(dim):
                _add(state["own"].setdefault(dim, {}), f[dim], 1, score, held is not None, held or 0)
        state["seen"] += new
        state["videos_used"] += 1

def _learn_public(state, dims, lessons):
    seen = set(state["seen_public"])
    for lesson in lessons:
        meta, analysis = lesson.get("meta"), lesson.get("analysis") or {}
        if not isinstance(meta, dict) or not meta.get("video_id") or meta["video_id"] in seen:
            continue
        if not any(analysis.get(d) for d in dims):
            continue
        score = strategy.viral_score(meta.get("views"), meta.get("like_rate"), meta.get("comment_rate"))
        for dim, options in dims.items():
            value = analysis.get(dim)
            if isinstance(value, str) and value and value != "other" and (options is None or value in options):
                _add(state["public"].setdefault(dim, {}), value, 1, score)
        state["seen_public"].append(meta["video_id"])

def _lift(table, value):
    """এই মান থাকলে গড় ভিউ ÷ না থাকলে"""
    n, total = table[value][0], table[value][1]
    rest_n = sum(r[0] for r in table.values()) - n
    rest = sum(r[1] for r in table.values()) - total
    return round((total / n) / (rest / rest_n), 2) if n >= MIN_N and rest_n >= MIN_N and rest > 0 else None

def build(old, records, videos, lessons, now=None, kind="writer"):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    today = now.date().isoformat()
    dims = KINDS[kind][0]
    old = old or {}
    state = {"updated": today, "changed_on": old.get("changed_on"), "videos_used": old.get("videos_used", 0),
             "patterns": {k: dict(v) for k, v in (old.get("patterns") or {}).items()}, "history": list(old.get("history") or []),
             "seen": list(old.get("seen") or []), "seen_public": list(old.get("seen_public") or []),
             "own": {d: {v: list(r) for v, r in t.items()} for d, t in (old.get("own") or {}).items()},
             "public": {d: {v: list(r) for v, r in t.items()} for d, t in (old.get("public") or {}).items()}}
    if old.get("updated") != today:
        _fade(state["own"])
        _fade(state["public"])
    _learn_own(state, dims, records, videos, now)
    _learn_public(state, dims, lessons)
    for table in list(state["own"].values()) + list(state["public"].values()):
        _trim(table)
    state["seen"], state["seen_public"] = state["seen"][-MAX_SEEN:], state["seen_public"][-MAX_SEEN:]

    wanted = []                                                    # (অগ্রাধিকার, দিক, মান, উৎস)
    for dim in dims:
        own, public = state["own"].get(dim, {}), state["public"].get(dim, {})
        winners = {v: x for v in own if v != "other" and (x := _lift(own, v)) and x >= LOCK_RATIO}
        current = state["patterns"].get(dim)
        if current:
            current["locked"] = current["value"] in winners
            if current["locked"]:
                continue
        if winners:
            best, source = max(winners, key=winners.get), "own"
        else:
            good = {v: r[1] / r[0] for v, r in public.items() if r[0] >= MIN_N}
            best, source = (max(good, key=good.get), "public") if good else (None, None)
        if best and (not current or current["value"] != best):
            wanted.append((winners.get(best, 0), dim, best, source))
    if wanted and state["changed_on"] != today:                    # দিনে একটাই
        _, dim, value, source = max(wanted, key=lambda x: x[0])
        before = (state["patterns"].get(dim) or {}).get("value")
        state["patterns"][dim] = {"value": value, "source": source, "since": today, "locked": source == "own"}
        state["history"] = (state["history"] + [{"date": today, "dim": dim, "from": before, "to": value}])[-60:]
        state["changed_on"] = today
    return state

def brief(profile, kind="writer"):
    """প্রম্পটে যাওয়ার ছোট লেখা; আউটপুটের JSON গঠন বদলায় না"""
    dims, title = KINDS[kind]
    parts = [f"{d.replace('_', ' ')}: {p['value']}" + (" (keep, do not drop)" if p.get("locked") else "")
             for d, p in ((profile or {}).get("patterns") or {}).items() if d in dims]
    return (f"{title} (style guidance only; owner notes override it; keep the requested JSON format): "
            + "; ".join(parts) + ".") if parts else ""

def load(store, path, kind):
    return brief(store.safe_get(path, {}), kind) if store.enabled() else ""

def update():
    """learning workflow থেকে; ব্যর্থ হলে আগের প্রোফাইল থাকে"""
    try:
        import data_manager as dm
        from tools import hf_tools as store
        if not store.enabled():
            return
        records = [r for _, r in store.records(limit=200)]
        lessons = [dm.read(n, {}) for n in dm.names("knowledge/lessons")]
        videos = dm.read("data/own/videos.json", {})
        for kind, path in (("writer", FILE), ("visual", VISUAL_FILE)):
            result = build(dm.read(path, {}), records, videos, lessons, kind=kind)
            dm.write(path, result)
            print(brief(result, kind) or f"{kind} profile: যথেষ্ট ডেটা নেই")
    except Exception as e:
        print("Profile update failed:", repr(e))
