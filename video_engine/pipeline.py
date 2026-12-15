import os, sys, json, time, shutil, random, asyncio, subprocess
import requests, edge_tts
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageFilter, features
import uploaders, auto, providers, store, analytics

BASE = os.path.dirname(os.path.abspath(__file__))
OUTBOX = os.path.join(BASE, "outbox")
FONT = os.environ.get("FONT_PATH", "/usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf")
W, H, FPS = 1080, 1920, 30

def retry(fn, tries=3):
    for i in range(tries):
        try:
            return fn()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))

# mood -> (কণ্ঠ, গতি, পিচ, লেখার রং, কালার গ্রেড)
MOODS = {
    "romantic":     ("bn-BD-NabanitaNeural", "-18%", "-2Hz", (255, 205, 60), "eq=saturation=1.05:brightness=-0.06,colorbalance=rs=.08:bs=.05"),
    "sad":          ("bn-BD-PradeepNeural", "-22%", "-4Hz", (235, 225, 200), "eq=saturation=0.6:brightness=-0.09,colorbalance=bs=.10"),
    "motivational": ("bn-BD-PradeepNeural", "-6%", "+0Hz", (255, 190, 30), "eq=saturation=1.1:contrast=1.12:brightness=-0.05"),
    "devotional":   ("bn-BD-PradeepNeural", "-18%", "-3Hz", (255, 220, 120), "eq=saturation=0.9:brightness=-0.05,colorbalance=gm=.05"),
    "story":        ("bn-BD-NabanitaNeural", "-10%", "+0Hz", (255, 255, 255), "eq=saturation=1.0:brightness=-0.05"),
}

HISTORY = os.path.join(BASE, "history.json")

def past_titles():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)[-40:]
    except (OSError, ValueError):
        return []

def make_script():
    report, titles = {}, past_titles()
    try:
        if store.enabled():
            report = store.latest_report()
            titles += [r.get("title") for _, r in store.records()]
    except Exception as e:
        print("HF পড়া যায়নি:", type(e).__name__)
    advice = {k: report.get(k) for k in ("suggestions", "preferred_moods", "topic_ideas")}
    prompt = (
        f"Pick a fresh topic yourself and avoid these past titles: {titles[-40:]}. "
        f"Advice from past performance (follow sensibly, keep variety): {json.dumps(advice, ensure_ascii=False)}. "
        "Write an ORIGINAL Bangla poetic short video (never quote existing songs or poems). "
        "Return JSON: title (Bangla), description (2-3 Bangla sentences), "
        "hashtags (8 words, no #), mood (one of: " + ", ".join(MOODS) + "), lines (4 to 5 poetic "
        "Bangla lines, 3-6 words each), image_prompt_en (one cinematic vertical scene matching the "
        "topic and mood; describe subject, clothing, setting, light; adults only, no real people).")
    def call():
        data = providers.gemini_json(prompt)
        assert data["title"] and data["lines"] and data["image_prompt_en"]
        if data.get("mood") not in MOODS:
            data["mood"] = "romantic"
        with open(HISTORY, "w", encoding="utf-8") as f:
            json.dump(past_titles() + [data["title"]], f, ensure_ascii=False)
        return data
    return retry(call, 2)

def make_image(prompt, seed, path):
    text = (f"{prompt}, cinematic portrait photography, 85mm, shallow depth of field, moody film "
            "color grading, soft light, highly detailed, no text, no watermark")
    source = providers.image(text, seed, path)
    if source == "gradient":
        uploaders.notify("⚠️ ছবির সব উৎস ব্যর্থ, সাধারণ ব্যাকগ্রাউন্ড ব্যবহার হলো")

def make_voice(text, mood, path):
    """অডিওর সাথে প্রতিটা শব্দের শুরুর সময় (path + .json) সেভ করে"""
    voice, rate, pitch = MOODS[mood][:3]
    async def run():
        times = []
        com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
        with open(path + ".part", "wb") as f:
            async for c in com.stream():
                if c["type"] == "audio":
                    f.write(c["data"])
                elif c["type"] == "WordBoundary":
                    times.append([c["text"], c["offset"] / 1e7])
        with open(path + ".json", "w", encoding="utf-8") as f:
            json.dump(times, f, ensure_ascii=False)
        os.replace(path + ".part", path)
    retry(lambda: asyncio.run(run()))

def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "csv=p=0", path], text=True)
    return float(out)

