"""রিসার্চার এজেন্ট (LangGraph): শুধু বিকেল ৪টায় (বাংলাদেশ সময়) চলে।

own_videos → public_viral → study → profile
- data/own/videos.json      : আমার অ্যাকাউন্টে ছাড়া ভিডিওর ফল (ভিউ, স্কিপ, গড় দেখার সেকেন্ড, লাইক, কমেন্ট ...)
- data/own/channel.json     : চ্যানেল/পেজের ডেটা
- data/profile.json         : প্রোফাইল, শুধু আমার ভিডিও থেকে
- data/public/viral.json    : অন্যদের ভাইরাল ভিডিওর পাবলিক সংখ্যা
- knowledge/lessons/        : ভিডিও দেখে শেখা (হুক, গল্প বলা, ধরে রাখার কৌশল, কেন দেখে)

শুধু অফিসিয়াল API; স্ক্র্যাপিং নেই। যে সংখ্যা প্ল্যাটফর্ম দেয় না সেটা খালি থাকে, আন্দাজে বসানো হয় না।
"""
import os, datetime, statistics
from typing import TypedDict
import requests
import data_manager as dm
from tools.net import safe, check, graph
from learning import knowledge, channel_report

E = os.environ.get
BD = datetime.timezone(datetime.timedelta(hours=6))
MAX_OWN = int(E("RESEARCH_MAX_OWN") or 100)

def now():
    return datetime.datetime.now(BD)

def due():
    """বিকেল ৪টা (GitHub cron দেরি করে, তাই ৬:৫৯ পর্যন্ত), দিনে একবার"""
    if E("FORCE_RESEARCH") == "1":
        return True
    t = now()
    last = (dm.read("data/research_state.json", {}) or {}).get("date")
    return 16 <= t.hour < 19 and last != t.date().isoformat()

def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

# ---------------- আমার অ্যাকাউন্ট ----------------
def youtube_own():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=E("YOUTUBE_REFRESH_TOKEN"), client_id=E("YOUTUBE_CLIENT_ID"),
                        client_secret=E("YOUTUBE_CLIENT_SECRET"), token_uri="https://oauth2.googleapis.com/token")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
    ch = yt.channels().list(part="snippet,statistics,contentDetails", mine=True).execute()["items"][0]
    channel = {"title": ch["snippet"]["title"], **ch["statistics"]}
    ids, token = [], None
    while len(ids) < MAX_OWN:
        r = yt.playlistItems().list(part="contentDetails", playlistId=ch["contentDetails"]["relatedPlaylists"]["uploads"],
                                    maxResults=50, pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        token = r.get("nextPageToken")
        if not token:
            break
    videos = []
    for k in range(0, len(ids[:MAX_OWN]), 50):
        for v in yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(ids[k:k + 50])).execute()["items"]:
            st = v["statistics"]
            videos.append({"platform": "YouTube", "id": v["id"], "title": v["snippet"]["title"], "published": v["snippet"]["publishedAt"],
                           "duration_s": knowledge.seconds(v["contentDetails"]["duration"]), "views": num(st.get("viewCount")),
                           "likes": num(st.get("likeCount")), "comments": num(st.get("commentCount"))})
    period = {"ids": "channel==MINE", "startDate": "2020-01-01", "endDate": now().date().isoformat()}
    base = "views,averageViewDuration,averageViewPercentage,shares,subscribersGained"
    for v in videos:
        for metrics in ("engagedViews," + base, base):
            try:
                r = ya.reports().query(**period, metrics=metrics, filters=f"video=={v['id']}").execute()
            except Exception as e:
                v["analytics_error"] = safe(e)
                continue
            v.pop("analytics_error", None)
            if r.get("rows"):
                m = dict(zip([c["name"] for c in r["columnHeaders"]], r["rows"][0]))
                v.update({"avg_watch_seconds": m.get("averageViewDuration"), "avg_watch_percent": m.get("averageViewPercentage"),
                          "shares": m.get("shares"), "subscribers_gained": m.get("subscribersGained")})
                if m.get("views") and m.get("engagedViews") is not None:
                    # YouTube "skip rate" দেয় না; শুরুর কয়েক সেকেন্ড পার না করা ভিউ থেকে আন্দাজ
                    v["skip_rate_percent"] = round(100 * max(0, 1 - m["engagedViews"] / m["views"]), 1)
                    v["skip_rate_is_estimate"] = True
            break
    for v in videos[:20]:                                  # দর্শক ধরে রাখার রেখা (নতুন ২০টা)
        try:
            r = ya.reports().query(**period, metrics="audienceWatchRatio", dimensions="elapsedVideoTimeRatio",
                                   filters=f"video=={v['id']}").execute()
            v["retention_curve"] = [[round(a, 2), round(b, 3)] for a, b in (r.get("rows") or [])[::5]]
        except Exception:
            pass
    return videos, channel

