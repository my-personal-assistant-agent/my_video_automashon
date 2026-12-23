import os, re, time, requests

E = os.environ.get
IDS = {}
TT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".tiktok_refresh")

def safe(err):
    """এরর মেসেজ থেকে টোকেন লুকানো"""
    s = re.sub(r"(access_token|key)=[^&\s]+", r"\1=***", str(err))
    return re.sub(r"/bot[^/\s]+", "/bot***", s)[:400]

def check(r):
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r.json()

def youtube(path, title, caption, tags):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(None, refresh_token=E("YOUTUBE_REFRESH_TOKEN"),
                        client_id=E("YOUTUBE_CLIENT_ID"), client_secret=E("YOUTUBE_CLIENT_SECRET"),
                        token_uri="https://oauth2.googleapis.com/token")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    req = yt.videos().insert(
        part="snippet,status",
        body={"snippet": {"title": title[:100], "description": caption,
                          "tags": tags, "categoryId": "1"},
              "status": {"privacyStatus": E("YOUTUBE_PRIVACY") or "public",
                         "selfDeclaredMadeForKids": False,
                         "containsSyntheticMedia": True}},   # "altered or synthetic content" টিক
        media_body=MediaFileUpload(path, chunksize=-1, resumable=True))
    res = None
    while res is None:
        _, res = req.next_chunk(num_retries=3)
    IDS["YouTube"] = res["id"]
    return f"https://youtube.com/shorts/{res['id']}"

def graph():
    return f"https://graph.facebook.com/{E('META_API_VERSION') or 'v26.0'}"

def rupload(url, path, token):
    with open(path, "rb") as f:
        check(requests.post(url, data=f, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0",
            "file_size": str(os.path.getsize(path))}))

def facebook(path, title, caption, tags):
    url, token = f"{graph()}/{E('FB_PAGE_ID')}/video_reels", E("FB_PAGE_TOKEN")
    s = check(requests.post(url, data={"upload_phase": "start", "access_token": token}, timeout=60))
    rupload(s["upload_url"], path, token)
    data = {"upload_phase": "finish", "video_id": s["video_id"], "video_state": "PUBLISHED",
            "title": title, "description": caption, "access_token": token}
    note = "AI লেবেল চাওয়া হয়েছে"
    try:      # Reels-এর AI লেবেল প্যারামিটার (তৃতীয় পক্ষের নথি অনুযায়ী); না নিলে লেবেল ছাড়া পাঠানো হয়
        check(requests.post(url, data={**data, "facebook_is_ai_generated": "true"}, timeout=120))
    except RuntimeError as e:
        if "HTTP 4" not in str(e):
            raise
        check(requests.post(url, data=data, timeout=120))
        note = "AI লেবেল বসেনি, অ্যাপে নিজে চালু করুন"
    IDS["Facebook"] = s["video_id"]
    return f"পাঠানো হয়েছে, Facebook প্রসেস করছে (video id {s['video_id']}; {note})"

def instagram(path, title, caption, tags):
    ig, token = E("IG_USER_ID"), E("FB_PAGE_TOKEN")
    c = check(requests.post(f"{graph()}/{ig}/media", data={
        "media_type": "REELS", "upload_type": "resumable",
        "caption": f"{title}\n\n{caption}"[:2200], "is_ai_generated": "true",
        "access_token": token}, timeout=60))
    rupload(c["uri"], path, token)
    for _ in range(40):
        st = check(requests.get(f"{graph()}/{c['id']}", timeout=30,
                                params={"fields": "status_code", "access_token": token}))
        if st["status_code"] == "FINISHED":
            break
        if st["status_code"] in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"প্রসেসিং {st['status_code']}")
        time.sleep(15)
    else:
        raise RuntimeError("প্রসেসিং টাইমআউট")
    p = check(requests.post(f"{graph()}/{ig}/media_publish", timeout=60,
                            data={"creation_id": c["id"], "access_token": token}))
    IDS["Instagram"] = p["id"]
    return f"পাবলিশ হয়েছে (media id {p['id']})"

