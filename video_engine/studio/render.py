"""অডিও (আগে), প্রিভিউ ও ফাইনাল রেন্ডার। আঁকে stage.js explicit মোডে, রেন্ডার করে Remotion।"""
import os, json, subprocess
from behaviors import registry
from job import duration
from .project import digest, write, read

FPS, ANIM = 30, 12
PREVIEW_W = 360

def make_audio(p, only=None):
    from tools import audio_tools
    story, audio = p.story(), p.audio()
    voices = {c["id"]: c.get("voice") or "male" for c in story["characters"]}
    done, failed = {}, {}
    os.makedirs(p.path("audio"), exist_ok=True)
    for ln in story["lines"]:
        if only and ln["id"] not in only:
            continue
        key = digest(ln["text"], ln["actor"], ln.get("emotion"))
        old = audio.get(ln["id"])
        if not (old and old["key"] == key and os.path.exists(old["path"])):
            path = p.path("audio", f"{ln['id']}_{key}.mp3")
            try:
                voice = story.get("narrator_voice", "female") if ln["actor"] == "narrator" else voices[ln["actor"]]
                audio_tools._audio_llm(ln["text"], path, voice, ln.get("emotion", "neutral"), .7)
                audio[ln["id"]] = {"key": key, "path": path, "duration": round(duration(path), 3)}
            except Exception as e:
                failed[ln["id"]] = f"{type(e).__name__}: {str(e)[:200]}"
                continue
        done[ln["id"]] = audio[ln["id"]]["duration"]
    write(p.path("audio", "audio.json"), audio)
    return {"durations": done, "failed": failed}

def assets(folder, shot, p):
    """এই শটের চরিত্র ও পরিবেশের ছবি (ক্যাশ হয়) → manifest-এর অংশ"""
    import asset_processing as ap, svg_puppet, scenery, frame
    os.makedirs(folder, exist_ok=True)
    chars = {c["id"]: c for c in p.story()["characters"]}
    items = []
    for a in shot["actors"]:
        source = svg_puppet.find(chars[a["id"]]["asset"])
        meta = {"svg": source, "path": os.path.join(folder, a["id"] + ".png"), "facing": "front", "style": "cartoon"}
        items += ap.puppets({"items": [{"kind": "character", "id": a["id"], "variant": "main", "meta": meta}]})["items"]
    ap.rig({"items": items})
    ap.sprite_sheet({"items": items, "folder": folder})
    man = ap.export({"items": items, "folder": folder})["manifest"]
    size = [round(v * 1.15) for v in frame.size()]
    man["bg"] = scenery.render(registry.files("scenes")[shot["environment"]["scene"]], folder, *size)
    return man

def spec(p, shot, res, man):
    env, D = shot["environment"], res["duration"]
    frames = max(int(round(D * FPS)), 2)
    levels = [0.0] * int(D * ANIM + 1)
    from video_shuter import envelope
    for t in res["talk"]:
        for i, v in enumerate(envelope(t["audio"])):
            j = int(t["t0"] * ANIM) + i
            if j < len(levels):
                levels[j] = v
    cast = {a["id"]: a for a in shot["actors"]}
    actors = []
    for row in res["timeline"]["actors"]:
        a, ch = cast[row["id"]], man["chars"][row["id"]]
        rig = ch["variants"]["main"]
        right = a.get("facing", "right") == "right"
        actors.append({"id": a["id"], "sheet": ch["sheet"], "rig": rig, "views": {v: r for v, r in ch["variants"].items() if v != "main"},
                       "x": a["at"], "speaking": False, "emotion": a.get("emotion", "neutral"), "enter": False, "phase": len(a["id"]) % 6,
                       "flip": rig["facing"] in ("left", "right") and (rig["facing"] == "left") == right,
                       "tall": p.actors(shot)[a["id"]]["tall"]})
    bg = man["bg"]
    time_ = env.get("time", "day")
    return {"explicit": True, "frames": frames, "bg": bg["image"], "scenery": bg["layers"], "night": time_ == "night",
            "ground": bg["ground_y"], "person": bg["person_height"], "tint": {"day": 0xffffff, "dusk": 0xffdcc8, "night": 0x8ca0ff}[time_],
            "angle": env.get("scale", "wide"), "camera": "none", "emotion": "neutral", "actors": actors, "props": [], "env": levels,
            "speech": D + 1, "words": [], "emphasis": [], "bubble": None, "transition": shot.get("transition", "cut"), "seed": 7,
            "gesture": "none", "effect": env.get("weather", "none"), "lead": 0, "talk": res["talk"], "timeline": res["timeline"]}

