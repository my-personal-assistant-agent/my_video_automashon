"""নিরপেক্ষ বিচারক: নতুন এজেন্ট, পুরো ভিডিও (ছবি + শব্দ) দেখে ১০০-র মধ্যে নম্বর দেয়"""
import os, re, json, base64, subprocess
import motion
from tools import hf_tools as store
from llm import _llm
from llm import vision_model
from llm import image_part

BASE = os.path.dirname(os.path.abspath(__file__))
RUBRIC = {"hook": 15, "story_twist": 15, "visual_quality": 15, "voice_emotion": 10, "captions": 10,
          "audio_mix": 10, "distinctiveness": 10, "reference_fit": 10, "platform_fit": 5}   # যোগফল ১০০

import frame
DEFAULT_PLATFORM = ("Horizontal 16:9, 1920x1080." if frame.wide() else "Vertical 9:16, 1080x1920.") + """ Hook inside the first 2 seconds. Captions inside the safe area (clear of the
bottom 20% where app buttons sit and the top 10%). """ + f"The intended length is about {int(os.environ.get('VIDEO_SECONDS') or 240)} seconds; do not fail a video for being that long." + """ Voice clearly audible, music never
louder than voice, no clipping. Must not infringe copyright, show violence or hateful content, or mislead viewers.
AI-generated content must be disclosed. Strong loopable or twist ending; invite comments."""

def platform_text():
    try:
        return store.get_text("human/platform_requirements.md")   # মালিক চাইলে বদলাতে পারেন
    except Exception:
        return DEFAULT_PLATFORM

def proxy(video, out):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vf", "scale=360:640", "-r", "12",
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
    if not v or (int(v["width"]), int(v["height"])) not in (frame.size(), (1080, 1920)):
        fails.append({"stage": "render", "scene": None, "problem": "রেজোলিউশন ঠিক নেই", "fix": "সঠিক রেশিওতে রেন্ডার"})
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


# ---------- প্রমাণ-প্যাক: পুরো ভিডিও না পাঠিয়ে মাপা তথ্য + দৃশ্যভিত্তিক ছবি + শুধু শব্দ ----------
def scene_times(clips):
    out, t = [], 0.0
    for c in clips:
        d = float(probe(c)["format"]["duration"])
        out.append((round(t, 2), round(t + d, 2)))
        t += d
    return out

