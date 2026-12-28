"""Video Render এজেন্ট (LangGraph StateGraph): সব অডিও ও ভিডিও একসাথে করে .mp4।

voice_track → join_video → mix_master (মিউজিক + পরিবেশ + হুশ শব্দ + লাউডনেস) → finalize (ছোট করা ও যাচাই) → END
শুধু ffmpeg-এর হিসাব, তাই এই এজেন্টে LLM কল নেই।
"""
import os, json, wave, random, subprocess
from typing import TypedDict
import numpy as np
import sfx
import brand
from job import duration

MAX_MB = 45
MUSIC = {"romantic": (57, [(0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14)], 3.2, 4),
         "sad": (57, [(0, 3, 7), (8, 12, 15), (3, 7, 10), (10, 14, 17)], 4.0, 3),
         "motivational": (60, [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)], 2.0, 6),
         "devotional": (50, [(0, 7, 12), (5, 12, 17), (0, 7, 12), (7, 14, 19)], 5.0, 1),
         "story": (60, [(0, 4, 7), (5, 9, 12), (9, 12, 16), (7, 11, 14)], 2.8, 3),
         "thriller": (52, [(0, 3, 6), (1, 4, 8), (0, 3, 6), (-2, 1, 5)], 4.0, 1),
         "funny": (62, [(0, 4, 7), (5, 9, 12), (7, 11, 14), (0, 4, 7)], 1.6, 4)}

def make_music(mood, seconds, out, seed):
    """নিজস্ব সিন্থ মিউজিক, তাই অন্যের গান ব্যবহার করতে হয় না"""
    rng = random.Random(seed)
    sr = 44100
    root, chords, step, density = MUSIC[mood]
    root += rng.choice([-2, 0, 2, 3])
    n = int(sr * (seconds + 1))
    mix = np.zeros(n)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    def add(start, note, length, amp, attack, decay):
        a = int(start * sr)
        t = np.arange(min(int(length * sr), n - a)) / sr
        if len(t) == 0:
            return
        env = np.minimum(t / attack, 1) * np.exp(-t / decay) * np.minimum((t[-1] - t) / 0.2, 1)
        f = hz(note)
        mix[a:a + len(t)] += amp * env * (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t))
    for i in range(int(seconds / step) + 1):
        chord = chords[i % len(chords)]
        for iv in chord:
            add(i * step, root + iv, step + 0.6, 0.10, 1.2, 8)
    mix = np.convolve(mix, np.ones(40) / 40, mode="same")   # নরম, গরম সুর: উঁচু স্বর প্রায় কাটা (~১ kHz এর ওপরে ক্ষীণ)
    mix = mix / (np.abs(mix).max() or 1) * 0.6
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())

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
            make_music(mood, dur, raw, int(dur * 1000))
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
    if cuts is not None and os.environ.get("TRANSITION_SFX") == "1":   # ডিফল্টে বন্ধ: শুনতে নয়েজ লাগে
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

def shrink(path):
    """ফাইল ৪৫MB-এর বেশি হলে ছবির বিটরেট কমিয়ে ছোট করা (প্ল্যাটফর্ম ও Telegram-এর সীমার জন্য)"""
    if os.path.getsize(path) <= MAX_MB * 1_000_000:
        return
    tmp = path + ".small.mp4"
    rate = min(5_000_000, int(MAX_MB * 8_000_000 * .92 / duration(path)) - 192_000)    # লম্বা ভিডিওতেও সীমার ভেতরে
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-c:v", "libx264", "-preset", "medium",
                    "-crf", "24", "-maxrate", str(rate), "-bufsize", str(rate * 2), "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", tmp], check=True)
    os.replace(tmp, path)

def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)

def _concat(files, out):
    lst = out + ".txt"
    with open(lst, "w") as f:
        f.writelines(f"file '{os.path.abspath(c)}'\n" for c in files)
    _ff("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out)

# ---------------- গ্রাফের নোড ----------------
class S(TypedDict, total=False):
    plan: dict; clips: list; auds: list; job: str; voice: str; video: str; final: str

def clip_info(clip):
    try:
        with open(clip + ".json", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

def voice_track(s):
    """প্রতি দৃশ্যের কণ্ঠকে ঠিক সেই ক্লিপের দৈর্ঘ্যে (নীরবতা জুড়ে) এনে জোড়া"""
    parts = []
    for i, (aud, clip) in enumerate(zip(s["auds"], s["clips"], strict=True)):
        out = os.path.join(s["job"], f"voice_{i}.wav")
        lead = clip_info(clip).get("lead") or 0                # চরিত্র আগে কাজ করে, তারপর কথা
        af = f"adelay={int(lead * 1000)}:all=1,apad" if lead else "apad"
        _ff("-i", aud, "-af", af, "-t", f"{duration(clip):.4f}", "-ar", "48000", "-ac", "2", out)
        parts.append(out)
    out = os.path.join(s["job"], "voice_all.wav")
    _concat(parts, out)
    return {"voice": out}

def join_video(s):
    silent = os.path.join(s["job"], "silent.mp4")
    _concat(s["clips"], silent)
    out = os.path.join(s["job"], "voice.mp4")
    _ff("-i", silent, "-i", s["voice"], "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out)
    return {"video": out}

def mix_master(s):
    plan, t, cuts = s["plan"], 0.0, []
    for c in s["clips"][:-1]:
        t += duration(c)
        cuts.append(round(t, 2))
    part = os.path.join(s["job"], "final.part.mp4")
    add_music(s["video"], plan["mood"], part, 0.10 if plan.get("music_intensity") == "soft" else 0.18,
              plan.get("music"), plan.get("ambience"), cuts)
    return {"video": part}

def finalize(s):
    brand.stamp(s["video"], s["job"])                     # ওপরে ডান কোণে লোগো
    shrink(s["video"])
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", s["video"]]))
    if {x["codec_type"] for x in info["streams"]} < {"video", "audio"}:
        raise RuntimeError("চূড়ান্ত ফাইলে ছবি বা শব্দ নেই")
    final = os.path.join(s["job"], "final.mp4")
    os.replace(s["video"], final)
    return {"final": final}

def build_graph():
    from langgraph.graph import StateGraph, START, END
    g = StateGraph(S)
    names = [voice_track, join_video, mix_master, finalize]
    for fn in names:
        g.add_node(fn.__name__, fn)
    g.add_edge(START, "voice_track")
    for a, b in zip(names, names[1:]):
        g.add_edge(a.__name__, b.__name__)
    g.add_edge("finalize", END)
    return g.compile()

def run(plan, clips, auds, job):
    return build_graph().invoke({"plan": plan, "clips": clips, "auds": auds, "job": job})["final"]
