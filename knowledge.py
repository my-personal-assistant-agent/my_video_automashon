"""শেখা: ভিডিওর তথ্য সংগ্রহ, গভীর বিশ্লেষণ, সূচি, প্রয়োজনমতো তুলে আনা, প্লেবুক গঠন"""
import os, re, json, math, datetime
import providers, store, uploaders

E = os.environ.get
BASE = os.path.dirname(os.path.abspath(__file__))
BD = datetime.timedelta(hours=6)

def yt():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=E("YOUTUBE_REFRESH_TOKEN"), client_id=E("YOUTUBE_CLIENT_ID"),
                        client_secret=E("YOUTUBE_CLIENT_SECRET"),
                        token_uri="https://oauth2.googleapis.com/token")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)

def seconds(iso):
    m = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0) if m else 999

# ---------- প্লেবুক (ছোট ও পরিশোধিত স্মৃতি) ----------
def load_playbook():
    try:
        if store.enabled():
            return store.get("knowledge/playbook.json")
    except Exception as e:
        print("playbook পড়া যায়নি:", type(e).__name__)
    with open(os.path.join(BASE, "seed_playbook.json"), encoding="utf-8") as f:
        return json.load(f)

def playbook_for(brief):
    """পুরো প্লেবুক নয়, শুধু এই ভিডিওর ধরন ও উপলক্ষের অংশ"""
    pb = load_playbook()
    occ = brief.get("occasion") or ""
    return {"general": pb.get("general"), "this_content_mode": pb.get("by_mode", {}).get(brief.get("content_mode")),
            "this_occasion": next((v for k, v in pb.get("occasions", {}).items() if occ and k in occ), None),
            "timing": pb.get("timing")}

# ---------- চলতি ধারা ----------
def trending(limit=12):
    try:
        res = yt().videos().list(part="snippet", chart="mostPopular", regionCode="BD", maxResults=limit).execute()
        return [i["snippet"]["title"] for i in res.get("items", [])]
    except Exception as e:
        print("ট্রেন্ড আনা যায়নি:", uploaders.safe(e))
        return []

# ---------- ডেটা সংগ্রহ ও বিশ্লেষণ ----------
def discover(playbook, occasions):
    queries = providers.gemini_json(
        "Propose 4 YouTube search queries (Bangla, max 5 words each) that surface currently popular Bangla "
        "vertical short videos. Mix: evergreen emotional stories, cartoon explainers, jokes, poems, and "
        f"anything tied to these upcoming occasions: {json.dumps(occasions, ensure_ascii=False)}. "
        'Return JSON {"queries": [...]}')["queries"][:4]
    api, ids = yt(), []
    after = (datetime.datetime.utcnow() - datetime.timedelta(days=45)).strftime("%Y-%m-%dT00:00:00Z")
    for q in queries:
        res = api.search().list(part="id", q=q, type="video", videoDuration="short", order="viewCount",
                                publishedAfter=after, regionCode="BD", relevanceLanguage="bn",
                                maxResults=10).execute()
        ids += [i["id"]["videoId"] for i in res.get("items", [])]
    return list(dict.fromkeys(ids))

def meta(api, ids):
    out = []
    for i in api.videos().list(part="snippet,statistics,contentDetails", id=",".join(ids)).execute()["items"]:
        st, sn = i["statistics"], i["snippet"]
        if seconds(i["contentDetails"]["duration"]) > 70:
            continue
        pub = datetime.datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00")).replace(tzinfo=None)
        age = max((datetime.datetime.utcnow() - pub).days, 1)
        views, likes, com = (int(st.get(k, 0)) for k in ("viewCount", "likeCount", "commentCount"))
        local = pub + BD
        out.append({"video_id": i["id"], "channel": sn["channelTitle"], "title": sn["title"],
                    "published_bd": local.strftime("%Y-%m-%d %H:00 %A"), "age_days": age, "views": views,
                    "likes": likes, "comments": com, "views_per_day": round(views / age),
                    "like_rate": round(likes / max(views, 1), 4), "comment_rate": round(com / max(views, 1), 5),
                    "duration_s": seconds(i["contentDetails"]["duration"])})
    return out

