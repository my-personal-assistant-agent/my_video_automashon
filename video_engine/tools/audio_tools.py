"""কণ্ঠ: আবেগ ও তীব্রতা অনুযায়ী Gemini TTS, ব্যর্থ হলে edge-tts"""
import os, re, json, hashlib, asyncio, subprocess
from langchain_core.tools import tool
from llm import _llm_raw
import time
from tools.net import numbered, safe
from tools import piper_tts

E = os.environ.get
# আবেগ: (Gemini-র জন্য বর্ণনা, গতি %, পিচ Hz, ভলিউম %)  [তীব্রতা ১.০-তে পুরো মান]
EMOTIONS = {
    "neutral": ("natural, clear, conversational, at a brisk energetic pace", 0, 0, 0),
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
    voice = GEMINI_VOICES[who(scene, plan)]
    new_schema = "3.8" in model
    part = ({"text": text, "speech_metadata": {"style": f"{level} {style}"}} if "3." in model
            else {"text": f"Say in Bengali, {level} {style}: {text}"})
    data = _llm_raw(model, {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig":
            {"voice": voice} if new_schema else {"prebuiltVoiceConfig": {"voiceName": voice}}}}})
    try:
        parts = data["candidates"][0]["content"]["parts"]
        blob = next(p for p in parts if p.get("inlineData") or p.get("inline_data"))
    except (KeyError, IndexError, StopIteration):
        reason = (data.get("candidates") or [{}])[0].get("finishReason") or data.get("promptFeedback")
        raise RuntimeError(f"Gemini TTS কোনো অডিও দেয়নি ({reason})")
    audio = __import__("base64").b64decode((blob.get("inlineData") or blob["inline_data"])["data"])
    # 3.8 মডেল পুরো WAV ফাইল দেয়; আগের মডেল কাঁচা PCM। ভুলভাবে পড়লে শুরুতে খড়খড় শব্দ হয়
    source = [] if audio[:4] == b"RIFF" else ["-f", "s16le", "-ar", "24000", "-ac", "1"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *source, "-i", "-", "-ar", "48000", "-ac", "1",
                    "-b:a", "192k", path + ".part.mp3"], input=audio, check=True)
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
            time.sleep(5 * (attempt + 1))          # সঙ্গে সঙ্গে আবার ডাকলে প্রায়ই একই ফল

def _piper(scene, plan, path):
    piper_tts.synth(clean(scene.get("speech_bn") or scene["narration_bn"]), who(scene, plan), path)

ENGINES = {"gemini": _gemini, "edge": _edge, "piper": _piper}

def engine_order():
    """TTS_ENGINE=piper|edge দিলে সেখান থেকে শুরু; পরেরগুলো ব্যাকআপ"""
    order = (["gemini"] if numbered("GEMINI_API_KEY") else []) + ["edge", "piper"]
    first = E("TTS_ENGINE")
    return order[order.index(first):] if first in order else order

def key(*parts):
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:10]

def polish(path):
    """ঝিরঝির/হিস কমানো: নিম্ন-কম্পন ছাঁটা, হালকা নয়েজ-রিডাকশন, দুই প্রান্তে ছোট ফেড (ক্লিক ঠেকাতে)"""
    tmp = path + ".pol.mp3"
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-af",
                        "highpass=f=70,afade=t=in:d=0.02,areverse,afade=t=in:d=0.05,areverse",
                        "-ar", "48000", "-b:a", "192k", tmp], check=True)
        os.replace(tmp, path)
    except Exception as e:
        print("কণ্ঠ পরিষ্কার করা যায়নি, মূল ফাইল থাকল:", type(e).__name__)

def _audio_llm(text, path, voice="female", emotion="neutral", intensity=0.5, engine=None):
    """কথা → অডিও ফাইল (mp3)। engine: "gemini", "edge" বা None (আগে Gemini, ব্যর্থ হলে edge-tts)। ফল: যে ইঞ্জিন চলল।"""
    voice = voice if voice in GEMINI_VOICES else "male"
    scene = {"speech_bn": text, "narration_bn": text, "emotion": emotion, "intensity": intensity}
    plan = {"narrator": voice}
    engines = [engine] if engine else engine_order()
    for n, name in enumerate(engines):
        try:
            ENGINES[name](scene, plan, path)
            polish(path)
            return name
        except Exception as e:
            if n == len(engines) - 1:
                raise
            print(f"কণ্ঠ ({name}) ব্যর্থ: {type(e).__name__}: {safe(e)[:300]}")

def _audio_duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=noprint_wrappers=1:nokey=1", path], text=True)
    return max(float(out.strip()), 0.01)


def _silences(path):
    """[(শুরু, শেষ)] : অডিওর আসল বিরতিগুলো"""
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "silencedetect=noise=-40dB:d=0.3", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    return list(zip(starts, ends))