def word_pngs(words, color, prefix, mood):
    """শব্দগুলো উপরে ও নিচে দুই ভাগে সাজানো; প্রতিটা শব্দের আলাদা স্বচ্ছ লেয়ার"""
    font = ImageFont.truetype(auto.font_path(mood, FONT), 112)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    half = (len(words) + 1) // 2
    pos = []
    for group, y in ((words[:half], 330), (words[half:], 1280)):
        rows, row = [], []
        for w in group:
            if row and probe.textlength(" ".join(row + [w]), font=font) > W - 180:
                rows.append(row)
                row = []
            row.append(w)
        if row:
            rows.append(row)
        for r, row in enumerate(rows):
            x = (W - probe.textlength(" ".join(row), font=font)) / 2
            for w in row:
                pos.append((w, x, y + r * 160))
                x += probe.textlength(w + " ", font=font)
    paths = []
    for i, (w, x, y) in enumerate(pos):
        shadow = Image.new("RGBA", (W, H))
        ImageDraw.Draw(shadow).text((x, y), w, font=font, fill=(0, 0, 0, 255),
                                    stroke_width=8, stroke_fill=(0, 0, 0, 255))
        shadow = shadow.filter(ImageFilter.GaussianBlur(9))
        ImageDraw.Draw(shadow).text((x, y), w, font=font, fill=color + (255,))
        paths.append(f"{prefix}_{i}.png")
        shadow.save(paths[-1])
    return paths

def render_line(img, audio, text, mood, out, idx, start):
    color, grade = MOODS[mood][3:]
    dur = duration(audio) + 0.6
    frames = int(dur * FPS) + 1
    with open(audio + ".json", encoding="utf-8") as f:
        spoken = [t for _, t in json.load(f)]
    words = text.split()
    pngs = word_pngs(words, color, out + ".w", mood)
    if idx % 2:                       # রেফারেন্সের মতো মাঝে মাঝে সাদাকালো
        grade = "hue=s=0,eq=brightness=-0.08:contrast=1.08"
    zoom = f"min(1.02+0.00035*(on+{int(start * FPS)}),1.20)"
    graph = [f"[0:v]scale=2160:3840:flags=lanczos,zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':"
             f"y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},{grade},"
             f"boxblur=18:2:enable='lt(t,0.22)',vignette=PI/4.5,noise=alls=5:allf=t,"
             f"fade=t=in:d=0.3[v0]"]
    inputs = ["-i", img, "-i", audio]
    for i, png in enumerate(pngs):
        at = spoken[i] if i < len(spoken) else dur * i / len(words)
        inputs += ["-framerate", str(FPS), "-loop", "1", "-t", f"{dur:.2f}", "-i", png]
        graph.append(f"[{i + 2}:v]format=rgba,fade=t=in:st={at:.2f}:d=0.35:alpha=1[w{i}]")
        graph.append(f"[v{i}][w{i}]overlay=eof_action=repeat[v{i + 1}]")
    last = f"v{len(pngs)}"
    layers = [("dust.png", "x=0:y='-mod((t+%.2f)*25,1920)'" % start),
              ("dust.png", "x=0:y='1920-mod((t+%.2f)*25,1920)'" % start)]
    if idx == 0:
        layers.append(("leak.png", "x='t*120':y=0"))
    for k, (name, where) in enumerate(layers):
        n = len(pngs) + 2 + k
        inputs += ["-framerate", str(FPS), "-loop", "1", "-t", f"{dur:.2f}",
                   "-i", os.path.join(os.path.dirname(out), name)]
        fade = ",fade=t=out:st=0.4:d=1.2:alpha=1" if name == "leak.png" else ""
        graph.append(f"[{n}:v]format=rgba{fade}[o{k}]")
        graph.append(f"[{last}][o{k}]overlay={where}:eof_action=pass[f{k}]")
        last = f"f{k}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs,
                    "-filter_complex", ";".join(graph), "-map", f"[{last}]", "-map", "1:a",
                    "-af", "apad", "-t", f"{dur:.2f}", "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out], check=True)
    return dur

def concat(clips, out, tmp):
    lst = os.path.join(tmp, "clips.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{c}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", out], check=True)

