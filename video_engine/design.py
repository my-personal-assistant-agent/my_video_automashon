"""প্রযোজনা নকশা: আর্ট স্টাইল আর মিউজিক এজেন্ট নিজে বাছে; কপিরাইট-মুক্ত ট্র্যাক খুঁজে আনে"""
import os, json, base64, subprocess, requests
import providers, uploaders

STYLES = {
    "flat_vector": "flat 2D vector cartoon illustration, thick clean outlines, bright simple background, expressive characters",
    "paper_cutout": "layered paper cut-out collage, soft drop shadows, handmade paper texture, warm colours",
    "watercolor": "soft watercolor storybook illustration, bleeding pigments, visible paper grain",
    "ink_wash": "ink-wash painting, mostly monochrome with one accent colour, rural Bengal atmosphere",
    "claymation": "claymation stop-motion look, plasticine characters, miniature set, studio lighting",
    "neon_noir": "neon noir night illustration, rain reflections, strong contrast, cinematic framing",
    "pop_comic": "pop-art comic panel, halftone dots, bold primary colours, dynamic angles",
    "kantha": "Bengali kantha embroidery textile art, stitched textures, earthy palette",
    "patachitra": "Bengal patachitra folk scroll painting, bold outlines, flat saturated colours",
    "cinematic_photo": "cinematic photography, 85mm, shallow depth of field, moody film colour grading, soft light",
}

DECIDE = """You are the production designer of a Bangla short-video channel. For the plan below choose:
1. art_style: one key of %s (ignored for format toon). Pick what suits the story and DIFFERS from the recent videos.
2. music: {choice: "library" (a real royalty-free track), "synth" (our generated soft pad) or "none" (voice only),
   query: 2-4 English keywords for searching instrumental music (only if library), why}.
   Music must never fight the narration. Silence is a valid, strong choice for tense or intimate pieces.
Recent videos (vary at least two dimensions unless there is a reason): %s
Owner guidance: %s
Plan summary: %s
Return JSON {art_style, music, reason}."""

def decide(plan, fingerprints, directives):
    summary = {k: plan.get(k) for k in ("title", "format", "mood", "target_seconds", "audience_feeling")}
    out = providers.gemini_json(DECIDE % (list(STYLES), json.dumps(fingerprints[-6:], ensure_ascii=False),
                                          json.dumps(directives, ensure_ascii=False), json.dumps(summary, ensure_ascii=False)))
    style = out.get("art_style") if out.get("art_style") in STYLES else "flat_vector"
    m = out.get("music") or {}
    choice = m.get("choice") if m.get("choice") in ("library", "synth", "none") else "synth"
    plan["art_style"] = style
    plan["look_en"] = STYLES[style] if plan.get("format") != "toon" else None
    plan["music"] = {"choice": choice, "query": str(m.get("query", ""))[:80], "why": str(m.get("why", ""))[:200]}
    return plan

# ---------- কপিরাইট-মুক্ত ট্র্যাক ----------
def _search(query, allow_by):
    lic = "cc0,pdm" + (",by" if allow_by else "")
    r = requests.get("https://api.openverse.org/v1/audio/", timeout=30,
                     params={"q": query, "license": lic, "category": "music", "page_size": 15},
                     headers={"User-Agent": "bangla-shorts-agent/1.0"})
    r.raise_for_status()
    out = []
    for x in r.json().get("results", []):
        dur = (x.get("duration") or 0) / 1000
        if x.get("url") and dur >= 20 and (x.get("filetype") or "mp3") in ("mp3", "ogg", "wav", "mpeg"):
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
        pick = providers.gemini_json(
            f"Listen to these candidate backing tracks for a Bangla narrated short ({plan.get('mood')} mood, "
            f"feeling: {plan.get('audience_feeling')}). Prefer instrumental, calm enough to sit under speech, "
            "no abrupt changes, no vocals that would clash with the narrator. Return JSON {pick: index or -1 if "
            "none is good enough, reason}.", parts=parts, model=providers.vision_model())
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
        print("লাইব্রেরি মিউজিক হয়নি, ফিরে যাচ্ছি:", uploaders.safe(e))
        m.update({"choice": "synth", "path": None, "fallback_reason": uploaders.safe(e)})
    return plan