def _meta_get(path, **params):
    params["access_token"] = E("FB_PAGE_TOKEN")
    url = path if path.startswith("http") else f"{graph()}/{path}"
    return check(requests.get(url, params=params, timeout=60))

def _insights(data):
    return {d["name"]: (d.get("values") or [{}])[0].get("value") for d in data.get("data", [])}

def instagram_own():
    ig = E("IG_USER_ID")
    channel = _meta_get(ig, fields="username,followers_count,media_count")
    page = _meta_get(f"{ig}/media", fields="id,caption,media_product_type,timestamp,permalink,like_count,comments_count", limit=50)
    rows = page.get("data", [])
    while len(rows) < MAX_OWN and page.get("paging", {}).get("next"):
        page = check(requests.get(page["paging"]["next"], timeout=60))
        rows += page.get("data", [])
    videos = []
    for m in rows[:MAX_OWN]:
        if m.get("media_product_type") != "REELS":
            continue
        v = {"platform": "Instagram", "id": m["id"], "title": (m.get("caption") or "")[:100], "published": m.get("timestamp"),
             "url": m.get("permalink"), "likes": m.get("like_count"), "comments": m.get("comments_count")}
        base = "views,reach,saved,shares,ig_reels_avg_watch_time,ig_reels_video_view_total_time"
        for metric in (base + ",reels_skip_rate", base):
            try:
                x = _insights(_meta_get(f"{m['id']}/insights", metric=metric))
            except Exception as e:
                v["analytics_error"] = safe(e)
                continue
            v.pop("analytics_error", None)
            watch = x.get("ig_reels_avg_watch_time")        # মিলিসেকেন্ডে আসে
            v.update({"views": x.get("views"), "reach": x.get("reach"), "shares": x.get("shares"), "saves": x.get("saved"),
                      "avg_watch_seconds": round(watch / 1000, 1) if watch is not None else None,
                      "skip_rate_percent": x.get("reels_skip_rate")})
            break
        videos.append(v)
    return videos, channel

def facebook_own():
    page = E("FB_PAGE_ID")
    channel = _meta_get(page, fields="name,followers_count,fan_count")
    videos = []
    for m in _meta_get(f"{page}/video_reels", fields="id,description,created_time,permalink_url,length", limit=min(MAX_OWN, 100)).get("data", []):
        v = {"platform": "Facebook", "id": m["id"], "title": (m.get("description") or "")[:100], "published": m.get("created_time"),
             "url": m.get("permalink_url"), "duration_s": m.get("length")}
        try:
            r = _meta_get(m["id"], fields="likes.summary(true).limit(0),comments.summary(true).limit(0)")
            v["likes"] = r.get("likes", {}).get("summary", {}).get("total_count")
            v["comments"] = r.get("comments", {}).get("summary", {}).get("total_count")
        except Exception as e:
            v["engagement_error"] = safe(e)
        try:
            x = _insights(_meta_get(f"{m['id']}/video_insights"))
            v["insights"] = {k: val for k, val in x.items() if isinstance(val, (int, float))}
            v["views"] = x.get("blue_reels_play_count") or x.get("fb_reels_total_plays") or x.get("total_video_views")
            watch = x.get("post_video_avg_time_watched")
            v["avg_watch_seconds"] = round(watch / 1000, 1) if watch is not None else None
        except Exception as e:
            v["analytics_error"] = safe(e)
        videos.append(v)
    return videos, channel

def tiktok_own():
    from tools.upload_tools import tiktok_token
    head = {"Authorization": f"Bearer {tiktok_token()}"}
    fields = "id,title,create_time,duration,view_count,like_count,comment_count,share_count,share_url"
    r = check(requests.post(f"https://open.tiktokapis.com/v2/video/list/?fields={fields}", headers=head, json={"max_count": 20}, timeout=60))
    videos = [{"platform": "TikTok", "id": v["id"], "title": v.get("title", "")[:100], "duration_s": v.get("duration"),
               "published": datetime.datetime.fromtimestamp(v["create_time"], BD).isoformat(), "views": v.get("view_count"),
               "likes": v.get("like_count"), "comments": v.get("comment_count"), "shares": v.get("share_count"), "url": v.get("share_url")}
              for v in r.get("data", {}).get("videos", [])]
    return videos, {}