def shot_audio(res, out):
    """শটের দৈর্ঘ্যের সমান শব্দ: প্রতিটি সংলাপ নিজের সময়ে"""
    D = res["duration"]
    args = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-t", f"{D:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    chains = []
    for i, t in enumerate(res["talk"], 1):
        args += ["-i", t["audio"]]
        chains.append(f"[{i}]adelay={int(t['t0'] * 1000)}:all=1,aformat=sample_rates=48000:channel_layouts=stereo[a{i}]")
    n = len(res["talk"])
    mix = "".join(f"[a{i}]" for i in range(1, n + 1))
    graph = ";".join(chains + [f"[0]{mix}amix=inputs={n + 1}:duration=first:normalize=0[out]"])
    subprocess.run(args + ["-filter_complex", graph, "-map", "[out]", "-t", f"{D:.3f}", out], check=True)

def probe_errors(qa, timeline):
    """আসল আঁকা ফ্রেমের মাপে ধরা ভুল (হাত পৌঁছায়নি, ফ্রেমের বাইরে ইত্যাদি)"""
    return [{"code": "render", "at": "probe", "message": m, "t": None, "who": None} for m in qa["issues"]]

def _probe(studio, spec_):
    """আঁকা ফ্রেমের মাপ (QA) → ভুলের তালিকা"""
    from qa import animation_checks
    errors = []
    page = studio.page(spec_, errors)
    try:
        qa = animation_checks.check([page.evaluate("k => window.stage.probe(k)", k) for k in animation_checks.sample_frames(spec_["frames"])], spec_["timeline"])
        if errors:
            raise RuntimeError("মঞ্চের ভুল: " + "; ".join(errors[-3:]))
        return probe_errors(qa, spec_["timeline"])
    finally:
        page.close()

def _mux(video, audio, out, preview):
    """Remotion-এর শব্দহীন ভিডিও + শটের শব্দ (প্রিভিউ ছোট করে)"""
    codec = ["-vf", f"scale={PREVIEW_W}:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p"] if preview else ["-c:v", "copy"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", audio, *codec, "-c:a", "aac", "-shortest", "-f", "mp4", out + ".part"], check=True)
    os.replace(out + ".part", out)

def render(p, ids, preview):
    import video_shuter as vs
    kind = "preview" if preview else "final"
    folder = p.path(kind)
    os.makedirs(folder, exist_ok=True)
    state = read(p.path("preview", "state.json"), {})
    clips, report = [], {}
    ready = []
    for sid in ids:                              # ছবি আগে: এগুলোও ব্রাউজার খোলে, একটার ভেতরে আরেকটা চলে না
        shot, res = p.shot(sid), p.compile(sid)
        if res["errors"]:
            report[sid] = res["errors"]
            continue
        ready.append((sid, shot, res, spec(p, shot, res, assets(p.path("processed"), shot, p))))
    jobs = []
    with vs._Browser() as studio:
        for sid, shot, res, sp in ready:
            audio, out = os.path.join(folder, sid + ".wav"), os.path.join(folder, sid + ".mp4")
            shot_audio(res, audio)
            report[sid] = _probe(studio, sp)
            jobs.append((sp, os.path.join(folder, sid + ".silent.mp4"), audio, out))
            clips.append(out)
            if preview:
                state[sid] = {"hash": digest(shot, p.story()), "errors": report[sid]}
    if jobs:
        for job in jobs:                                   # পুরোনো ক্লিপ যেন নতুন বলে ধরা না হয়
            if os.path.exists(job[1]):
                os.remove(job[1])
        vs.record([(j[0], j[1]) for j in jobs], 80 * 60, step=3 if preview else 1, preset="veryfast" if preview else "medium")
        for _, silent, audio, out in jobs:
            if not os.path.exists(silent):
                raise RuntimeError(f"রেন্ডার ব্যর্থ: {silent}.error.json দেখুন")
            _mux(silent, audio, out, preview)
            os.remove(silent)
    if preview:
        write(p.path("preview", "state.json"), state)
    return clips, report

def final(p):
    """শর্ত: সব শট যাচাই পাস, অন্তত একটা চালু প্রিভিউ, কোনো প্রিভিউয়ে রেন্ডার-ভুল নেই"""
    bad = {s: e for s, e in p.validate().items() if e}
    if bad:
        return {"ok": False, "why": "যাচাই পাস করেনি", "errors": bad}
    state = read(p.path("preview", "state.json"), {})
    fresh = {s: v for s, v in state.items() if p.shot(s) and v["hash"] == digest(p.shot(s), p.story())}
    if not fresh or any(v["errors"] for v in fresh.values()):
        return {"ok": False, "why": "আগে preview দিন (ভুল থাকলে শুধরে আবার)", "errors": {s: v["errors"] for s, v in fresh.items() if v["errors"]}}
    clips, report = render(p, [s["id"] for s in p.story()["shots"]], False)
    bad = {s: e for s, e in report.items() if e}
    if bad:
        return {"ok": False, "why": "রেন্ডারের মাপে ভুল", "errors": bad}
    listing, out = p.path("final", "list.txt"), p.path("final.mp4")
    with open(listing, "w", encoding="utf-8") as f:
        f.writelines(f"file '{os.path.abspath(c)}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", out], check=True)
    return {"ok": True, "video": out}