def top_comments(api, vid):
    try:
        res = api.commentThreads().list(part="snippet", videoId=vid, order="relevance", maxResults=5,
                                        textFormat="plainText").execute()
        return [c["snippet"]["topLevelComment"]["snippet"]["textDisplay"][:160] for c in res.get("items", [])]
    except Exception:
        return []

LESSON = """Return JSON:
{content_mode: one of jokes_compilation|explainer|story|poem|skit|motivation|info|other,
 topic, keywords: [up to 5 short words], occasion: string or "",
 evergreen: {is_evergreen: bool, reason},
 hook: {first_3s_visual, first_3s_words_style, technique, promise_to_viewer, why_viewer_stays},
 middle: {what_is_said, how_it_is_said, techniques: []},
 ending: {technique, how_it_ends, last_line_type, call_to_action},
 story_type, intended_message,
 music: {genre, tempo, loudness_relative_to_voice, mood},
 voice: {gender, pace, emotional_arc: [{at_seconds, emotion, pace, pitch}]},
 visuals: {footage_per_situation, cut_every_seconds, style, caption_style},
 audience_guess: {language, likely_region, why},
 comment_insight: one line based on the comments given,
 why_it_works, weaknesses: [], reusable_rules: [3-5 imperative rules], novelty_ideas: [2 fresh variations]}
Describe WHY it works as reusable craft. Never retell or copy the script."""

def study(m, comments):
    lesson = providers.gemini_json(
        f"Watch this short video. Known data: {json.dumps(m, ensure_ascii=False)}. Top comments: "
        f"{json.dumps(comments, ensure_ascii=False)}.\n{LESSON}",
        parts=[{"file_data": {"file_uri": f"https://www.youtube.com/watch?v={m['video_id']}"}}],
        model=providers.vision_model())
    return {"meta": m, "comments": comments, "analysis": lesson}

def index_row(l):
    m, a = l["meta"], l["analysis"]
    emotions = sorted({str(x.get("emotion", "")).lower() for x in a.get("voice", {}).get("emotional_arc", []) if x.get("emotion")})
    dur = m["duration_s"]
    return {"id": m["video_id"], "mode": a.get("content_mode", "other"), "occasion": a.get("occasion", ""),
            "keywords": [str(k).lower() for k in a.get("keywords", [])], "emotions": emotions,
            "bucket": "short" if dur <= 20 else "mid" if dur <= 35 else "long", "channel": m["channel"],
            "published": m["published_bd"], "score": round(math.log10(m["views_per_day"] + 1) + 5 * m["like_rate"], 2)}

def compact(l):
    a, m = l["analysis"], l["meta"]
    pick = {"mode": a.get("content_mode"), "dur": m["duration_s"], "views_per_day": m["views_per_day"],
            "published": m["published_bd"], "evergreen": a.get("evergreen"), "hook": a.get("hook"),
            "middle": a.get("middle"), "ending": a.get("ending"), "voice": a.get("voice"),
            "music": a.get("music"), "visuals": a.get("visuals"), "comment_insight": a.get("comment_insight"),
            "why_it_works": a.get("why_it_works"), "rules": a.get("reusable_rules")}
    return json.dumps(pick, ensure_ascii=False)[:1100]

def get_index():
    try:
        return store.get("knowledge/index.json")
    except Exception:
        return []

def retrieve(brief, k=5):
    """পুরো ভাণ্ডার নয়; এই ভিডিওর সাথে মেলে এমন সেরা k টা পাঠ"""
    if not store.enabled():
        return []
    words = {w.lower() for w in re.findall(r"\w+", " ".join([brief.get("topic", "")] + brief.get("keywords", [])))}
    want = "short" if brief.get("target_seconds", 30) <= 20 else "mid" if brief.get("target_seconds", 30) <= 35 else "long"
    ranked = []
    for r in get_index():
        s = r["score"] + (3 if r["mode"] == brief.get("content_mode") else 0) + (1 if r["bucket"] == want else 0)
        occ = brief.get("occasion") or ""
        s += 3 if occ and r.get("occasion") and (occ in r["occasion"] or r["occasion"] in occ) else 0
        s += 1.5 * len(words & set(r["keywords"]))
        ranked.append((s, r))
    chosen, per = [], {}
    for s, r in sorted(ranked, key=lambda x: -x[0]):
        if per.get(r["channel"], 0) < 2:
            per[r["channel"]] = per.get(r["channel"], 0) + 1
            chosen.append(r)
        if len(chosen) == k:
            break
    out = []
    for r in chosen:
        try:
            out.append(compact(store.get(f"knowledge/lessons/{r['id']}.json")))
        except Exception:
            pass
    return out

