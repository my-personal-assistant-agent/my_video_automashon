"""অনলাইন থেকে কপিরাইট-মুক্ত মিউজিক ও পরিবেশের শব্দ খোঁজা (Openverse), নামানো, শুনে বাছা"""
import os, base64, subprocess, requests
from langchain_core.tools import tool
from llm import _llm, vision_model
from tools.net import safe

# ---------- কপিরাইট-মুক্ত ট্র্যাক ----------
def _search(query, allow_by, category="music", min_s=35):
    lic = "cc0,pdm" + (",by" if allow_by else "")
    r = requests.get("https://api.openverse.org/v1/audio/", timeout=30,
                     params={"q": query, "license": lic, "category": category, "page_size": 15},
                     headers={"User-Agent": "bangla-shorts-agent/1.0"})
    r.raise_for_status()
    out = []
    for x in r.json().get("results", []):
        dur = (x.get("duration") or 0) / 1000
        if x.get("url") and dur >= min_s and (x.get("filetype") or "mp3") in ("mp3", "ogg", "wav", "mpeg"):
            out.append(x)
    return out

def _download(item, folder, n):
    raw = os.path.join(folder, f"cand{n}.raw")
    with requests.get(item["url"], timeout=60, stream=True) as r:
        r.raise_for_status()
        size = 0
        with open(raw, "wb") as f:
            for chunk in r.iter_content(65536):
                size += len(chunk)
                if size > 15_000_000:
                    raise RuntimeError("বড় ফাইল")
                f.write(chunk)
    out = os.path.join(folder, f"cand{n}.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-t", "75", "-vn", "-ar", "44100", "-ac", "2",
                    "-b:a", "128k", out], check=True)
    os.remove(raw)
    return out

def fetch(plan, folder, avoid=()):
    """খুঁজে, নামিয়ে, Gemini দিয়ে শুনে সেরাটা বাছে; না পেলে synth-এ ফিরে যায়"""
    m = plan.setdefault("music", {"choice": "synth"})
    if m.get("choice") != "library":
        return plan
    allow_by = os.environ.get("MUSIC_ALLOW_BY") == "1"
    try:
        items = [x for x in _search(m.get("query") or plan.get("mood", "calm"), allow_by) if x["url"] not in avoid][:3]
        cands = []
        for n, it in enumerate(items):
            try:
                cands.append((it, _download(it, folder, n)))
            except Exception as e:
                print("ট্র্যাক নামেনি:", type(e).__name__)
        if not cands:
            raise RuntimeError("প্রার্থী নেই")
        parts = []
        for n, (it, path) in enumerate(cands):
            parts += [{"text": f"Track {n}: {it.get('title')}"},
                      {"inline_data": {"mime_type": "audio/mpeg", "data": base64.b64encode(open(path, "rb").read()).decode()}}]
        pick = _llm(
            f"Listen to these candidate backing tracks for a Bangla narrated short ({plan.get('mood')} mood, "
            f"feeling: {plan.get('audience_feeling')}). Prefer instrumental, calm enough to sit under speech, "
            "no abrupt changes, no vocals that would clash with the narrator. Return JSON {pick: index or -1 if "
            "none is good enough, reason}.", parts=parts, model=vision_model())
        i = pick.get("pick", -1)
        if not isinstance(i, int) or not 0 <= i < len(cands):
            raise RuntimeError("কোনোটাই মানানসই নয়: " + str(pick.get("reason", ""))[:80])
        it, path = cands[i]
        lic = it.get("license", "")
        m.update({"path": path, "title": it.get("title"), "creator": it.get("creator"), "license": lic,
                  "source_url": it.get("foreign_landing_url") or it["url"], "url": it["url"],
                  "credit": (f'Music: "{it.get("title")}" by {it.get("creator")} ({lic.upper()} {it.get("license_version", "")}) '
                             f'{it.get("foreign_landing_url", "")}').strip() if lic == "by" else ""})
    except Exception as e:
        print("লাইব্রেরি মিউজিক হয়নি, ফিরে যাচ্ছি:", safe(e))
        m.update({"choice": "synth", "path": None, "fallback_reason": safe(e)})
    return plan

def fetch_ambience(plan, folder, avoid=()):
    """পরিবেশের শব্দ (বৃষ্টি, পাখি, ঝিঁঝি...): কপিরাইট-মুক্ত খুঁজে, শুনে বাছা"""
    a = plan.get("ambience")
    if not a or not a.get("query"):
        plan["ambience"] = None
        return plan
    allow_by = os.environ.get("MUSIC_ALLOW_BY") == "1"
    try:
        items = [x for x in _search(a["query"], allow_by, "sound_effect", 8) if x["url"] not in avoid][:3]
        cands = []
        for n, it in enumerate(items):
            try:
                cands.append((it, _download(it, folder, 10 + n)))
            except Exception as e:
                print("অ্যাম্বিয়েন্স নামেনি:", type(e).__name__)
        if not cands:
            raise RuntimeError("প্রার্থী নেই")
        parts = []
        for n, (it, path) in enumerate(cands):
            parts += [{"text": f"Sound {n}: {it.get('title')}"},
                      {"inline_data": {"mime_type": "audio/mpeg", "data": base64.b64encode(open(path, "rb").read()).decode()}}]
        pick = _llm(
            f"Listen to these candidate background sounds for a short story. Wanted: {a['query']}. Choose one that is a "
            "steady, natural texture; reject any with speech, music, sudden loud events (barks, thunder claps, car horns), "
            "harsh hiss or clipping. Return JSON {pick: index or -1 if none is good enough, reason}.",
            parts=parts, model=vision_model())
        i = pick.get("pick", -1)
        if not isinstance(i, int) or not 0 <= i < len(cands):
            raise RuntimeError("মানানসই নয়: " + str(pick.get("reason", ""))[:80])
        it, path = cands[i]
        lic = it.get("license", "")
        a.update({"path": path, "title": it.get("title"), "license": lic, "url": it["url"],
                  "credit": (f'Ambience: "{it.get("title")}" by {it.get("creator")} ({lic.upper()} '
                             f'{it.get("license_version", "")}) {it.get("foreign_landing_url", "")}').strip() if lic == "by" else ""})
    except Exception as e:
        print("অ্যাম্বিয়েন্স হয়নি, বাদ:", safe(e))
        plan["ambience"] = None
    return plan

# ---------------- LangGraph টুল ----------------
@tool
def search_music(query: str, category: str = "music", allow_by: bool = False) -> list:
    """Openverse-এ CC0/PDM অডিও খোঁজে। category: music বা sound_effect। allow_by=True হলে CC-BY-ও (ক্রেডিট লাগবে)।"""
    rows = _search(query, allow_by, category, 35 if category == "music" else 8)
    return [{k: x.get(k) for k in ("title", "creator", "license", "url", "foreign_landing_url")} for x in rows]

@tool
def download_music(url: str, folder: str, number: int = 0) -> str:
    """অডিও নামিয়ে mp3 করে (সর্বোচ্চ ৭৫ সেকেন্ড, ১৫MB); ফাইলের পথ ফেরত দেয়।"""
    os.makedirs(folder, exist_ok=True)
    return _download({"url": url}, folder, number)

TOOLS = [search_music, download_music]
