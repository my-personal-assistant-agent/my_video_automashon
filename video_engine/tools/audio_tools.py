"""কণ্ঠ: আবেগ ও তীব্রতা অনুযায়ী Gemini TTS, ব্যর্থ হলে edge-tts"""
import os, re, json, hashlib, asyncio, subprocess
from langchain_core.tools import tool
from llm import _llm_raw
from tools.net import numbered

E = os.environ.get
# আবেগ: (Gemini-র জন্য বর্ণনা, গতি %, পিচ Hz, ভলিউম %)  [তীব্রতা ১.০-তে পুরো মান]
EMOTIONS = {
    "neutral": ("natural, clear, conversational", 0, 0, 0),
    "calm":    ("calm, soft, unhurried", -12, -2, -5),
    "tender":  ("tender, warm, gentle", -15, -1, -8),
    "sad":     ("sad, heavy, slow, voice breaking slightly", -22, -4, -8),
    "hopeful": ("quietly hopeful, brightening", -4, 2, 0),
    "joy":     ("joyful, smiling, bright", 8, 3, 5),
    "laugh":   ("amused, chuckling softly while speaking", 10, 4, 5),
    "excited": ("excited, energetic, fast", 14, 3, 8),
    "fear":    ("frightened, hushed, trembling, breathy", 6, 3, -4),
    "panic":   ("panicked, urgent, breathless, very fast", 22, 5, 10),
    "shock":   ("stunned, abrupt, sharp", -4, 4, 6),
    "anger":   ("angry, tense, firm", 8, -2, 10),
}
GEMINI_VOICES = {"female": "Kore", "male": "Charon", "child": "Leda", "elder": "Gacrux"}
EDGE_VOICES = {"female": "bn-BD-NabanitaNeural", "male": "bn-BD-PradeepNeural",
               "child": "bn-BD-NabanitaNeural", "elder": "bn-BD-PradeepNeural"}
EDGE_SHIFT = {"child": (4, 35), "elder": (-8, -8)}   # (গতি %, পিচ Hz) অতিরিক্ত

def who(scene, plan):
    """এই লাইন কে বলছে: চরিত্রের কণ্ঠধরন, নইলে বর্ণনাকারী"""
    for c in plan.get("characters", []):
        if c["id"] == scene.get("speaker"):
            return c.get("voice", "male")
    return plan["narrator"]

def clean(text):
    text = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]", "", text)   # ইমোজি বাদ
    return re.sub(r"\s+", " ", text).strip()

def delivery(scene):
    name = scene.get("emotion") if scene.get("emotion") in EMOTIONS else "neutral"
    k = min(max(float(scene.get("intensity", 0.5)), 0.1), 1.0)
    style, rate, pitch, vol = EMOTIONS[name]
    return name, k, style, round(rate * k), round(pitch * k), round(vol * k)

def _gemini(scene, plan, path):
    name, k, style, *_ = delivery(scene)
    model = E("GEMINI_TTS_MODEL") or "gemini-3.8-flash-lite-tts"
    text = clean(scene.get("speech_bn") or scene["narration_bn"])
    level = "very strongly" if k > 0.75 else "moderately" if k > 0.4 else "slightly"
    part = ({"text": text, "speech_metadata": {"style": f"{level} {style}"}} if "3." in model
            else {"text": f"Say in Bengali, {level} {style}: {text}"})
    data = _llm_raw(model, {
        "contents": [{"parts": [part]}],
        "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {
            "prebuiltVoiceConfig": {"voiceName": GEMINI_VOICES[who(scene, plan)]}}}}})
    blob = data["candidates"][0]["content"]["parts"][0]
    pcm = __import__("base64").b64decode((blob.get("inlineData") or blob["inline_data"])["data"])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                    "-i", "-", "-ar", "48000", "-b:a", "192k", path + ".part.mp3"], input=pcm, check=True)
    os.replace(path + ".part.mp3", path)
    with open(path + ".json", "w") as f:
        json.dump([], f)          # শব্দের সময় নেই; রেন্ডার আনুপাতিক হারে বসায়

def _edge(scene, plan, path):
    import edge_tts
    name, k, style, rate, pitch, vol = delivery(scene)
    text = clean(scene.get("speech_bn") or scene["narration_bn"])
    voice_kind = who(scene, plan)
    extra_rate, extra_pitch = EDGE_SHIFT.get(voice_kind, (0, 0))
    rate, pitch = rate + extra_rate, pitch + extra_pitch
    async def run():
        times = []
        com = edge_tts.Communicate(text, EDGE_VOICES[voice_kind], rate=f"{rate:+d}%",
                                   pitch=f"{pitch:+d}Hz", volume=f"{vol:+d}%", boundary="WordBoundary")
        with open(path + ".part", "wb") as f:
            async for c in com.stream():
                if c["type"] == "audio":
                    f.write(c["data"])
                elif c["type"] == "WordBoundary":
                    times.append([c["text"], c["offset"] / 1e7])
        with open(path + ".json", "w", encoding="utf-8") as f:
            json.dump(times, f, ensure_ascii=False)
        os.replace(path + ".part", path)
    for attempt in range(3):
        try:
            return asyncio.run(run())
        except Exception:
            if attempt == 2:
                raise

