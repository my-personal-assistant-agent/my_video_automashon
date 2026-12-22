"""কণ্ঠ: আবেগ ও তীব্রতা অনুযায়ী Gemini TTS, ব্যর্থ হলে edge-tts"""
import os, re, json, hashlib, asyncio, subprocess
import providers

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
    data = providers.gemini_call(model, {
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

def trim(path):
    """ক্লিপের বাড়তি নীরবতা ছাঁটা। শব্দের সময় থাকলে (edge) শুধু শেষ ছাঁটা, যাতে ক্যাপশন না সরে"""
    cut = "silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.08"
    with open(path + ".json", encoding="utf-8") as f:
        timed = bool(json.load(f))
    chain = f"areverse,{cut},areverse"
    if not timed:
        chain = f"{cut},{chain}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-af", chain,
                    "-ar", "48000", "-b:a", "192k", path + ".t.mp3"], check=True)
    os.replace(path + ".t.mp3", path)

def synth_all(plan, folder):
    """পুরো ভিডিওর কণ্ঠ একই ইঞ্জিনে; Gemini ব্যর্থ হলে সবগুলো edge-tts-এ"""
    engines = (["gemini"] if providers.numbered("GEMINI_API_KEY") and E("TTS_ENGINE") != "edge" else []) + ["edge"]
    for engine in engines:
        try:
            paths = []
            for sc in plan["scenes"]:
                name, k, *_ = delivery(sc)
                path = os.path.join(folder, f"aud_{key(engine, who(sc, plan), sc.get('speech_bn') or sc['narration_bn'], name, k)}.mp3")
                if not os.path.exists(path):
                    (_gemini if engine == "gemini" else _edge)(sc, plan, path)
                    trim(path)
                paths.append(path)
            print("কণ্ঠ ইঞ্জিন:", engine)
            return paths, engine
        except Exception as e:
            print(f"কণ্ঠ ({engine}) ব্যর্থ: {type(e).__name__}")
    raise RuntimeError("কোনো কণ্ঠ ইঞ্জিনই চলেনি")