OWN = {"YouTube": (youtube_own, ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")),
       "Instagram": (instagram_own, ("IG_USER_ID", "FB_PAGE_TOKEN")),
       "Facebook": (facebook_own, ("FB_PAGE_ID", "FB_PAGE_TOKEN")),
       "TikTok": (tiktok_own, ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))}

# ---------------- অন্যদের পাবলিক ডেটা ----------------
def youtube_public():
    api = knowledge.yt()
    ids = []
    try:
        res = api.videos().list(part="id", chart="mostPopular", regionCode="BD", maxResults=25).execute()
        ids += [i["id"] for i in res.get("items", [])]
    except Exception as e:
        print("ট্রেন্ড আনা যায়নি:", safe(e))
    queries = [q.strip() for q in (E("RESEARCH_QUERIES") or "বাংলা টেক এক্সপ্লেইন shorts,কীভাবে কাজ করে বাংলা,অজানা তথ্য বিজ্ঞান বাংলা,how it works explained shorts").split(",")]
    after = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z")
    mine = [x["q"] for x in (dm.read("data/analysis/queries.json", {}) or {}).get("queries", [])]
    for q in (mine[:3] + queries)[:5]:                     # প্রতি সার্চে ১০০ কোটা ইউনিট
        res = api.search().list(part="id", q=q, type="video", videoDuration="short", order="viewCount", publishedAfter=after,
                                regionCode="BD", relevanceLanguage="bn", maxResults=15).execute()
        ids += [i["id"]["videoId"] for i in res.get("items", [])]
    ids = list(dict.fromkeys(ids))
    out = []
    for k in range(0, len(ids), 50):
        out += knowledge.meta(api, ids[k:k + 50])
    return [{"platform": "YouTube", **v} for v in out]

def instagram_public():
    """Business Discovery: শুধু IG_PUBLIC_ACCOUNTS-এ দেওয়া business/creator অ্যাকাউন্টের পাবলিক সংখ্যা"""
    out = []
    for name in filter(None, (x.strip().lstrip("@") for x in (E("IG_PUBLIC_ACCOUNTS") or "").split(","))):
        for extra in (",view_count", ""):
            try:
                r = _meta_get(E("IG_USER_ID"), fields=f"business_discovery.username({name}){{followers_count,media.limit(20)"
                                                      f"{{id,caption,like_count,comments_count,timestamp,permalink,media_product_type{extra}}}}}")
            except Exception as e:
                err = safe(e)
                continue
            for m in r["business_discovery"].get("media", {}).get("data", []):
                if m.get("media_product_type") == "REELS":
                    out.append({"platform": "Instagram", "video_id": m["id"], "channel": name, "title": (m.get("caption") or "")[:100],
                                "views": m.get("view_count"), "likes": m.get("like_count"), "comments": m.get("comments_count"),
                                "url": m.get("permalink"), "published_bd": m.get("timestamp")})
            break
        else:
            print("Instagram পাবলিক ডেটা আনা যায়নি:", name, err)
    return out

# ---------------- গ্রাফ ----------------
class S(TypedDict, total=False):
    errors: list; counts: dict

def own_videos(s):
    saved = dm.read("data/own/videos.json", {}) or {}
    channels = dm.read("data/own/channel.json", {}) or {}
    errors, today = list(s.get("errors", [])), now().date().isoformat()
    for name, (fn, keys) in OWN.items():
        if not all(E(k) for k in keys):
            continue
        try:
            videos, channel = fn()
        except Exception as e:
            errors.append(f"{name}: {safe(e)}")
            continue
        channels[name] = {**channel, "checked": today}
        for v in videos:
            key = f"{name}:{v['id']}"
            old = saved.get(key, {})
            history = [h for h in old.get("history", []) if h["date"] != today]
            history.append({"date": today, "views": v.get("views"), "likes": v.get("likes")})
            # আজ যে সংখ্যা আসেনি সেটার আগের মান থাকে
            saved[key] = {**old, **{k: x for k, x in v.items() if x is not None}, "history": history[-30:], "checked": today}
    dm.write("data/own/videos.json", saved)
    dm.write("data/own/channel.json", channels)
    return {"errors": errors, "counts": {"own": len(saved)}}

