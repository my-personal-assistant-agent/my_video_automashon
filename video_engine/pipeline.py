import os, sys, json, hashlib, time, shutil, random, asyncio, subprocess
import requests, edge_tts
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageFilter, features
import uploaders, auto, providers, store, analytics, agent, knowledge, voice, toon, toon3d, cutout, parallax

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
    "thriller":     ("bn-BD-PradeepNeural", "+0%", "-2Hz", (255, 235, 235), "eq=saturation=0.7:contrast=1.15:brightness=-0.12,colorbalance=rs=.06"),
    "funny":        ("bn-BD-NabanitaNeural", "+6%", "+2Hz", (255, 235, 80), "eq=saturation=1.25:brightness=0.02"),
}

HISTORY = os.path.join(BASE, "history.json")

def past_titles():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)[-40:]
    except (OSError, ValueError):
        return []

def make_image(text, seed, path):
    source = providers.image(text, seed, path)
    if source == "gradient":
        uploaders.notify("⚠️ ছবির সব উৎস ব্যর্থ, সাধারণ ব্যাকগ্রাউন্ড ব্যবহার হলো")

def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "csv=p=0", path], text=True)
    return float(out)

def word_pngs(words, color, prefix, mood):
    """শব্দগুলো উপরে ও নিচে দুই ভাগে সাজানো; প্রতিটা শব্দের আলাদা স্বচ্ছ লেয়ার"""
    font = ImageFont.truetype(auto.font_path(mood, FONT) if os.environ.get("FANCY_FONT") else FONT, 124)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    half = (len(words) + 1) // 2
    pos = []
    for group, y in ((words[:half], 330), (words[half:], 1280)):
        rows, row = [], []
        for w in group:
            if row and probe.textlength(" ".join(row + [w]), font=font) > W - 140:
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

