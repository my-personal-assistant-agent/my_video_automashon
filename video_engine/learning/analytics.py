"""সব প্ল্যাটফর্মের ফল সংগ্রহ, রিপোর্ট আর পরামর্শ"""
import os, json, time, datetime
import requests
from tools import hf_tools as store
from llm import _llm
from tools.net import safe
from tools.net import check
from tools.net import graph
from tools.notify_tools import notify

E = os.environ.get

def youtube(vid):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=E("YOUTUBE_REFRESH_TOKEN"), client_id=E("YOUTUBE_CLIENT_ID"),
                        client_secret=E("YOUTUBE_CLIENT_SECRET"),
                        token_uri="https://oauth2.googleapis.com/token")
    items = build("youtube", "v3", credentials=creds, cache_discovery=False).videos().list(
        part="statistics", id=vid).execute()["items"]
    out = dict(items[0]["statistics"]) if items else {}
    try:
        rep = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False).reports().query(
            ids="channel==MINE", startDate="2026-01-01", endDate=datetime.date.today().isoformat(),
            metrics="estimatedMinutesWatched,averageViewDuration", filters=f"video=={vid}").execute()
        if rep.get("rows"):
            out["minutes_watched"], out["avg_watch_seconds"] = rep["rows"][0]
        geo = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False).reports().query(
            ids="channel==MINE", startDate="2026-01-01", endDate=datetime.date.today().isoformat(),
            metrics="views", dimensions="country", sort="-views", maxResults=5,
            filters=f"video=={vid}").execute()
        out["top_countries"] = geo.get("rows", [])
        curve = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False).reports().query(
            ids="channel==MINE", startDate="2026-01-01", endDate=datetime.date.today().isoformat(),
            metrics="audienceWatchRatio", dimensions="elapsedVideoTimeRatio", filters=f"video=={vid}").execute()
        out["retention_curve"] = curve.get("rows", [])
    except Exception as e:
        out["watch_time_error"] = safe(e)
    return out

def meta(url, **params):
    params["access_token"] = E("FB_PAGE_TOKEN")
    data = check(requests.get(url, params=params, timeout=60))["data"]
    return {d["name"]: d["values"][0]["value"] for d in data}

def facebook(vid):
    return meta(f"{graph()}/{vid}/video_insights")

def instagram(mid):
    return meta(f"{graph()}/{mid}/insights",
                metric="views,reach,likes,comments,saved,shares,"
                       "ig_reels_avg_watch_time,ig_reels_video_view_total_time")

FETCH = {"YouTube": youtube, "Facebook": facebook, "Instagram": instagram}

def run():
    if not store.enabled():
        print("HF_TOKEN/HF_REPO নেই, বিশ্লেষণ বাদ")
        return
    rows = []
    for name, rec in store.records():
        stats = {}
        for platform, vid in rec.get("ids", {}).items():
            try:
                stats[platform] = FETCH[platform](vid)
            except Exception as e:
                stats[platform] = {"error": safe(e)}
        curve = (stats.get("YouTube") or {}).pop("retention_curve", None)      # রিপোর্টের প্রম্পটে যায় না
        if curve:
            rec["retention_curve"] = curve
        rec["stats"] = stats
        rec["checked_at"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
        store.put(name, rec)
        rows.append({k: rec.get(k) for k in ("title", "mood", "format", "brief", "experiment", "review", "judge", "lines", "posted_at", "stats")})
    if not rows:
        print("এখনো কোনো ভিডিও নেই")
        return
    report = _llm(
        "You analyse short-video performance. Use only the numbers given; an error or missing value "
        "means unknown, not zero. Say when data is too small for conclusions. Compare videos marked as experiments with normal ones. Compare each video's judge.total (our pre-upload score) with its real results and say whether the judge is calibrated or over/under-rating. Times ending in "
        "watch_time are milliseconds. Return JSON: summary_bn (Bangla), suggestions (list of "
        "English instructions for the next script), preferred_moods (list), topic_ideas (list, "
        "Bangla). Data: " + json.dumps(rows, ensure_ascii=False))
    report["date"] = datetime.date.today().isoformat()
    store.put(f"reports/{report['date']}.json", report)
    store.put("reports/latest.json", report)
    notify("📊 রিপোর্ট\n\n" + str(report.get("summary_bn", "")))