def synthesize(index):
    """অনেক পাঠ থেকে প্লেবুক: কেমন শুরু, মাঝে কী, শেষ কীভাবে, কত সেকেন্ড, কণ্ঠ, ছবি, সময়"""
    modes = {}
    for r in sorted(index, key=lambda r: -r["score"]):
        modes.setdefault(r["mode"], []).append(r)
    digest = {}
    for mode, rows in modes.items():
        top = []
        for r in rows[:6]:
            try:
                top.append(compact(store.get(f"knowledge/lessons/{r['id']}.json")))
            except Exception:
                pass
        digest[mode] = {"count": len(rows), "top": top,
                        "publish_times": [r["published"] for r in rows[:15]], "occasions": [r["occasion"] for r in rows if r["occasion"]][:10]}
    old = load_playbook()
    new = providers.gemini_json(
        "Rebuild our short-video playbook from these studied videos and our own results. Different creators "
        "start, tell and end differently; find what is common among the strongest and where variety is fine. "
        "Keep proven rules, drop weak ones. Return JSON: {general: {principles: [max 15], avoid: []}, "
        "by_mode: {<mode>: {hooks: [patterns and when to use each], middle: [what to say and how much], "
        "endings: [how to end and what to leave unsaid], length_seconds: string, voice: string (pace and "
        "emotion changes, gradual vs sudden), music: string, visuals: string (when to change pictures, "
        "what suits what), evergreen_or_timely: string}}, occasions: {<occasion name>: what works}, "
        "timing: string (which hours/days/seasons fit which content, only if the data supports it), "
        "hook_patterns: [abstract]}. Patterns only, never scripts. Keep each string under 300 characters.\n"
        f"Current playbook: {json.dumps(old, ensure_ascii=False)}\nStudied data: {json.dumps(digest, ensure_ascii=False)}\n"
        f"Our latest report: {json.dumps(store.latest_report(), ensure_ascii=False)}")
    assert "general" in new and "by_mode" in new
    new["updated"] = datetime.date.today().isoformat()
    store.put(f"knowledge/history/{new['updated']}.json", old)
    store.put("knowledge/playbook.json", new)

def run():
    if not store.enabled():
        return
    import calendar_info
    api = yt()
    index = get_index()
    known = {r["id"] for r in index}
    ids = []
    try:
        ids = discover(load_playbook(), calendar_info.upcoming(days=30))
    except Exception as e:
        print("খোঁজা ব্যর্থ:", uploaders.safe(e))
    path = os.path.join(BASE, "references.txt")
    if os.path.exists(path):
        ids += re.findall(r"(?:v=|shorts/|youtu\.be/)([\w-]{11})", open(path, encoding="utf-8").read())
    ids = [i for i in dict.fromkeys(ids) if i not in known]
    items = sorted(meta(api, ids[:40]) if ids else [], key=lambda m: -m["views_per_day"])[:4]
    added = 0
    for m in items:
        try:
            lesson = study(m, top_comments(api, m["video_id"]))
            store.put(f"knowledge/lessons/{m['video_id']}.json", lesson)
            index.append(index_row(lesson))
            added += 1
        except Exception as e:
            print("বিশ্লেষণ ব্যর্থ", m["video_id"], uploaders.safe(e))
    if added:
        store.put("knowledge/index.json", index)
        synthesize(index)
        uploaders.notify(f"🧠 {added}টা নতুন ভিডিও দেখে শেখা হলো; মোট পাঠ {len(index)}টা।")
