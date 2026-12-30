"""লেখকের প্রোফাইল → knowledge/writer_profile.json (LLM কল নেই)

নিয়ম: ১) প্রতি দিনে বড়জোর একটা প্যাটার্ন বদলায়
      ২) নিজের ভিডিওতে যে প্যাটার্ন থাকলে ভিউ স্পষ্ট বেশি (দুই দলে অন্তত ৫টা করে), সেটা 'locked': বাদ যায় না
এটা মিল (correlation), প্রমাণ নয়; ডেটা উল্টে গেলে lock খুলে যায়।"""
import datetime, statistics
from learning import strategy

FILE = "knowledge/writer_profile.json"
MIN_GROUP, LOCK_RATIO = 5, 1.2
OPTIONS = {   # None = কাস্ট: মান ডেটা থেকে আসে
    "cast": None,
    "conflict": ("food", "money", "competition", "fear", "other"),
    "pace": ("fast", "medium", "slow"),
    "first3s": ("action", "question", "surprise", "danger", "face_closeup", "other"),
    "cut_style": ("on_action", "reaction", "zoom", "hard_cut", "long_take", "other"),
    "text_style": ("caption_only", "speech_bubble", "word_by_word", "big_headline", "other"),
    "sound_hit": ("on_hook", "on_twist", "on_action", "none", "other"),
    "stop_reason": ("curiosity", "emotion", "humor", "conflict", "visual_surprise", "other"),
}
WORDS = {"food": "খাবার খিদে ভাত মিষ্টি চকলেট মাছ রান্না পিঠা আম", "money": "টাকা পয়সা দাম ঋণ বেতন ধার",
         "competition": "প্রতিযোগিতা জিত হার বাজি পরীক্ষা খেলা", "fear": "ভয় ভূত চোর অন্ধকার বিপদ"}
LABEL = {"cast": "character combination (voice types)", "conflict": "conflict type", "pace": "pace",
         "first3s": "first 3 seconds", "cut_style": "cutting", "text_style": "on-screen text",
         "sound_hit": "sound hit placement", "stop_reason": "why viewers stop scrolling"}

def features(plan, seconds=None):
    """নিজের ভিডিওর প্ল্যান থেকে মাপা যায় এমন বৈশিষ্ট্য"""
    scenes = plan.get("scenes") or plan.get("plan") or []
    seconds = seconds or (plan.get("brief") or {}).get("target_seconds")
    voices = {c.get("id"): c.get("voice") or c.get("id") for c in plan.get("characters") or []}
    cast = sorted({str(voices.get(i, i)) for s in scenes for i in s.get("shot") or []})
    text = " ".join(str(s.get("narration_bn", "")) for s in scenes)
    words = [w.strip("।,?!\"'") for w in text.split()]
    hits = {k: sum(w.startswith(x) if len(x) > 2 else w == x for w in words for x in v.split()) for k, v in WORDS.items()}
    top = max(hits, key=hits.get)
    out = {"seconds": seconds, "cast": "+".join(cast) or None, "conflict": top if hits[top] else "other",
           "text_style": "speech_bubble" if any(s.get("bubble") for s in scenes) else "caption_only"}
    if seconds and scenes:
        each = seconds / len(scenes)
        out["pace"] = "fast" if each < 4 else "medium" if each <= 6 else "slow"
    return out

def retention_3s(curve, seconds):
    """curve = [[অনুপাত, দর্শক-অনুপাত]]; ৩ সেকেন্ডের সবচেয়ে কাছের বিন্দু"""
    if not curve or not seconds:
        return None
    return round(float(min(curve, key=lambda r: abs(r[0] - 3 / seconds))[1]), 3)

def own_rows(records, videos, now):
    """[(features, ভিউ ÷ ওই প্ল্যাটফর্মের মধ্যমা, ৩ সেকেন্ড রিটেনশন)]"""
    ripe = {}
    for v in videos.values():
        age = strategy._age_days(v.get("published"), now)
        if age is not None and age >= strategy.MIN_AGE_DAYS and isinstance(v.get("views"), (int, float)):
            ripe[f"{str(v.get('platform', '')).lower()}:{v.get('id')}"] = v["views"]
    medians = {p: statistics.median([x for k, x in ripe.items() if k.startswith(p)]) for p in {k.split(":")[0] + ":" for k in ripe}}
    rows = []
    for rec in records:
        mine = []
        for p, i in (rec.get("ids") or {}).items():
            key = f"{p.lower()}:{i}"
            if key in ripe and medians[p.lower() + ":"]:
                mine.append(ripe[key] / medians[p.lower() + ":"])
        if mine:
            f = rec.get("features") or features(rec)
            rows.append((f, sum(mine) / len(mine), retention_3s(rec.get("retention_curve"), f.get("seconds"))))
    return rows

