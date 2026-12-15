"""প্ল্যাটফর্মে চলা ভিডিও দেখে শেখা: ভিডিও ধরন বিশ্লেষণ, পাঠ জমানো, প্লেবুক হালনাগাদ"""
import os, re, json, time, datetime
import providers, store, agent, uploaders

E = os.environ.get
BASE = os.path.dirname(os.path.abspath(__file__))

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

def discover(playbook, limit=3):
    """চলতি জনপ্রিয় বাংলা শর্ট খুঁজে বের করা"""
    queries = providers.gemini_json(
        "Propose 3 YouTube search queries (Bangla, max 5 words each) that would surface currently "
        "popular Bangla vertical short videos in our niches: emotional poems, relatable stories, "
        "cartoon explainers. Playbook: " + json.dumps(playbook, ensure_ascii=False) +
        ' Return JSON {"queries": [...]}')["queries"][:3]
    api, ids = yt(), []
    after = (datetime.datetime.utcnow() - datetime.timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z")
    for q in queries:
        res = api.search().list(part="id", q=q, type="video", videoDuration="short", order="viewCount",
                                publishedAfter=after, regionCode="BD", relevanceLanguage="bn",
                                maxResults=10).execute()
        ids += [i["id"]["videoId"] for i in res.get("items", [])]
    items = api.videos().list(part="statistics,contentDetails", id=",".join(dict.fromkeys(ids))).execute()["items"]
    items = [i for i in items if seconds(i["contentDetails"]["duration"]) <= 70]
    items.sort(key=lambda i: int(i["statistics"].get("viewCount", 0)), reverse=True)
    return [(i["id"], int(i["statistics"].get("viewCount", 0))) for i in items]

def study(vid, views):
    """Gemini ভিডিওটা সরাসরি 'দেখে' শুধু কৌশল লিখে রাখে, বিষয়বস্তু কপি নয়"""
    return providers.gemini_json(
        "Watch this short video and describe WHY it holds attention, as reusable craft. Do not copy or "
        "retell its script. Return JSON: {language, format, hook_type, hook_seconds, structure (list of "
        "beats), scene_count, avg_scene_seconds, visual_style, caption_style, audio_and_voice, "
        "retention_tricks (list), twist_or_payoff, weaknesses (list), reusable_rules (list of 3-5 "
        "short imperative rules)}",
        parts=[{"file_data": {"file_uri": f"https://www.youtube.com/watch?v={vid}"}}],
        model=providers.vision_model()) | {"video_id": vid, "views": views}

def run():
    if not store.enabled():
        return
    playbook = agent.playbook()
    try:
        studied = store.get("knowledge/studied.json")
    except Exception:
        studied = []
    todo = []
    try:
        todo = [c for c in discover(playbook) if c[0] not in studied][:3]
    except Exception as e:
        print("খোঁজা ব্যর্থ:", uploaders.safe(e))
    path = os.path.join(BASE, "references.txt")   # ঐচ্ছিক: নিজের পছন্দের লিংক
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            m = re.search(r"(?:v=|shorts/|youtu\.be/)([\w-]{11})", line)
            if m and m.group(1) not in studied:
                todo.append((m.group(1), 0))
    lessons = []
    for vid, views in todo[:5]:
        try:
            lesson = study(vid, views)
            store.put(f"knowledge/lessons/{vid}.json", lesson)
            lessons.append(lesson)
            studied.append(vid)
        except Exception as e:
            print("বিশ্লেষণ ব্যর্থ", vid, uploaders.safe(e))
    if not lessons:
        return
    report = store.latest_report()
    new = providers.gemini_json(
        "Update our video-making playbook. Merge the new lessons into it: keep what is proven, add "
        "new reusable rules, remove contradictions and weak rules, keep at most 25 principles, keep "
        "the same JSON shape (principles, formats{explainer,poem}, avoid) and add a 'hooks' list of "
        "abstract hook patterns. Never store scripts or lines from studied videos, only patterns.\n"
        f"Current playbook: {json.dumps(playbook, ensure_ascii=False)}\n"
        f"New lessons: {json.dumps(lessons, ensure_ascii=False)}\n"
        f"Our own latest performance report: {json.dumps(report, ensure_ascii=False)}")
    assert "principles" in new and "formats" in new
    new["updated"] = datetime.date.today().isoformat()
    store.put(f"knowledge/history/{new['updated']}.json", playbook)
    store.put("knowledge/playbook.json", new)
    store.put("knowledge/studied.json", studied[-300:])
    uploaders.notify(f"🧠 {len(lessons)}টা ভিডিও দেখে প্লেবুক হালনাগাদ হয়েছে।")