def channel(s):
    """চ্যানেলের অ্যানালিটিক্স ও তা থেকে সার্চ-প্রশ্ন"""
    if not all(E(k) for k in OWN["YouTube"][1]):
        return {}
    try:
        channel_report.run()
    except Exception as e:
        return {"errors": s.get("errors", []) + [f"চ্যানেল অ্যানালিটিক্স: {safe(e)}"]}
    return {}

def public_viral(s):
    errors = list(s.get("errors", []))
    old = {f"{v['platform']}:{v['video_id']}": v for v in (dm.read("data/public/viral.json", []) or [])}
    for label, fn, ok in (("YouTube পাবলিক", youtube_public, E("YOUTUBE_REFRESH_TOKEN")),
                          ("Instagram পাবলিক", instagram_public, E("IG_USER_ID") and E("FB_PAGE_TOKEN"))):
        if not ok:
            continue
        try:
            for v in fn():
                key = f"{v['platform']}:{v['video_id']}"
                old[key] = {**v, "first_seen": old.get(key, {}).get("first_seen") or now().date().isoformat()}
        except Exception as e:
            errors.append(f"{label}: {safe(e)}")
    rows = sorted(old.values(), key=lambda v: -(v.get("views_per_day") or v.get("views") or 0))[:300]
    dm.write("data/public/viral.json", rows)
    return {"errors": errors, "counts": {**s.get("counts", {}), "viral": len(rows)}}

def study(s):
    """সেরা নতুন ভাইরাল ভিডিও দেখে শেখা: হুক, গল্প বলা, ধরে রাখার কৌশল, কেন দেখে"""
    try:
        knowledge.run()
    except Exception as e:
        return {"errors": s.get("errors", []) + [f"শেখা: {safe(e)}"]}
    return {}

def _med(rows, key):
    xs = [r[key] for r in rows if isinstance(r.get(key), (int, float))]
    return round(statistics.median(xs), 2) if xs else None

def profile(s):
    videos = list((dm.read("data/own/videos.json", {}) or {}).values())
    prof = {"date": now().date().isoformat(), "channels": dm.read("data/own/channel.json", {}), "platforms": {}}
    for name in sorted({v["platform"] for v in videos}):
        rows = [v for v in videos if v["platform"] == name]
        for v in rows:
            if v.get("views"):
                v["like_rate"] = round((v.get("likes") or 0) / v["views"], 4)
                v["comment_rate"] = round((v.get("comments") or 0) / v["views"], 5)
        ranked = sorted((v for v in rows if v.get("views") is not None), key=lambda v: -v["views"])
        short = lambda v: {k: v.get(k) for k in ("title", "views", "avg_watch_seconds", "skip_rate_percent", "likes", "comments")}
        prof["platforms"][name] = {"videos": len(rows), **{f"median_{k}": _med(rows, k) for k in
                                   ("views", "avg_watch_seconds", "avg_watch_percent", "skip_rate_percent", "like_rate", "comment_rate")},
                                   "best": [short(v) for v in ranked[:5]], "worst": [short(v) for v in ranked[-5:]]}
    dm.write("data/profile.json", prof)
    errors = s.get("errors", [])
    dm.write("data/research_state.json", {"date": now().date().isoformat(), "counts": s.get("counts"), "errors": errors})
    return {}

def build_graph():
    from langgraph.graph import StateGraph, START, END
    g = StateGraph(S)
    for fn in (own_videos, channel, public_viral, study, profile):
        g.add_node(fn.__name__, fn)
    for a, b in ((START, "own_videos"), ("own_videos", "channel"), ("channel", "public_viral"), ("public_viral", "study"), ("study", "profile"), ("profile", END)):
        g.add_edge(a, b)
    return g.compile()

def run():
    if not due():
        print("রিসার্চার: এখন আমার সময় নয় (বিকেল ৪টা)")
        return False
    build_graph().invoke({})
    state = dm.read("data/research_state.json", {})
    from tools.notify_tools import notify
    notify("🔎 রিসার্চ শেষ: " + str(state.get("counts")) + ("\n⚠️ " + "\n".join(state["errors"]) if state.get("errors") else ""))
    return True