def evidence(rows, dim):
    """{মান: {videos, lift, retention_3s}}; lift = থাকলে মধ্যমা ভিউ ÷ না থাকলে"""
    out = {}
    for value in {f.get(dim) for f, _, _ in rows} - {None, "other"}:
        yes = [(s, r) for f, s, r in rows if f.get(dim) == value]
        no = [s for f, s, _ in rows if f.get(dim) not in (None, value)]
        held = [r for _, r in yes if r is not None]
        lift = None
        if len(yes) >= MIN_GROUP and len(no) >= MIN_GROUP and statistics.median(no) > 0:
            lift = round(statistics.median([s for s, _ in yes]) / statistics.median(no), 2)
        out[value] = {"videos": len(yes), "lift": lift, "retention_3s": round(statistics.mean(held), 3) if held else None}
    return out

def public_best(lessons, dim):
    """অন্যদের ভাইরাল ভিডিওর পাঠ থেকে: কমপক্ষে ৫টায় আছে এমন মানের মধ্যে সবচেয়ে বেশি সাড়া"""
    scored = [(l.get("analysis", {}).get(dim), strategy.viral_score(l["meta"].get("views"), l["meta"].get("like_rate"),
              l["meta"].get("comment_rate"))) for l in lessons if isinstance(l.get("meta"), dict)]
    groups = {}
    for value, score in scored:
        if value and value != "other" and (OPTIONS[dim] is None or value in OPTIONS[dim]):
            groups.setdefault(value, []).append(score)
    good = {v: statistics.median(s) for v, s in groups.items() if len(s) >= MIN_GROUP}
    return max(good, key=good.get) if good else None

def build(old, records, videos, lessons, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    today = now.date().isoformat()
    rows = own_rows(records, videos, now)
    old = old or {}
    patterns = {k: dict(v) for k, v in (old.get("patterns") or {}).items()}
    proofs = {dim: evidence(rows, dim) for dim in OPTIONS}
    wanted = []                                       # (অগ্রাধিকার, দিক, নতুন মান, উৎস)
    for dim in OPTIONS:
        proof, current = proofs[dim], patterns.get(dim)
        winners = {v: e["lift"] for v, e in proof.items() if e["lift"] and e["lift"] >= LOCK_RATIO}
        if current:
            current["locked"] = current["value"] in winners
            current["evidence"] = proof.get(current["value"])
            if current["locked"]:
                continue
        best = max(winners, key=winners.get) if winners else public_best(lessons, dim)
        if best and (not current or current["value"] != best):
            wanted.append((winners.get(best, 0), dim, best, "own" if winners else "public"))
    changed = old.get("history", [])
    if wanted and old.get("changed_on") != today:     # দিনে একটাই
        _, dim, value, source = max(wanted, key=lambda x: x[0])
        before = (patterns.get(dim) or {}).get("value")
        proof = proofs[dim].get(value)
        patterns[dim] = {"value": value, "source": source, "since": today, "evidence": proof,
                         "locked": bool(source == "own")}
        changed = (changed + [{"date": today, "dim": dim, "from": before, "to": value, "source": source}])[-60:]
        old = {**old, "changed_on": today}
    return {"updated": today, "changed_on": old.get("changed_on"), "videos_used": len(rows),
            "patterns": patterns, "own_evidence": proofs, "history": changed}

def brief(profile):
    """লেখকের প্রম্পটে যাওয়ার ছোট লেখা"""
    patterns = (profile or {}).get("patterns") or {}
    parts = [f"{LABEL[d]}: {p['value']}" + (" (keep, do not drop)" if p.get("locked") else "")
             for d, p in patterns.items() if d in LABEL]
    return ("Writer profile (owner notes override it): " + "; ".join(parts) + ".") if parts else ""

def update():
    """learning workflow থেকে; ব্যর্থ হলে আগের প্রোফাইল থাকে"""
    try:
        import data_manager as dm
        from tools import hf_tools as store
        if not store.enabled():
            return
        records = [r for _, r in store.records(limit=200)]
        lessons = [dm.read(n, {}) for n in dm.names("knowledge/lessons")]
        profile = build(dm.read(FILE, {}), records, dm.read("data/own/videos.json", {}), lessons)
        dm.write(FILE, profile)
        print("Writer profile:", brief(profile) or "যথেষ্ট ডেটা নেই")
    except Exception as e:
        print("Writer profile update failed:", repr(e))
