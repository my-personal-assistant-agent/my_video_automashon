"""দুটো এলগরিদম, LLM ছাড়া (কোনো কোটা খরচ হয় না)।

১) শেখা (learn) — learning workflow-এ চলে: নিজের আপলোডের আসল ফল থেকে জানে কোন ধরন/দৈর্ঘ্য/মুড ভালো চলে।
   প্রতিটি ভিডিওর নম্বর = নিজের অন্য ভিডিওর তুলনায় অবস্থান (০-১): দেখে ধরে রাখা ৫০%, ভিউ ৩০%, লাইক+কমেন্ট ২০%।
   পুরোনো ফলের ওজন কমে (৪৫ দিনে অর্ধেক), আর কম ডেটায় নম্বর ০.৫-এর দিকে টানা থাকে।

২) ভিডিও তৈরি (choose) — production-এ চলে: Thompson sampling। ভালো ফল দেওয়া ধরন বেশি আসে, কম পরীক্ষিত ধরনও
   মাঝে মাঝে সুযোগ পায়, আর সদ্য বানানো ধরন কিছুটা পিছিয়ে থাকে (একঘেয়েমি ঠেকাতে)।
"""
import os
import datetime, math, random

MODES = ("story", "skit", "jokes_compilation", "explainer", "motivation", "poem", "info")
MOODS = ("romantic", "sad", "motivational", "devotional", "story", "thriller", "funny")
LENGTHS = ("short", "mid", "long")
HOOKS = ("question", "surprising_fact", "myth_bust", "problem", "mistake", "challenge", "comparison")
ANGLES = ("how_it_works", "versus", "myth_vs_fact", "top_list", "what_if", "history", "safety_tip")
ARMS = {"content_mode": MODES, "length": LENGTHS, "mood": MOODS, "hook_type": HOOKS, "angle": ANGLES}
OWN_MIN_VIDEOS = 20     # নতুন চ্যানেল: নিজের এতগুলো ভিডিওর ফল না জমা পর্যন্ত শুধু অন্যদের ভাইরাল ভিডিও থেকে শেখা

WEIGHTS = {"retention": .5, "views": .3, "engagement": .2}
MIN_VIDEOS = 5          # একটা প্ল্যাটফর্মে এর কম হলে তুলনা অর্থহীন
MIN_AGE_DAYS = 2        # এর আগে ফল পাকে না
HALF_LIFE_DAYS = 45.0
PRIOR = 3.0             # ০.৫ মানের কাল্পনিক ৩টা ভিডিও

def bucket(seconds):
    if not isinstance(seconds, (int, float)):
        return None
    return "short" if seconds <= 20 else "mid" if seconds <= 35 else "long"

def _age_days(text, now):
    text = str(text or "")
    for parse in (lambda: datetime.datetime.strptime(text, "%Y%m%d_%H%M%S"),
                  lambda: datetime.datetime.fromisoformat(text.replace("Z", "+00:00").replace("+0000", "+00:00"))):
        try:
            t = parse()
        except ValueError:
            continue
        t = t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)
        return (now - t).total_seconds() / 86400
    return None

def _metrics(v):
    """একটা প্ল্যাটফর্মের সংখ্যা → তুলনার মান। যে সংখ্যা নেই সেটা বাদ (শূন্য ধরা হয় না)"""
    out = {}
    num = lambda k: v.get(k) if isinstance(v.get(k), (int, float)) else None
    views = num("views")
    if views is not None:
        out["views"] = views
    for key in ("avg_watch_percent", "avg_watch_seconds"):
        if num(key) is not None:
            out["retention:" + key] = num(key)
            break
    if views and (num("likes") is not None or num("comments") is not None):
        out["engagement"] = ((num("likes") or 0) + (num("comments") or 0)) / views
    return out

def _rank(x, xs):
    return (sum(y < x for y in xs) + .5 * sum(y == x for y in xs)) / len(xs)

def video_scores(own, now):
    """{"platform:id" (ছোট হাতের platform): 0-1}। own = data/own/videos.json"""
    rows = {}
    for v in own.values():
        age = _age_days(v.get("published"), now)
        if age is not None and age >= MIN_AGE_DAYS:
            rows.setdefault(str(v.get("platform", "")).lower(), []).append((str(v.get("id")), _metrics(v)))
    out = {}
    for platform, videos in rows.items():
        for vid, m in videos:
            parts = {}
            for name, value in m.items():
                peers = [other[name] for _, other in videos if name in other]
                if len(peers) >= MIN_VIDEOS:
                    parts[name.split(":")[0]] = _rank(value, peers)
            total = sum(WEIGHTS[k] for k in parts)
            if total:
                out[f"{platform}:{vid}"] = sum(WEIGHTS[k] * x for k, x in parts.items()) / total
    return out

def features(record):
    brief = record.get("brief") or {}
    return {"content_mode": brief.get("content_mode"), "length": bucket(brief.get("target_seconds")), "mood": record.get("mood"),
            "hook_type": brief.get("hook_type"), "angle": brief.get("angle")}

def learn(records, own, now=None):
    """records = HF records/*.json এর তালিকা; own = researcher-এর data/own/videos.json"""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    scores = video_scores(own or {}, now)
    sums, used = {}, 0
    for rec in records:
        mine = [scores[k] for k in (f"{p.lower()}:{i}" for p, i in (rec.get("ids") or {}).items()) if k in scores]
        if not mine:
            continue
        used += 1
        reward = sum(mine) / len(mine)
        weight = .5 ** (max(_age_days(rec.get("posted_at"), now) or 0, 0) / HALF_LIFE_DAYS)
        for dim, value in features(rec).items():
            if value in ARMS[dim]:
                s = sums.setdefault(dim, {}).setdefault(value, [0.0, 0.0, 0])
                s[0] += weight * reward
                s[1] += weight
                s[2] += 1
    return {"updated": now.date().isoformat(), "videos_used": used, "arms": _arms(sums)}