SANS = "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf"
CAMERA = {      # (জুম, x, y): on = ফ্রেম নম্বর, n = মোট ফ্রেম
    "zoom_in":   ("min(1.0+0.0006*on,1.12)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "zoom_out":  ("max(1.12-0.0006*on,1.0)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "pan_left":  ("1.1", "(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)"),
    "pan_right": ("1.1", "(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),
    "tilt_up":   ("1.1", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/{n})"),
    "tilt_down": ("1.1", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*on/{n}"),
    "static":    ("1.0", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
}

def caption_png(text, emphasis, path, bottom=1560):
    """গাঢ় গোলাকার বাক্সে সাদা লেখা, মূল শব্দ হলুদ"""
    font = ImageFont.truetype(SANS if os.path.exists(SANS) else FONT, 72)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    space, rows, row = probe.textlength(" ", font=font), [], []
    for w in text.split():
        width = sum(probe.textlength(x, font=font) for x in row + [w]) + space * len(row)
        if row and width > 820:
            rows.append(row)
            row = []
        row.append(w)
    rows.append(row)
    line_h, pad = 112, 44
    box_w = max(sum(probe.textlength(x, font=font) for x in r) + space * (len(r) - 1) for r in rows) + pad * 2
    box_h = line_h * len(rows) + pad
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0, y0 = (W - box_w) / 2, bottom - box_h
    d.rounded_rectangle((x0, y0, x0 + box_w, y0 + box_h), radius=36, fill=(10, 10, 20, 190))
    for r, row in enumerate(rows):
        x = (W - (sum(probe.textlength(w, font=font) for w in row) + space * (len(row) - 1))) / 2
        for w in row:
            hot = any(e and e in w for e in emphasis)
            d.text((x, y0 + pad / 2 + r * line_h), w, font=font, fill=(255, 214, 10) if hot else (255, 255, 255))
            x += probe.textlength(w, font=font) + space
    img.save(path)

def render_explainer(scene, img, img_end, audio, out):
    dur = duration(audio) + scene.get("pause_after", 0.35)
    n = max(int(dur * FPS), 1)
    z, x, y = CAMERA[scene["camera"]]
    cam = (f"scale=1620:2880:flags=lanczos,zoompan=z='{z}':x='{x.format(n=n)}':"
           f"y='{y.format(n=n)}':d={n}:s={W}x{H}:fps={FPS}")
    cap = out + ".cap.png"
    caption_png(scene["narration_bn"], scene["emphasis"], cap)
    base = None
    if parallax.enabled():                         # ২.৫ডি: গভীরতা-ভিত্তিক ক্যামেরা (ব্যর্থ হলে আগের জুম)
        try:
            base = parallax.make_base(img, dur, scene["camera"], out + ".px.mp4", img_end)
        except Exception as e:
            print("প্যারালাক্স ব্যর্থ, সাধারণ জুম:", type(e).__name__, str(e)[:120])
    inputs = ["-i", base or img, "-i", audio, "-framerate", str(FPS), "-loop", "1", "-t", f"{dur:.2f}", "-i", cap]
    graph = ["[0:v]null[a]" if base else f"[0:v]{cam}[a]"]
    last = "a"
    if img_end and not base:                      # আগে/পরে: মাঝপথে ক্রসফেড
        inputs += ["-i", img_end]
        graph += [f"[3:v]{cam},format=rgba,fade=t=in:st={dur * 0.45:.2f}:d=0.4:alpha=1[b]",
                  "[a][b]overlay=eof_action=pass[ab]"]
        last = "ab"
    tr = {"flash": ",fade=t=in:d=0.12:color=white", "fade": ",fade=t=in:d=0.3",
          "blur": ",boxblur=14:2:enable='lt(t,0.2)'", "cut": ""}[scene["transition"]]
    graph += [f"[2:v]format=rgba,fade=t=in:st=0.1:d=0.2:alpha=1[c]",
              f"[{last}][c]overlay=eof_action=repeat,format=yuv420p{tr}[v]"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(graph),
                    "-map", "[v]", "-map", "1:a", "-af", "apad", "-t", f"{dur:.2f}", "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out], check=True)
    if base and os.path.exists(base):
        os.remove(base)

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
    base = None
    if parallax.enabled():
        try:
            base = parallax.make_base(img, dur, ["zoom_in", "pan_right", "zoom_out", "pan_left"][idx % 4], out + ".px.mp4", None, phase=idx * .37)
        except Exception as e:
            print("প্যারালাক্স ব্যর্থ, সাধারণ জুম:", type(e).__name__, str(e)[:120])
    tail = f"boxblur=18:2:enable='lt(t,0.22)',vignette=PI/4.5,noise=alls=5:allf=t,fade=t=in:d=0.3[v0]"
    graph = [f"[0:v]{grade},{tail}" if base else
             f"[0:v]scale=2160:3840:flags=lanczos,zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':"
             f"y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},{grade},{tail}"]
    inputs = ["-i", base or img, "-i", audio]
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
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out], check=True)
    if base and os.path.exists(base):
        os.remove(base)
    return dur

def concat(clips, out, tmp):
    lst = os.path.join(tmp, "clips.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{c}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", out], check=True)

def bed(src, dur, lufs, out, palindrome=False, soften=False):
    """যেকোনো ট্র্যাককে একই জোরে এনে ঠিক ভিডিওর দৈর্ঘ্যের 'বিছানা' বানানো (জোরের ওঠানামা ও ক্লিক ছাড়া)"""
    if palindrome:      # অ্যাম্বিয়েন্স: সামনে + উল্টো জুড়ে দিলে ঘোরানোর জোড়ায় কোনো ক্লিক হয় না
        work = out + ".pal.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-t", "20", "-filter_complex",
                        "[0:a]asplit[a][b];[b]areverse[r];[a][r]concat=n=2:v=0:a=1[o]", "-map", "[o]",
                        "-ar", "44100", "-ac", "2", work], check=True)
        src = work
    fade = f"afade=t=in:d=1.5,afade=t=out:st={max(dur - 2.5, 0):.2f}:d=2.5"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src, "-t", f"{dur:.2f}",
                    "-af", f"{'lowpass=f=7500,' if soften else ''}loudnorm=I={lufs}:TP=-3:LRA=7,aresample=48000,{fade}",
                    "-ac", "2", out], check=True)
    return out