def _cut_points(silences, weights, total):
    """N-১টা আসল বিরতি বাছা যেগুলো প্রত্যাশিত জায়গার সবচেয়ে কাছে (লম্বা বিরতি অগ্রাধিকার)।
    নিশ্চিত হওয়া না গেলে None: তখন প্রতি দৃশ্যের কণ্ঠ আলাদা বানানো হয়, আন্দাজে কাটা হয় না"""
    n = len(weights) - 1
    if n == 0:
        return []
    mids = [((a + b) / 2, b - a) for a, b in silences if a > 0.1 and b < total - 0.1]
    if len(mids) < n:
        return None
    share = [sum(weights[:i + 1]) / sum(weights) * total for i in range(n)]
    cost = lambda i, j: abs(mids[j][0] - share[i]) / total * 10 - min(mids[j][1], 1.0)
    best = {j: (cost(0, j), [j]) for j in range(len(mids))}
    for i in range(1, n):
        best = {j: min(((c + cost(i, j), path + [j]) for k, (c, path) in best.items() if k < j), key=lambda x: x[0])
                for j in range(len(mids)) if any(k < j for k in best)}
        if not best:
            return None
    cuts = [mids[j][0] for j in min(best.values(), key=lambda x: x[0])[1]]
    edges = [0.0] + cuts + [total]
    for i, w in enumerate(weights):                        # কোনো টুকরো অস্বাভাবিক হলে কাটা ভুল
        ratio = (edges[i + 1] - edges[i]) / (total * w / sum(weights))
        if not 0.6 <= ratio <= 1.6:
            return None
    return cuts

def _split_full_voice(full_path, texts, folder, cache_key):
    """পুরো কণ্ঠকে আসল বিরতির জায়গায় ভাগ করা; পারা না গেলে None"""
    total = _audio_duration(full_path)
    cuts = _cut_points(_silences(full_path), [max(len(clean(t)), 1) for t in texts], total)
    if cuts is None:
        return None
    edges, paths = [0.0] + cuts + [total], []
    for i in range(len(texts)):
        path = os.path.join(folder, f"aud_scene_{i}_{cache_key}.mp3")
        temp = path + ".part.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{edges[i]:.4f}", "-i", full_path,
                        "-t", f"{edges[i + 1] - edges[i]:.4f}", "-ac", "1", "-ar", "48000", "-c:a", "libmp3lame", "-f", "mp3", temp], check=True)
        os.replace(temp, path)
        paths.append(path)
    return paths

def tighten(path):
    """দুই প্রান্তের ও ভেতরের লম্বা নীরবতা ছাঁটা, আর গতি সামান্য বাড়ানো (VOICE_SPEED, ডিফল্ট 1.12)"""
    speed = min(max(float(E("VOICE_SPEED") or 1.12), 0.8), 1.5)
    out = f"{path[:-4]}_t{int(speed * 100)}.mp3"
    if not os.path.exists(out):
        edge = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-af",
                        f"{edge},areverse,{edge},areverse,"
                        "silenceremove=stop_periods=-1:stop_threshold=-45dB:stop_duration=0.35:stop_silence=0.25,"
                        f"atempo={speed}", "-ar", "48000", "-ac", "1", "-b:a", "192k", out + ".part.mp3"], check=True)
        os.replace(out + ".part.mp3", out)
        with open(out + ".json", "w") as f:
            json.dump([], f)
    return out

def synth_all(plan, folder):
    """প্রতি দৃশ্যের কণ্ঠ। Gemini: আগে পুরোটা একবারে (কোটা বাঁচে) ও আসল বিরতিতে ভাগ; না পারলে দৃশ্য ধরে।
    edge-tts: সবসময় দৃশ্য ধরে, তাই বাক্য মাঝখানে কাটার সুযোগ নেই"""
    engines = engine_order()
    texts = [clean(sc.get("speech_bn") or sc["narration_bn"]) for sc in plan["scenes"]]
    narrator = plan["narrator"]
    cache_key = key(narrator, "\n\n".join(texts))
    errors = []
    for engine in engines:
        try:
            paths = None
            if engine == "gemini":
                full = os.path.join(folder, f"voice_full_{engine}_{cache_key}.mp3")
                if not os.path.exists(full):
                    _audio_llm("\n\n".join(texts), full, narrator, "neutral", 0.7, engine)
                paths = _split_full_voice(full, texts, folder, cache_key)
                if paths is None:
                    print("কণ্ঠের বিরতি স্পষ্ট নয়, দৃশ্য ধরে আলাদা বানানো হচ্ছে")
            if paths is None:
                paths = []
                for text in texts:
                    path = os.path.join(folder, f"voice_{engine}_{key(narrator, text)}.mp3")
                    if not os.path.exists(path):
                        _audio_llm(text, path, narrator, "neutral", 0.7, engine)
                    paths.append(path)
            if engine == "piper" and piper_tts.CREDIT not in str(plan.get("description", "")):
                plan["description"] = f"{plan.get('description', '')}\n{piper_tts.CREDIT}".strip()   # লাইসেন্সের শর্ত
            return [tighten(x) for x in paths], engine
        except Exception as e:
            errors.append(f"{engine}: {type(e).__name__}: {safe(e)[:250]}")
            print("কণ্ঠ ব্যর্থ |", errors[-1])
    raise RuntimeError("কোনো কণ্ঠ ইঞ্জিনই চলেনি | " + " | ".join(errors))

# ---------------- LangGraph টুল ----------------
@tool
def generate_speech(text: str, output_path: str, voice: str = "female", emotion: str = "neutral", intensity: float = 0.5) -> dict:
    """বাংলা লেখা থেকে আবেগসহ কণ্ঠ (mp3) বানায়। voice: female|male|child|elder।"""
    engine = _audio_llm(text, output_path, voice, emotion, intensity)
    return {"path": output_path, "engine": engine}

TOOLS = [generate_speech]