def viral_score(views, like_rate=0, comment_rate=0):
    """কত মানুষ দেখল (log) + কতজন সাড়া দিল"""
    return math.log10(max(views or 0, 0) + 1) + 20 * (like_rate or 0) + 200 * (comment_rate or 0)

def learn_public(index):
    """অন্যদের ভাইরাল ভিডিওর পাঠের সূচি (knowledge/index.json) থেকে: কোন হুক/ধরন/দৈর্ঘ্য বেশি সাড়া পায়"""
    rows = [r for r in index if isinstance(r, dict) and r.get("views")]
    scores = [viral_score(r["views"], r.get("like_rate"), r.get("comment_rate")) for r in rows]
    sums = {}
    for r, score in zip(rows, scores):
        reward, weight = _rank(score, scores), 1.0 if r.get("depth") == "deep" else .4
        values = {"hook_type": r.get("hook_type"), "angle": r.get("angle"), "length": bucket(r.get("seconds"))}
        for dim, value in values.items():
            if value in ARMS[dim]:
                s = sums.setdefault(dim, {}).setdefault(value, [0.0, 0.0, 0])
                s[0] += weight * reward
                s[1] += weight
                s[2] += 1
    return {"videos_used": len(rows), "arms": _arms(sums)}

def _arms(sums):
    return {dim: {a: {"score": round((s + PRIOR * .5) / (w + PRIOR), 3), "good": round(s, 3), "bad": round(w - s, 3), "videos": n}
                  for a, (s, w, n) in values.items()} for dim, values in sums.items()}

def combine(public, own):
    """প্রধান উৎস অন্যদের ভাইরাল ভিডিও; নিজের যথেষ্ট ভিডিও হলে তার ফলও যোগ"""
    arms = {dim: {a: dict(v) for a, v in values.items()} for dim, values in public.get("arms", {}).items()}
    use_own = own.get("videos_used", 0) >= OWN_MIN_VIDEOS
    if use_own:
        for dim, values in own.get("arms", {}).items():
            for a, v in values.items():
                t = arms.setdefault(dim, {}).setdefault(a, {"good": 0, "bad": 0, "videos": 0})
                for k in ("good", "bad", "videos"):
                    t[k] = round(t[k] + v[k], 3)
                t["score"] = round((t["good"] + PRIOR * .5) / (t["good"] + t["bad"] + PRIOR), 3)
    return {"updated": datetime.date.today().isoformat(), "videos_used": public.get("videos_used", 0) + (own.get("videos_used", 0) if use_own else 0),
            "public_videos": public.get("videos_used", 0), "own_videos_used": own.get("videos_used", 0) if use_own else 0, "arms": arms}

def choose(board, recent=(), rng=None):
    """board = learn() এর ফল (না থাকলে সব সমান সুযোগ); recent = সাম্প্রতিক fingerprint, পুরোনো আগে"""
    rng = rng or random.Random()
    arms = (board or {}).get("arms") or {}
    recent = [r for r in recent if isinstance(r, dict)][-3:]
    seen = [{"content_mode": r.get("content_mode"), "mood": r.get("mood"), "length": bucket(r.get("seconds"))} for r in recent]
    pick = {}
    for dim, choices in ARMS.items():
        def draw(a):
            s = (arms.get(dim) or {}).get(a) or {}
            value = rng.betavariate(1.5 + max(s.get("good", 0), 0), 1.5 + max(s.get("bad", 0), 0))
            if dim not in ("length", "hook_type"):          # দৈর্ঘ্য মাত্র তিনটা, তাই সেখানে একঘেয়েমির শাস্তি নেই
                value *= .5 if seen and seen[-1].get(dim) == a else .8 if any(x.get(dim) == a for x in seen) else 1
            return value
        pick[dim] = max(choices, key=draw)
    pick["videos_learned_from"] = (board or {}).get("videos_used", 0)
    return pick

LENGTH_GUIDE = {"short": "6 scenes of 8-9 words each (about 20 seconds)",
                "mid": "8 scenes of 10-11 words each (about 30 seconds)",
                "long": "10 scenes of 11-13 words each (about 43 seconds)"}

def target_seconds():
    """নাটক/কার্টুন ভিডিওর লক্ষ্য দৈর্ঘ্য (VIDEO_SECONDS, ডিফল্ট ৪ মিনিট)"""
    return min(max(int(os.environ.get("VIDEO_SECONDS") or 240), 20), 450)

def long_target():
    return target_seconds() > 60

def guide(pick):
    """লেখক-এজেন্টের জন্য ছোট নির্দেশনা"""
    if not pick:
        return ""
    return (f"Creative strategy for today (learned from viral videos; owner notes override it): hook type {pick.get('hook_type')}, "
            f"angle {pick.get('angle')}" + ("." if long_target() else f", length {LENGTH_GUIDE[pick['length']]}.")
            + (" " + pick["writer_profile"] if pick.get("writer_profile") else ""))

def script_problem(lines):
    """রেন্ডারের আগে বিনা খরচে মান যাচাই। সমস্যা থাকলে ইংরেজি বিবরণ, নইলে খালি"""
    if not lines:
        return ""
    if len(lines[0].split()) > 10:
        return "the first line is the hook and must be 10 words or fewer"
    norm = [" ".join(x.strip("।?!,. ").split()) for x in lines]
    if len(set(norm)) < len(norm):
        return "two scenes repeat the same line; every line must move the story"
    return ""