def loudness_pass(src_audio, video, out, target=-14.0):
    """দুই-পাস লিনিয়ার লাউডনেস: নীরব অংশের ফিসফিসানি ওপরে তোলে না (এক-পাস loudnorm এটা করত)"""
    base = f"loudnorm=I={target}:TP=-2.0:LRA=11"
    af = base
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", src_audio, "-af", base + ":print_format=json",
                            "-f", "null", "-"], capture_output=True, text=True, check=True)
        m = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
        af = (f"{base}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
              f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    except Exception as e:
        print("দুই-পাস লাউডনেস হয়নি, এক-পাসে:", type(e).__name__)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", src_audio, "-map", "0:v", "-map", "1:a",
                    "-af", af + ",alimiter=limit=0.8:level=disabled", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "48000", "-movflags", "+faststart", out], check=True)

def add_music(video, mood, out, level=0.14, music_plan=None, ambience=None, cuts=None):
    """কণ্ঠ + (মিউজিক) + (পরিবেশের শব্দ)। মিউজিক কণ্ঠের নিচে ধীরে নামে ও ধীরে ওঠে, তাই ছবি বদলের বিরতিতে হঠাৎ ফুলে ওঠে না"""
    dur = duration(video)
    choice = (music_plan or {}).get("choice", "synth")
    track = (music_plan or {}).get("path")
    if choice == "library" and not (track and os.path.exists(track)):
        print("লাইব্রেরি ট্র্যাক নেই, নিজস্ব মিউজিক ব্যবহার হবে")
        choice = "synth"
    amb_path = (ambience or {}).get("path")
    if not (amb_path and os.path.exists(amb_path)):
        amb_path = None
    soft = level < 0.14
    inputs, parts, labels = ["-i", video], [], ["[v]"]
    parts.append("[0:a]asplit[v][key]" if choice != "none" else "[0:a]anull[v]")
    n = 1
    if choice != "none":
        if choice == "library":
            m = bed(track, dur, -27 if soft else -23, out + ".music.wav", soften=True)
        else:
            raw = out + ".synth.wav"
            auto.make_music(mood, dur, raw, int(dur * 1000))
            m = bed(raw, dur, -27 if soft else -23, out + ".music.wav", soften=True)
        inputs += ["-i", m]
        parts += [f"[{n}:a]anull[m]", "[m][key]sidechaincompress=threshold=0.03:ratio=3:attack=80:release=1500[d]"]
        labels.append("[d]")
        n += 1
    if amb_path:
        a = bed(amb_path, dur, -29, out + ".amb.wav", palindrome=True)
        inputs += ["-i", a]
        parts.append(f"[{n}:a]anull[amb]")
        labels.append("[amb]")
        n += 1
    if cuts is not None and os.environ.get("TRANSITION_SFX") != "0":
        import sfx
        sfx.make(dur, cuts, out + ".sfx.wav", seed=int(dur * 1000))
        inputs += ["-i", out + ".sfx.wav"]
        parts.append(f"[{n}:a]anull[sfx]")
        labels.append("[sfx]")
        n += 1
    mix = out + ".mix.wav"
    if len(labels) == 1:        # শুধু কণ্ঠ
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vn", "-ac", "2", "-ar", "48000", mix], check=True)
    else:
        parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[a]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + inputs + ["-filter_complex", ";".join(parts),
                        "-map", "[a]", "-t", f"{dur:.2f}", "-ac", "2", "-ar", "48000", mix], check=True)
    loudness_pass(mix, video, out)
    os.remove(mix)

JOB = os.path.join(BASE, "job")   # ডিস্কে থাকে, তাই রিস্টার্টের পরও কাজ চালু রাখা যায়
STATE = os.path.join(JOB, "state.json")
MAX_ATTEMPTS = 4

def save(state):
    with open(STATE + ".part", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(STATE + ".part", STATE)

MAX_REVIEWS = 2

def key(*parts):
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:10]

