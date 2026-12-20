"""নিরপেক্ষ বিচারক: নতুন এজেন্ট, পুরো ভিডিও (ছবি + শব্দ) দেখে ১০০-র মধ্যে নম্বর দেয়"""
import os, re, json, base64, subprocess
import providers, store

BASE = os.path.dirname(os.path.abspath(__file__))
RUBRIC = {"hook": 15, "story_twist": 15, "visual_quality": 15, "voice_emotion": 10, "captions": 10,
          "audio_mix": 10, "distinctiveness": 10, "reference_fit": 10, "platform_fit": 5}   # যোগফল ১০০

DEFAULT_PLATFORM = """Vertical 9:16, 1080x1920. Hook inside the first 2 seconds. Captions inside the safe area (clear of the
bottom 20% where app buttons sit and the top 10%). 15-45 seconds is the sweet spot. Voice clearly audible, music never
louder than voice, no clipping. Must not infringe copyright, show violence or hateful content, or mislead viewers.
AI-generated content must be disclosed. Strong loopable or twist ending; invite comments."""

def platform_text():
    try:
        return store.get_text("human/platform_requirements.md")   # মালিক চাইলে বদলাতে পারেন
    except Exception:
        return DEFAULT_PLATFORM

def proxy(video, out):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vf", "scale=540:960", "-r", "20",
                    "-c:v", "libx264", "-crf", "30", "-preset", "veryfast", "-c:a", "aac", "-b:a", "64k", out], check=True)
    return out

def probe(video):
    j = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video]))
    return j

def hard_checks(video):
    """যন্ত্রে মাপা অকাট্য শর্ত; এগুলো ভাঙলে নম্বর যাই হোক আপলোড হবে না"""
    fails = []
    j = probe(video)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    dur = float(j["format"]["duration"])
    if not v or (int(v["width"]), int(v["height"])) != (1080, 1920):
        fails.append({"stage": "render", "scene": None, "problem": "রেজোলিউশন 1080x1920 নয়", "fix": "9:16 রেন্ডার"})
    if not a:
        fails.append({"stage": "voice", "scene": None, "problem": "শব্দ নেই", "fix": "কণ্ঠ যোগ"})
    if not 12 <= dur <= 60:
        fails.append({"stage": "script", "scene": None, "problem": f"দৈর্ঘ্য {dur:.0f}s (১২–৬০ চাই)", "fix": "দৃশ্য কমাও/বাড়াও"})
    if a:
        r = subprocess.run(["ffmpeg", "-i", video, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
        m = re.search(r"max_volume: (-?[\d.]+) dB", r.stderr)
        mean = re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr)
        if m and float(m.group(1)) >= -0.1:
            fails.append({"stage": "music", "scene": None, "problem": "শব্দ ক্লিপ করছে", "fix": "ভলিউম কমাও"})
        if mean and float(mean.group(1)) < -32:
            fails.append({"stage": "voice", "scene": None, "problem": "শব্দ খুব নিচু", "fix": "কণ্ঠ বাড়াও"})
    if os.path.getsize(video) > 60_000_000:
        fails.append({"stage": "render", "scene": None, "problem": "ফাইল খুব বড়", "fix": "বিটরেট কমাও"})
    return fails

PROMPT = """You are an independent, strict quality judge who has NOT seen how this video was made. Watch the whole
video WITH its audio. Score each criterion from 0 up to its maximum. Be harsh and honest: 80 total means ready to
publish, 90 is outstanding, an average AI short deserves 55-75. Do not round up out of politeness.
Criteria and maxima: %(rubric)s
- hook: does the first 2 seconds create a real curiosity gap or surprise.
- story_twist: build, a genuine turn, an ending that lands; nothing wasted.
- visual_quality: pictures match the words, consistent character/style, no distorted hands/faces/garbled text,
  new visual every few seconds.
- voice_emotion: natural Bangla delivery, emotion changes believable, pauses well placed, pronunciation.
- captions: readable, match the speech, inside safe area, not too long.
- audio_mix: voice always clear, music (if any) supportive and not repetitive, no harsh cuts; silence is fine if intentional.
- distinctiveness: clearly different from the recent videos listed below, not a template repeat.
- reference_fit: uses what the playbook and owner guidance ask for, without copying any source.
- platform_fit: meets the platform requirements below.
Owner guidance: %(owner)s
Playbook (relevant part): %(playbook)s
Platform requirements: %(platform)s
Recent videos of this channel (for distinctiveness): %(recent)s
Topic of this video: %(topic)s
Return JSON: {scores: {<criterion>: number}, issues: [{stage: one of script|visual|voice|music|caption|render,
scene: integer or null, problem, fix}], needs: [{type: "music"|"reference", query: short English keywords}],
advice_bn: 2-4 Bangla sentences for the producer, strengths: [..]}. Only real, fixable issues. A scene index is the
0-based order of spoken lines."""

def evaluate(video, topic, context, folder):
    fails = hard_checks(video)
    small = proxy(video, os.path.join(folder, "judge_proxy.mp4"))
    with open(small, "rb") as f:
        part = {"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(f.read()).decode()}}
    v = providers.gemini_json(PROMPT % {
        "rubric": json.dumps(RUBRIC), "owner": json.dumps(context.get("owner", {}), ensure_ascii=False),
        "playbook": json.dumps(context.get("playbook", {}), ensure_ascii=False)[:3500],
        "platform": platform_text(), "recent": json.dumps(context.get("recent", [])[-6:], ensure_ascii=False),
        "topic": topic}, parts=[part], model=providers.vision_model())
    scores = {}
    for k, mx in RUBRIC.items():       # যোগফল কোডে, মডেলের অঙ্কের ওপর ভরসা নয়
        try:
            scores[k] = round(min(max(float((v.get("scores") or {}).get(k, 0)), 0), mx), 1)
        except (TypeError, ValueError):
            scores[k] = 0
    total = round(sum(scores.values()))
    if fails:
        total = min(total, 60)
    issues = fails + [i for i in v.get("issues", []) if isinstance(i, dict) and i.get("problem")][:8]
    return {"total": total, "scores": scores, "hard_failures": fails, "issues": issues,
            "needs": v.get("needs", [])[:3], "advice_bn": v.get("advice_bn", ""), "strengths": v.get("strengths", [])}