def tiktok(path, title, caption, tags):
    import store
    refresh = E("TIKTOK_REFRESH_TOKEN")
    try:
        if store.enabled():
            refresh = store.get("state/tiktok.json")["refresh"]
        elif os.path.exists(TT_FILE):
            refresh = open(TT_FILE).read().strip()
    except Exception:
        pass
    tok = check(requests.post("https://open.tiktokapis.com/v2/oauth/token/", timeout=60, data={
        "client_key": E("TIKTOK_CLIENT_KEY"), "client_secret": E("TIKTOK_CLIENT_SECRET"),
        "grant_type": "refresh_token", "refresh_token": refresh}))
    if "access_token" not in tok:
        raise RuntimeError(tok.get("error_description", "টোকেন রিফ্রেশ ব্যর্থ"))
    if store.enabled():             # TikTok নতুন refresh token দিলে ব্যক্তিগত dataset-এ সেভ
        store.put("state/tiktok.json", {"refresh": tok["refresh_token"]})
    else:
        with open(TT_FILE, "w") as f:
            f.write(tok["refresh_token"])
        os.chmod(TT_FILE, 0o600)
    size = os.path.getsize(path)
    if size > 64_000_000:
        raise RuntimeError("ভিডিও ৬৪MB-এর বড়")
    init = check(requests.post(
        "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/", timeout=60,
        headers={"Authorization": f"Bearer {tok['access_token']}"},
        json={"source_info": {"source": "FILE_UPLOAD", "video_size": size,
                              "chunk_size": size, "total_chunk_count": 1}}))
    with open(path, "rb") as f:
        r = requests.put(init["data"]["upload_url"], data=f, timeout=600, headers={
            "Content-Type": "video/mp4", "Content-Range": f"bytes 0-{size - 1}/{size}"})
    r.raise_for_status()
    return "ইনবক্সে পাঠানো হয়েছে; TikTok অ্যাপে গিয়ে Post চাপুন"

PLATFORMS = [
    ("YouTube", youtube, ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"]),
    ("Facebook", facebook, ["FB_PAGE_ID", "FB_PAGE_TOKEN"]),
    ("Instagram", instagram, ["IG_USER_ID", "FB_PAGE_TOKEN"]),
    ("TikTok", tiktok, ["TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"]),
]

OPTIONAL = {"TikTok"}   # এটা ফেল করলেও কাজ সম্পূর্ণ ধরা হবে

def make_caption(data):
    tags = []
    for t in data.get("hashtags", []) + ["Shorts", "Reels", "বাংলাকার্টুন"]:
        t = "".join(str(t).replace("#", "").split())
        if t and t not in tags:
            tags.append(t)
    credits = [c for c in ((data.get("music") or {}).get("credit"), (data.get("ambience") or {}).get("credit")) if c]
    extra = "".join(f"\n🎵 {c}" for c in credits)
    note = "\n\nএই ভিডিওটি AI দিয়ে তৈরি।"   # সব প্ল্যাটফর্মে লিখিত প্রকাশ (API-তে লেবেল না থাকলেও)
    return f"{data.get('description', '')}{note}{extra}\n\n" + " ".join("#" + t for t in tags), tags

def publish_all(path, data, status, save):
    caption, tags = make_caption(data)
    complete, report = True, []
    for name, fn, keys in PLATFORMS:
        if not all(E(k) for k in keys):
            report.append(f"⏭️ {name}: সেট করা নেই")
            continue
        old = status.get(name)
        if old and old.startswith("done:"):
            report.append(f"✅ {name}: {old[5:]}")
            continue
        if old == "unknown":   # ডাবল পোস্ট এড়াতে আবার পাঠানো হবে না
            report.append(f"⚠️ {name}: ফল অনিশ্চিত, অ্যাপে গিয়ে দেখুন")
            continue
        status[name] = "unknown"
        save()
        try:
            result = fn(path, data["title"], caption, tags)
            status[name] = "done:" + result
            status["id_" + name] = IDS.get(name)
            report.append(f"✅ {name}: {result}")
        except (requests.RequestException, OSError) as e:
            report.append(f"⚠️ {name}: সংযোগ সমস্যা, অ্যাপে গিয়ে দেখুন ({safe(e)})")
        except Exception as e:
            status[name] = "failed"
            report.append(f"❌ {name}: {safe(e)}")
            if name not in OPTIONAL:
                complete = False
        save()
    return complete, report

def _telegram(message, video=None):
    token, chat = E("TELEGRAM_BOT_TOKEN"), E("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return
    base = f"https://api.telegram.org/bot{token}"
    try:
        check(requests.post(f"{base}/sendMessage", timeout=30,
                            data={"chat_id": chat, "text": message[:4000]}))
        if video and os.path.getsize(video) < 50_000_000:
            with open(video, "rb") as f:
                check(requests.post(f"{base}/sendVideo", data={"chat_id": chat},
                                    files={"video": f}, timeout=300))
    except Exception as e:
        print("Telegram:", safe(e))

def notify(message, video=None):
    """রিপোর্ট: Telegram + (MESSENGER_PSID দেওয়া থাকলে) Facebook Messenger; ভিডিও শুধু Telegram-এ"""
    print(message)
    _telegram(message, video)
    try:
        import messenger
        messenger.send(message)
    except Exception as e:
        print("Messenger:", safe(e))