def add_music(video, mood, out):
    """কণ্ঠ চলার সময় মিউজিক নিজে থেকেই নিচু হয়"""
    dur = duration(video)
    music = out + ".wav"
    auto.make_music(mood, dur, music, int(dur * 1000))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", music, "-filter_complex",
           f"[0:a]asplit[v][key];[1:a]volume=0.4,afade=t=in:d=1,afade=t=out:st={max(dur - 2, 0):.2f}:d=2[m];"
           "[m][key]sidechaincompress=threshold=0.03:ratio=5:release=500[d];"
           "[v][d]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5[a]"]
    cmd += ["-map", "0:v", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "copy", "-c:a", "aac",
            "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)

JOB = os.path.join(BASE, "job")   # ডিস্কে থাকে, তাই রিস্টার্টের পরও কাজ চালু রাখা যায়
STATE = os.path.join(JOB, "state.json")
MAX_ATTEMPTS = 4

def save(state):
    with open(STATE + ".part", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(STATE + ".part", STATE)

def build(state):
    data, clips, start = state["script"], [], 0.0
    mood = data["mood"]
    img = os.path.join(JOB, "bg.png")
    if not os.path.exists(img):
        make_image(data["image_prompt_en"], state["seed"], img + ".part")
        os.replace(img + ".part", img)
    auto.overlays(JOB, state["seed"])
    for i, line in enumerate(data["lines"]):
        aud, clip = os.path.join(JOB, f"{i}.mp3"), os.path.join(JOB, f"{i}.mp4")
        if not os.path.exists(aud):
            make_voice(line, mood, aud)
        if not os.path.exists(clip):
            part = os.path.join(JOB, f"{i}.part.mp4")
            render_line(img, aud, line, mood, part, i, start)
            os.replace(part, clip)
        start += duration(clip)
        clips.append(clip)
    final = os.path.join(JOB, "final.mp4")
    if not os.path.exists(final):
        voice = os.path.join(JOB, "voice.mp4")
        concat(clips, voice, JOB)
        part = os.path.join(JOB, "final.part.mp4")
        add_music(voice, mood, part)
        os.replace(part, final)
    return final

def finish():
    final = os.path.join(JOB, "final.mp4")
    if os.path.exists(final):
        os.makedirs(OUTBOX, exist_ok=True)
        shutil.move(final, os.path.join(OUTBOX, time.strftime("short_%Y%m%d_%H%M%S.mp4")))
        for old in sorted(os.listdir(OUTBOX))[:-3]:
            os.remove(os.path.join(OUTBOX, old))
    shutil.rmtree(JOB, ignore_errors=True)

def run_job():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            if "lines" not in json.load(f)["script"]:   # পুরোনো ফরম্যাটের জব বাদ
                shutil.rmtree(JOB)
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    else:
        os.makedirs(JOB, exist_ok=True)
        state = {"script": make_script(), "seed": random.randint(1, 10**6),
                 "status": {}, "attempts": 0}
    state["attempts"] += 1
    save(state)
    data = state["script"]
    try:
        if state["attempts"] > MAX_ATTEMPTS:
            uploaders.notify(f"⚠️ {MAX_ATTEMPTS} বার চেষ্টার পরও অসম্পূর্ণ, বাদ দিলাম: {data['title']}")
            finish()
            return True
        final = build(state)
        complete, report = uploaders.publish_all(final, data, state["status"], lambda: save(state))
        uploaders.notify(f"🎬 {data['title']}\n\n" + "\n".join(report), final)
        if complete:
            if store.enabled():
                stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
                store.save_video(final, stamp, {
                    "title": data["title"], "mood": data["mood"], "lines": data["lines"],
                    "description": data.get("description"), "posted_at": stamp,
                    "ids": {k[3:]: v for k, v in state["status"].items() if k.startswith("id_") and v}})
            finish()
        return complete
    except Exception as e:
        uploaders.notify(f"❌ পাইপলাইন থেমেছে, পরের রানে এখান থেকে শুরু হবে: {uploaders.safe(e)}")
        return False

def main():
    if not features.check("raqm"):
        uploaders.notify("❌ Pillow-এ raqm নেই, বাংলা লেখা ভেঙে যাবে")
        sys.exit(1)
    had_pending = os.path.exists(STATE)
    ok = True
    if had_pending:            # আগে বাকি কাজ শেষ
        ok = run_job()
    if os.environ.get("MODE") == "analyze":
        try:
            analytics.run()
        except Exception as e:
            uploaders.notify(f"❌ বিশ্লেষণ ব্যর্থ: {uploaders.safe(e)}")
            ok = False
    elif not os.path.exists(STATE):
        ok = run_job() and ok  # তারপর নতুন ভিডিও
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
