"""আপলোডের পরের যাচাই: লেবেল বসেছে কি, প্রসেসিং/প্রত্যাখ্যান/কপিরাইট দাবি আছে কি"""
import os, time, datetime, requests
import store, uploaders

E = os.environ.get

def _yt_service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=E("YOUTUBE_REFRESH_TOKEN"), client_id=E("YOUTUBE_CLIENT_ID"),
                        client_secret=E("YOUTUBE_CLIENT_SECRET"), token_uri="https://oauth2.googleapis.com/token")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)

def youtube(vid, wait=True):
    yt = _yt_service()
    problems = []
    for _ in range(8 if wait else 1):
        items = yt.videos().list(part="status,processingDetails,contentDetails", id=vid).execute().get("items", [])
        if not items:
            return ["ভিডিওটি খুঁজে পাওয়া যাচ্ছে না (মুছে গেছে?)"]
        it = items[0]
        st, pd = it["status"], it.get("processingDetails", {})
        if st.get("uploadStatus") != "uploaded" and pd.get("processingStatus") != "processing":
            break
        time.sleep(60)
    if st.get("uploadStatus") in ("failed", "rejected", "deleted"):
        problems.append(f"আপলোড {st['uploadStatus']}: {st.get('failureReason') or st.get('rejectionReason')}")
    if pd.get("processingStatus") == "failed":
        problems.append(f"প্রসেসিং ব্যর্থ: {pd.get('processingFailureReason')}")
    if it.get("contentDetails", {}).get("licensedContent"):
        problems.append("কপিরাইট দাবির সংকেত: লাইসেন্সপ্রাপ্ত কনটেন্ট হিসেবে চিহ্নিত, মিউজিক দেখুন")
    if it.get("contentDetails", {}).get("regionRestriction"):
        problems.append("কিছু দেশে সীমাবদ্ধ")
    if st.get("containsSyntheticMedia") is not True:      # নিজে ঠিক করার চেষ্টা
        try:
            yt.videos().update(part="status", body={"id": vid, "status": {
                "privacyStatus": st.get("privacyStatus", "public"), "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": True}}).execute()
            problems.append("AI-লেবেল বসেনি, এখন বসিয়ে দেওয়া হলো")
        except Exception as e:
            problems.append("AI-লেবেল বসেনি, ঠিকও করা গেল না: " + uploaders.safe(e))
    return problems

def instagram(mid, wait=True):
    r = requests.get(f"{uploaders.graph()}/{mid}", timeout=30, params={
        "fields": "is_ai_generated,permalink", "access_token": E("FB_PAGE_TOKEN")})
    if not r.ok:
        return [f"Instagram মিডিয়া পড়া যায়নি: {uploaders.safe(r.text[:200])}"]
    j = r.json()
    return [] if j.get("is_ai_generated") in (True, "true") else ["Instagram-এ AI info লেবেল দেখা যাচ্ছে না"]

def facebook(vid, wait=True):
    r = requests.get(f"{uploaders.graph()}/{vid}", timeout=30, params={
        "fields": "status", "access_token": E("FB_PAGE_TOKEN")})
    if not r.ok:
        return [f"Facebook ভিডিও পড়া যায়নি: {uploaders.safe(r.text[:200])}"]
    s = (r.json().get("status") or {}).get("video_status")
    return [] if s in (None, "ready", "processing", "upload_complete") else [f"Facebook ভিডিও অবস্থা: {s}"]

CHECK = {"YouTube": youtube, "Instagram": instagram, "Facebook": facebook}

def verify(ids, wait=True):
    out = {}
    for platform, vid in ids.items():
        if platform in CHECK and vid:
            try:
                out[platform] = CHECK[platform](vid, wait)
            except Exception as e:
                out[platform] = [f"যাচাই চলেনি: {uploaders.safe(e)}"]
    return out

MANUAL = ["TikTok: ইনবক্স-আপলোডে API দিয়ে AI-লেবেল দেওয়া যায় না; অ্যাপে Post চাপার সময় 'AI-generated content' অন করুন"]

def watch_recent(hours=72):
    """বিকেলের রানে: গত ৩ দিনের ভিডিও আবার দেখা, সমস্যা হলে Telegram-এ জানানো"""
    if not store.enabled():
        return
    cutoff = (datetime.datetime.utcnow() - datetime.timedelta(hours=hours)).strftime("%Y%m%d")
    alerts = []
    for name, rec in store.records(limit=10):
        if rec.get("posted_at", "")[:8] < cutoff:
            continue
        for platform, probs in verify(rec.get("ids", {}), wait=False).items():
            alerts += [f"{rec.get('title')} · {platform}: {p}" for p in probs]
    if alerts:
        uploaders.notify("🚨 অ্যাকাউন্ট যাচাইয়ে সমস্যা:\n" + "\n".join(alerts))