def build_toon(state, plan, auds):
    """২ডি টুন বা ৩ডি টুন: দুটোর স্টুডিও একই ইন্টারফেস (render)"""
    clips, studio = [], None
    mood, is3d, iscut = plan["mood"], plan["format"] == "toon3d", plan["format"] == "cutout"
    scene_studio = toon3d.Studio3D(plan, state["seed"]) if is3d else None     # ৩ডি-তে দৃশ্যের স্থান/সময় আগের দৃশ্য থেকে ঠিক হয়
    for i, sc in enumerate(plan["scenes"]):
        ids = toon.ids_for(plan, i)
        prev = toon.ids_for(plan, i - 1) if i else []
        world = (scene_studio.kinds[i], scene_studio.times[i], plan.get("world")) if is3d else (json.dumps(plan.get("cutout"), sort_keys=True, default=str) if iscut else "")
        sig = key(plan["format"], i, json.dumps(sc, ensure_ascii=False), json.dumps(plan["characters"], ensure_ascii=False),
                  ids, prev, auds[i], mood, state["seed"], json.dumps(world, ensure_ascii=False, default=str), "v3d2" if is3d else ("vcut1" if iscut else ""))
        clip = os.path.join(JOB, f"clip_{sig}.mp4")
        if not os.path.exists(clip):
            studio = studio or (scene_studio if is3d else cutout.StudioCutout(plan, state["seed"]) if iscut else toon.Studio(plan, state["seed"]))
            cap = clip + ".cap.png"
            caption_png(sc["narration_bn"], sc["emphasis"], cap, bottom=1810)
            part = clip + ".part.mp4"
            studio.render(i, auds[i], sc["pause_after"], cap, part)
            os.replace(part, clip)
        clips.append(clip)
    return clips

def build_pictures(state, plan, auds):
    clips, imgs = [], {}
    fmt, mood, bible = plan["format"], plan["mood"], plan["style_bible"]
    look = plan.get("look_en") or ("flat 2D vector cartoon illustration, thick clean outlines, bright simple background, "
            "expressive characters" if fmt == "explainer" else
            "cinematic photography, 85mm, shallow depth of field, moody film colour grading, soft light")
    auto.overlays(JOB, state["seed"])
    def picture(prompt):
        path = os.path.join(JOB, f"img_{key(bible, prompt, state['seed'])}.png")
        if not os.path.exists(path):
            make_image(f"{bible}. {prompt}. {look}, vertical composition, no text, no watermark",
                       state["seed"], path + ".part")
            os.replace(path + ".part", path)
        return path
    for i, sc in enumerate(plan["scenes"]):
        img = imgs[sc["image_ref"]] if sc.get("image_ref") is not None else picture(sc["image_prompt_en"])
        imgs[i] = img
        end = picture(sc["image_prompt_end_en"]) if sc.get("image_prompt_end_en") else None
        clip = os.path.join(JOB, f"clip_{key(fmt, i, json.dumps(sc, ensure_ascii=False), img, end, auds[i], mood)}.mp4")
        if not os.path.exists(clip):
            part = clip + ".part.mp4"
            if fmt == "explainer":
                render_explainer(sc, img, end, auds[i], part)
            else:
                render_line(img, auds[i], sc["narration_bn"], mood, part, i, 0.0)
            os.replace(part, clip)
        clips.append(clip)
    return clips

MAX_MB = 45

def shrink(path):
    """ফাইল ৪৫MB-এর বেশি হলে ছবির বিটরেট কমিয়ে ছোট করা (প্ল্যাটফর্ম ও Telegram-এর সীমার জন্য)"""
    if os.path.getsize(path) <= MAX_MB * 1_000_000:
        return
    tmp = path + ".small.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-c:v", "libx264", "-preset", "medium",
                    "-crf", "24", "-maxrate", "5M", "-bufsize", "10M", "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", tmp], check=True)
    os.replace(tmp, path)