def key(*parts):
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:10]

def polish(path):
    """ঝিরঝির/হিস কমানো: নিম্ন-কম্পন ছাঁটা, হালকা নয়েজ-রিডাকশন, দুই প্রান্তে ছোট ফেড (ক্লিক ঠেকাতে)"""
    tmp = path + ".pol.mp3"
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-af",
                        "highpass=f=70,afftdn=nr=12:nf=-45,afade=t=in:d=0.02,areverse,afade=t=in:d=0.05,areverse",
                        "-ar", "48000", "-b:a", "192k", tmp], check=True)
        os.replace(tmp, path)
    except Exception as e:
        print("কণ্ঠ পরিষ্কার করা যায়নি, মূল ফাইল থাকল:", type(e).__name__)

def _audio_llm(text, path, voice="female", emotion="neutral", intensity=0.5, engine=None):
    """কথা → অডিও ফাইল (mp3)। engine: "gemini", "edge" বা None (আগে Gemini, ব্যর্থ হলে edge-tts)। ফল: যে ইঞ্জিন চলল।"""
    voice = voice if voice in GEMINI_VOICES else "male"
    scene = {"speech_bn": text, "narration_bn": text, "emotion": emotion, "intensity": intensity}
    plan = {"narrator": voice}
    engines = [engine] if engine else (["gemini"] if numbered("GEMINI_API_KEY") and E("TTS_ENGINE") != "edge" else []) + ["edge"]
    for n, name in enumerate(engines):
        try:
            (_gemini if name == "gemini" else _edge)(scene, plan, path)
            polish(path)
            return name
        except Exception as e:
            if n == len(engines) - 1:
                raise
            print(f"কণ্ঠ ({name}) ব্যর্থ: {type(e).__name__}")

def _audio_duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=noprint_wrappers=1:nokey=1", path], text=True)
    return max(float(out.strip()), 0.01)


def _split_full_voice(full_path, texts, folder, cache_key):
    """একটি full narration track-কে text-length অনুপাতে local scene audio-তে ভাগ করে।"""
    total = _audio_duration(full_path)
    weights = [max(len(clean(t)), 1) for t in texts]
    weight_sum = sum(weights)
    paths, start = [], 0.0
    for i, weight in enumerate(weights):
        length = total - start if i == len(weights) - 1 else total * weight / weight_sum
        path = os.path.join(folder, f"aud_scene_{i}_{cache_key}.mp3")
        if not os.path.exists(path):
            # শেষ extension অবশ্যই .mp3 রাখতে হবে; শুধু .part হলে FFmpeg muxer format বুঝতে পারে না।
            temp = path + ".part.mp3"
            _ffmpeg = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.4f}", "-i", full_path,
                       "-t", f"{max(length, 0.01):.4f}", "-ac", "1", "-ar", "48000", "-c:a", "libmp3lame", "-f", "mp3", temp]
            subprocess.run(_ffmpeg, check=True)
            os.replace(temp, path)
        paths.append(path)
        start += length
    return paths


def synth_all(plan, folder):
    """পুরো narrator script একবারে synthesize করে, পরে local-এ scene audio ভাগ করে।"""
    engines = (["gemini"] if numbered("GEMINI_API_KEY") and E("TTS_ENGINE") != "edge" else []) + ["edge"]
    texts = [clean(sc.get("speech_bn") or sc["narration_bn"]) for sc in plan["scenes"]]
    script = "\n\n".join(texts)
    narrator = plan["narrator"]
    cache_key = key(narrator, script)
    for engine in engines:
        try:
            full_path = os.path.join(folder, f"voice_full_{engine}_{cache_key}.mp3")
            if not os.path.exists(full_path):
                _audio_llm(script, full_path, narrator, "neutral", 0.7, engine)
            paths = _split_full_voice(full_path, texts, folder, cache_key)
            return paths, engine
        except Exception as e:
            print(f"কণ্ঠ ({engine}) ব্যর্থ: {type(e).__name__}")
    raise RuntimeError("কোনো কণ্ঠ ইঞ্জিনই চলেনি")

# ---------------- LangGraph টুল ----------------
@tool
def generate_speech(text: str, output_path: str, voice: str = "female", emotion: str = "neutral", intensity: float = 0.5) -> dict:
    """বাংলা লেখা থেকে আবেগসহ কণ্ঠ (mp3) বানায়। voice: female|male|child|elder।"""
    engine = _audio_llm(text, output_path, voice, emotion, intensity)
    return {"path": output_path, "engine": engine}

TOOLS = [generate_speech]