def contact_sheets(video, spans, folder, per=6):
    """প্রতি দৃশ্যের একটা করে ফ্রেম (দৃশ্যের সময় আমাদের জানা, তাই দৃশ্য-শনাক্তকরণ লাগে না) + হুক ফ্রেম, ৬টা করে এক শিটে"""
    from PIL import Image, ImageDraw
    marks = [("hook", 0.3)] + [(f"#{i}", a + (b - a) * 0.55) for i, (a, b) in enumerate(spans)]
    W, H, frames = 270, 480, []
    for n, (label, t) in enumerate(marks):
        p = os.path.join(folder, f"jf_{n}.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                        "-vf", f"scale={W}:{H}", "-q:v", "4", p], check=True)
        frames.append((label, t, p))
    sheets = []
    for s0 in range(0, len(frames), per):
        sheet = Image.new("RGB", (W * 3, H * 2), (20, 20, 20))
        d = ImageDraw.Draw(sheet)
        for k, (label, t, p) in enumerate(frames[s0:s0 + per]):
            x, y = (k % 3) * W, (k // 3) * H
            sheet.paste(Image.open(p), (x, y))
            d.rectangle((x, y, x + 78, y + 16), fill=(0, 0, 0))
            d.text((x + 3, y + 2), f"{label} {t:.1f}s", fill=(255, 255, 0))
        out = os.path.join(folder, f"sheet_{s0 // per}.jpg")
        sheet.save(out, quality=80)
        sheets.append(out)
    return sheets

def has_audio(video):
    return any(x["codec_type"] == "audio" for x in probe(video)["streams"])

def audio_report(video):
    """শব্দের মাপা তথ্য: LLM-কে 'শুনে অনুমান' করতে না বলে যা মাপা যায় তা মেপে দেওয়া"""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", video, "-vn", "-af", "ebur128=peak=true,silencedetect=n=-38dB:d=0.35",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    def last(pat):
        m = re.findall(pat, r)
        return float(m[-1]) if m else None
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", r)]
    hf = subprocess.run(["ffmpeg", "-i", video, "-vn", "-af", "highpass=f=4000,volumedetect", "-f", "null", "-"],
                        capture_output=True, text=True).stderr
    hf_m = re.search(r"mean_volume: (-?[\d.]+)", hf)
    return {"integrated_lufs": last(r"\bI:\s+(-?[\d.]+) LUFS"), "loudness_range_lu": last(r"LRA:\s+([\d.]+) LU"),
            "true_peak_dbfs": last(r"Peak:\s+(-?[\d.]+) dBFS"), "level_above_4khz_db": float(hf_m.group(1)) if hf_m else None,
            "near_silent_gaps_s": [(round(a, 1), round(b, 1)) for a, b in zip(starts, ends)][:12]}

def audio_part(video, folder):
    out = os.path.join(folder, "judge_audio.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vn", "-ac", "1", "-ar", "24000",
                    "-b:a", "64k", out], check=True)
    with open(out, "rb") as f:
        return {"inline_data": {"mime_type": "audio/mpeg", "data": base64.b64encode(f.read()).decode()}}

def heard_text(video, folder):
    """ঐচ্ছিক: স্থানীয় Whisper (WHISPER_MODEL=small ইত্যাদি) দিয়ে আসলে কী বলা হলো তার লেখা; না থাকলে None"""
    if not os.environ.get("WHISPER_MODEL"):
        return None
    try:
        from faster_whisper import WhisperModel
        wav = os.path.join(folder, "judge_audio.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
        model = WhisperModel(os.environ["WHISPER_MODEL"], device="cpu", compute_type="int8")
        segs, _ = model.transcribe(wav, language="bn")
        return [(round(x.start, 1), round(x.end, 1), x.text.strip()) for x in segs]
    except Exception as e:
        print("Whisper চলেনি:", type(e).__name__)
        return None

def evidence(video, context, folder):
    spans = context.get("spans") or []
    lines = context.get("lines") or []
    cams = context.get("cameras") or []
    parts = []
    sheets = contact_sheets(video, spans, folder) if spans else []
    for n, sh in enumerate(sheets):
        parts += [{"text": f"Contact sheet {n + 1}: frames with their scene label and time."}, image_part(sh)]
    audible = has_audio(video)          # শব্দহীন ভিডিও এখানে ক্র্যাশ না করে হার্ড-চেকে ধরা পড়বে
    if audible:
        parts += [{"text": "The complete soundtrack (voice + music + ambience):"}, audio_part(video, folder)]
    facts = {"scenes": [{"scene": i, "from_s": a, "to_s": b, "spoken_line": lines[i] if i < len(lines) else None,
                         "camera_move": cams[i] if i < len(cams) else None} for i, (a, b) in enumerate(spans)],
             "measured_audio": audio_report(video) if audible else "NO AUDIO TRACK",
             "speech_recognised_by_asr": heard_text(video, folder) if audible else None}
    return parts, facts

PROMPT = """You are an independent, strict quality judge who has NOT seen how this video was made. %(howto)s Score each criterion from 0 up to its maximum. Be harsh and honest: 80 total means ready to
publish, 90 is outstanding, an average AI short deserves 55-75. Do not round up out of politeness.
Criteria and maxima: %(rubric)s
- hook: does the first 2 seconds create a real curiosity gap or surprise.
- story_twist: build, a genuine turn, an ending that lands; nothing wasted.
- visual_quality: pictures match the words, consistent character/style, no distorted hands/faces/garbled text,
  new visual every few seconds.
- voice_emotion: natural Bangla delivery, emotion changes believable, pauses well placed, pronunciation.
- captions: readable, match the speech, inside safe area, not too long.
- audio_mix: voice always clear; music/ambience (if any) supportive, never repetitive; no harsh cuts. Listen specifically for
  tinkling or high-pitched plucks, hiss/noise bursts, or the background volume pumping up in the pauses between lines
  (usually at picture changes): report those as stage "music" and score audio_mix low. Silence is fine if intentional.
- distinctiveness: clearly different from the recent videos listed below, not a template repeat.
- reference_fit: uses what the playbook and owner guidance ask for, without copying any source.
- platform_fit: meets the platform requirements below.
Motion: judge camera moves and transitions ONLY from the measured motion facts, using this guide. Check, scene by
scene, that direction, distance, speed and timing fit the emotion of that scene's spoken line, that moves are visible
(not under 1.5 %% travel), that nothing stops early, and that the transitions suit the story. Motion guide:
%(guide)s
Owner guidance: %(owner)s
Playbook (relevant part): %(playbook)s
Platform requirements: %(platform)s
Recent videos of this channel (for distinctiveness): %(recent)s
Topic of this video: %(topic)s
%(facts)s
Return JSON: {scores: {<criterion>: number}, issues: [{stage: one of script|visual|voice|music|caption|render,
scene: integer or null, problem, fix}], needs: [{type: "music"|"ambience"|"reference", query: short English keywords}],
advice_bn: 2-4 Bangla sentences for the producer, strengths: [..]}. Only real, fixable issues. A scene index is the
0-based order of spoken lines."""

def evaluate(video, topic, context, folder):
    fails = hard_checks(video)
    if os.environ.get("JUDGE_MODE") == "video":       # পুরো ভিডিও পাঠানোর পুরোনো পথ (ঐচ্ছিক)
        small = proxy(video, os.path.join(folder, "judge_proxy.mp4"))
        with open(small, "rb") as f:
            parts = [{"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(f.read()).decode()}}]
        howto, facts = "Watch the whole video WITH its audio.", ""
        ev = {}
    else:
        parts, ev = evidence(video, context, folder)
        howto = ("You get: contact sheets (one frame per scene plus the first 0.3 s hook frame), the soundtrack as audio, "
                 "and measured facts. Judge pictures from the frames (you cannot see motion: use camera_move facts for "
                 "movement and do not penalise motion you cannot see). Listen to the audio for voice quality, background "
                 "sounds and mix. Trust the measured numbers over your hearing. If speech_recognised_by_asr is given, "
                 "compare it with spoken_line and report mispronounced or missing words.")
        facts = ""
    lint = []
    if context.get("explainer"):
        howto += (" This is an animated EXPLAINER with motion graphics, not a drama: score story_twist as clarity and "
                  "payoff of the explanation, and report any factual error as stage \"script\".")
    if context.get("spans") and not context.get("explainer"):      # গতির মাপ: কোড দিয়ে, দুই মোডেই
        try:
            rep, lint = motion.analyze(video, context["spans"], context.get("scenes") or [])
            ev["measured_motion"] = motion.compact(rep)
            facts = "Measured facts (JSON): " + json.dumps(ev, ensure_ascii=False)[:9000]
        except Exception as e:
            print("গতি মাপা যায়নি:", type(e).__name__, str(e)[:80])
    v = _llm(PROMPT % {
        "howto": howto, "facts": facts, "guide": motion.guide()[:4500],
        "rubric": json.dumps(RUBRIC), "owner": json.dumps(context.get("owner", {}), ensure_ascii=False),
        "playbook": json.dumps(context.get("playbook", {}), ensure_ascii=False)[:3500],
        "platform": platform_text(), "recent": json.dumps(context.get("recent", [])[-6:], ensure_ascii=False),
        "topic": topic}, parts=parts, model=vision_model())
    scores = {}
    for k, mx in RUBRIC.items():       # যোগফল কোডে, মডেলের অঙ্কের ওপর ভরসা নয়
        try:
            scores[k] = round(min(max(float((v.get("scores") or {}).get(k, 0)), 0), mx), 1)
        except (TypeError, ValueError):
            scores[k] = 0
    total = round(sum(scores.values()))
    if fails:
        total = min(total, 60)
    issues = fails + lint[:6] + [i for i in v.get("issues", []) if isinstance(i, dict) and i.get("problem")][:8]
    return {"total": total, "scores": scores, "hard_failures": fails, "issues": issues,
            "needs": v.get("needs", [])[:3], "advice_bn": v.get("advice_bn", ""), "strengths": v.get("strengths", [])}