def build(state):
    """শুধু বদলে যাওয়া দৃশ্য আবার তৈরি হয়; বাকিগুলো ক্যাশ থেকে আসে"""
    plan = state["script"]
    auds, engine = voice.synth_all(plan, JOB)
    clips = build_toon(state, plan, auds) if plan["format"] in ("toon", "toon3d", "cutout") else build_pictures(state, plan, auds)
    final = os.path.join(JOB, "final.mp4")
    if not os.path.exists(final):
        voice_mix = os.path.join(JOB, "voice.mp4")
        concat(clips, voice_mix, JOB)
        part = os.path.join(JOB, "final.part.mp4")
        t, cuts = 0.0, []
        for c in clips[:-1]:
            t += duration(c)
            cuts.append(round(t, 2))
        add_music(voice_mix, plan["mood"], part, 0.10 if plan["music_intensity"] == "soft" else 0.18, plan.get("music"), plan.get("ambience"), cuts)
        shrink(part)
        os.replace(part, final)
    return final, clips

def produce(state):
    """রেন্ডার, নিজে দেখা, ভুল ধরা, সংশোধন: সর্বোচ্চ MAX_REVIEWS বার"""
    state.setdefault("rounds", 0)
    while True:
        final, clips = build(state)
        if state["rounds"] >= MAX_REVIEWS or state.get("approved"):
            return final
        try:
            verdict = agent.review(state["script"], clips, JOB, duration(final))
        except Exception as e:
            print("যাচাই চলেনি, এভাবেই পাঠানো হবে:", uploaders.safe(e))
            state["approved"] = True
            save(state)
            return final
        state["rounds"] += 1
        state.setdefault("verdicts", []).append(verdict)
        if verdict.get("approved") or not verdict.get("issues"):
            state["approved"] = True
        else:
            try:
                state["script"] = agent.revise(state["script"], verdict["issues"])
                for f in ("final.mp4", "voice.mp4"):
                    if os.path.exists(os.path.join(JOB, f)):
                        os.remove(os.path.join(JOB, f))
            except Exception as e:
                print("সংশোধন চলেনি:", uploaders.safe(e))
                state["approved"] = True
        save(state)
        if state.get("approved"):
            return build(state)[0]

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
            if "format" not in json.load(f)["script"]:   # পুরোনো ফরম্যাটের জব বাদ
                shutil.rmtree(JOB)
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    else:
        os.makedirs(JOB, exist_ok=True)
        titles = past_titles()
        report = {}
        try:
            if store.enabled():
                report = store.latest_report()
                titles += [r.get("title") for _, r in store.records()]
        except Exception as e:
            print("HF পড়া যায়নি:", type(e).__name__)
        plan = agent.make_plan(titles, report)
        with open(HISTORY, "w", encoding="utf-8") as f:
            json.dump(past_titles() + [plan["title"]], f, ensure_ascii=False)
        state = {"script": plan, "seed": random.randint(1, 10**6),
                 "status": {}, "attempts": 0}
    state["attempts"] += 1
    save(state)
    data = state["script"]
    try:
        if state["attempts"] > MAX_ATTEMPTS:
            uploaders.notify(f"⚠️ {MAX_ATTEMPTS} বার চেষ্টার পরও অসম্পূর্ণ, বাদ দিলাম: {data['title']}")
            finish()
            return True
        final = produce(state)
        data = state["script"]
        complete, report = uploaders.publish_all(final, data, state["status"], lambda: save(state))
        uploaders.notify(f"🎬 {data['title']}\n\n" + "\n".join(report), final)
        if complete:
            if store.enabled():
                stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
                store.save_video(final, stamp, {
                    "title": data["title"], "mood": data["mood"], "format": data["format"], "lines": data["lines"],
                    "plan": data["scenes"], "brief": data.get("brief"), "experiment": data.get("experiment", ""), "review": [v.get("score") for v in state.get("verdicts", [])],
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
        try:
            knowledge.run()
        except Exception as e:
            uploaders.notify(f"❌ শেখার ধাপ ব্যর্থ: {uploaders.safe(e)}")
    elif not os.path.exists(STATE):
        ok = run_job() and ok  # তারপর নতুন ভিডিও
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
