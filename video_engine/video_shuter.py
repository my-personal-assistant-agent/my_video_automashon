"""Video Shooter এজেন্ট (LangGraph StateGraph): PixiJS দিয়ে প্রতিটি দৃশ্যের (শব্দহীন) ভিডিও।

direct (_llm: প্রতি দৃশ্যের ভঙ্গি/ইফেক্ট) → timeline → shoot (Chromium + PixiJS → ffmpeg) → verify ─(বাদ পড়লে আবার)→ shoot
"""
import os, json, math, time, base64, hashlib, subprocess
from typing import TypedDict
import numpy as np
import requests
from llm import _llm
from job import duration
from timeline import timeline_validator as tv
from behaviors import library
from qa import animation_checks
import scene_planner

E = os.environ.get
BASE = os.path.dirname(os.path.abspath(__file__))
import frame
W, H = frame.size()
FPS, ANIM_FPS = 30, 12
PIXI_VERSION = "8.23.0"
PIXI_URL = f"https://cdn.jsdelivr.net/npm/pixi.js@{PIXI_VERSION}/dist/pixi.min.js"
ORIGIN = "http://stage.local/"
GESTURES = ("none", "nod", "jump", "shake", "lean", "bounce", "wave", "point", "raise_hands", "shrug")
EFFECTS = ("none", "sparkle", "hearts", "rain", "vignette", "speed_lines")
EMO = {"neutral": "neutral", "calm": "neutral", "tender": "tender", "sad": "sad", "hopeful": "happy", "joy": "happy",
       "laugh": "funny", "excited": "excited", "fear": "scared", "panic": "scared", "shock": "surprised", "anger": "angry"}
VARIANT = {"neutral": ["neutral"], "happy": ["happy", "excited", "funny"], "funny": ["funny", "happy"], "excited": ["excited", "happy"],
           "sad": ["sad", "tender"], "tender": ["tender", "sad"], "angry": ["angry"], "scared": ["scared", "surprised"], "surprised": ["surprised", "scared"]}
CHAR_H = {"child": .66, "elder": .94}
FONTS = ("/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf")

def envelope(audio):
    """কণ্ঠের জোর, প্রতি ১/১২ সেকেন্ডে ০-১ (ঠোঁট ও মাথা নাড়ার জন্য)"""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", audio, "-ac", "1", "-ar", "22050", "-f", "f32le", "-"], capture_output=True, check=True)
    y = np.frombuffer(r.stdout, dtype="<f4")
    w = 22050 // ANIM_FPS
    n = len(y) // w
    if n < 1:
        return [0.0]
    e = np.sqrt((y[:n * w].reshape(n, w) ** 2).mean(1))
    return [round(float(v), 3) for v in np.clip(e / ((np.percentile(e, 95) if n > 5 else e.max()) + 1e-6), 0, 1)]

def ids_for(plan, i):
    chars = [c["id"] for c in plan["characters"]]
    sc = plan["scenes"][i]
    ids = [c for c in sc.get("shot", []) if c in chars]
    if sc.get("speaker") in chars and sc["speaker"] not in ids:
        ids.append(sc["speaker"])
    return sorted(dict.fromkeys(ids), key=chars.index)[:3] or chars[:1]

def pixi_js():
    """PIXI_JS (নিজের ফাইল) → vendor/ → jsDelivr থেকে নির্দিষ্ট সংস্করণ নামানো"""
    path = E("PIXI_JS") or os.path.join(BASE, "vendor", f"pixi-{PIXI_VERSION}.min.js")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        r = requests.get(PIXI_URL, timeout=120)
        r.raise_for_status()
        with open(path + ".part", "wb") as f:
            f.write(r.content)
        os.replace(path + ".part", path)
    return path

# ---------------- গ্রাফের নোড ----------------
class S(TypedDict, total=False):
    plan: dict; manifest: dict; auds: list; job: str; seed: int
    notes: list; specs: list; clips: list; tries: int

def direct(s):
    """_llm ঠিক করে দেয় কোন দৃশ্যে কোন ভঙ্গি ও ইফেক্ট। উত্তর job/direction.json-এ জমে, তাই একই লাইনে আবার জিজ্ঞেস হয় না"""
    scenes = s["plan"]["scenes"]
    store = os.path.join(s["job"], "direction.json")
    saved = {}
    if os.path.exists(store):
        with open(store, encoding="utf-8") as f:
            saved = json.load(f)
    keys = [f"{x.get('emotion')}|{x.get('narration_bn')}" for x in scenes]
    rows = [{"i": i, "line": x.get("narration_bn"), "emotion": x.get("emotion")} for i, x in enumerate(scenes) if keys[i] not in saved]
    if rows:
        try:
            res = _llm('You direct a 2D cartoon. For each line pick one actor gesture and one light screen effect; use "none" often. '
                       f'Gestures: {GESTURES}. Effects: {EFFECTS}. Return JSON {{"scenes": [{{"i": 0, "gesture": "none", "effect": "none"}}]}}. '
                       f'Lines: {json.dumps(rows, ensure_ascii=False)}')
            for r in res.get("scenes", []):
                i = r.get("i")
                if isinstance(i, int) and 0 <= i < len(keys):
                    saved[keys[i]] = {"gesture": r.get("gesture") if r.get("gesture") in GESTURES else "none",
                                      "effect": r.get("effect") if r.get("effect") in EFFECTS else "none"}
            with open(store, "w", encoding="utf-8") as f:
                json.dump(saved, f, ensure_ascii=False)
        except Exception as e:
            print("পরিচালনার পরামর্শ পাওয়া যায়নি, সাধারণ মান:", type(e).__name__)
    return {"notes": [saved.get(k, {"gesture": "none", "effect": "none"}) for k in keys]}

import live_props

ANGLE_K = {"wide": .8, "medium": 1.0, "close": 1.25}
MODULES = ("world/world_coordinates.js", "world/collision.js", "world/path_planner.js", "world/depth_sort.js",
           "interaction/object_state.js", "interaction/object_art.js", "animation/rig_adapter.js", "animation/character_controller.js",
           "camera/camera_controller.js", "timeline/timeline_runner.js", "animation/primitives.js", "animation/effects.js", "stage.js")
PAGE = (f'<!doctype html><meta charset="utf-8"><body style="margin:0"><script>window.FRAME={{w:{W},h:{H}}}</script>'
        '<script src="/pixi.js"></script>') + "".join(f'<script src="/{m}"></script>' for m in MODULES)

def add_timeline(plan, sc, spec, world):
    """action থাকলে (বা একই জায়গায় আগের বস্তু থাকলে) spec-এ timeline বসায়; কথা শুরুর আগের সময় = lead। ফল: যাচাইয়ের ভুল"""
    loc = tv.location(sc)
    objects = [{k: v for k, v in o.items() if k != "location" and v is not None} for o in plan.get("objects") or []
               if " ".join(str(o.get("location", "")).lower().split())[:120] == loc]
    actions = sc.get("actions") or []
    if not actions and not objects and not (world.get(loc) or {}).get("marks"):
        return []
    from PIL import Image
    with Image.open(spec["bg"]) as im:
        bg = {"w": im.width, "h": im.height, "ground": spec["ground"], "person": spec["person"]}
    ids = [a["id"] for a in spec["actors"]]
    old = world.get(loc)
    if old:                                                    # নতুন চরিত্র আগের অবস্থা পায় না
        old = {**old, "actors": {k: v for k, v in old["actors"].items() if k in ids}}
    speech = len(spec["env"]) / ANIM_FPS
    res = tv.build(actions, objects, [actor_info(a) for a in spec["actors"]],
                   sc.get("speaker"), speech, bg, ANGLE_K[spec["angle"]], old)
    if res["errors"]:
        return res["errors"]
    world[loc] = res["state"]
    lead = int(round(res["lead"] * ANIM_FPS)) / ANIM_FPS
    spec.update(timeline=res["timeline"], lead=lead, env=[0.0] * int(round(lead * ANIM_FPS)) + spec["env"], speech=lead + speech,
                frames=int(round(max(res["duration"] + float(sc.get("pause_after", .35)) + .2, lead + speech + .2) * FPS)))
    for a in spec["actors"]:
        a["enter"] = False                                     # হাঁটা এখন timeline থেকে
    return []

def actor_info(a):
    """validator-এর জন্য: রিগের ধরন, কোন অংশ আছে, anchor ও চরিত্রের নিজের (built-in) action/effect"""
    rigs = [a["rig"], *a.get("views", {}).values()]
    parts = sorted({p["name"] for r in rigs for p in r.get("parts") or []})
    anchors = {n: v for r in rigs for n, v in (r.get("anchors") or {}).items()}
    builtin = library.builtin(a["rig"].get("behaviors"), tv.TYPES, parts, anchors)
    return {"id": a["id"], "x": a["x"], "tall": a["tall"], "rig": a["rig"].get("kind", "human"), "parts": parts, "anchors": anchors, "builtin": builtin}

def strict():
    return E("STRICT_ACTIONS") != "0"

def scene_spec(s, i):
    plan, man, sc = s["plan"], s["manifest"], s["plan"]["scenes"][i]
    env = envelope(s["auds"][i])
    total = duration(s["auds"][i]) + float(sc.get("pause_after", .35)) + .2
    bg = man["bgs"][sc["bg_key"]]
    emo_raw = sc.get("emotion", "neutral")
    emo = EMO.get(emo_raw, "neutral")
    angle = sc.get("angle") or ("wide" if i == 0 else "close" if emo in ("sad", "scared", "tender") else "medium")
    ids, prev = ids_for(plan, i), (ids_for(plan, i - 1) if i else [])
    slots = {1: [.5], 2: [.3, .7], 3: [.18, .5, .82]}[len(ids)]
    actors = []
    for j, cid in enumerate(ids):
        ch = man["chars"][cid]
        speaking = cid == sc.get("speaker")
        mine = emo if speaking or len(ids) == 1 else "neutral"
        rig = next((ch["variants"][v] for v in VARIANT.get(mine, []) if v in ch["variants"]), ch["variants"]["main"])
        requested = {"left": .25, "center": .5, "right": .75}.get((sc.get("positions") or {}).get(cid))
        x = requested if requested is not None and all(abs(requested - q) >= .16 for q in [a["x"] for a in actors]) else slots[j]
        if any(abs(x - q["x"]) < .16 for q in actors):
            x = next((q for q in (.18, .32, .5, .68, .82) if all(abs(q - a["x"]) >= .16 for a in actors)), x)
        right = x < .5 or (x == .5 and j % 2 == 0)
        voice = next((c.get("voice") for c in plan["characters"] if c["id"] == cid), "male")
        actors.append({"id": cid, "sheet": man["chars"][cid]["sheet"], "rig": rig, "views": {v: ch["variants"][v] for v in ("side", "back", "top", "bottom") if v in ch["variants"]}, "x": x, "speaking": speaking, "emotion": mine,
                       "enter": cid not in prev, "flip": rig["facing"] in ("left", "right") and (rig["facing"] == "left") == right,
                       "tall": rig.get("height_frac", 1.0) if rig.get("kind") in ("quadruped", "bird") else CHAR_H.get(voice, 1.0), "phase": (j * 1.7 + len(cid)) % 6.28})
    props = []
    for pk in sc.get("prop_keys") or []:
        p = man["props"].get(pk)
        if p:
            raw = next((q for q in sc.get("props") or [] if q.get("key") == pk), {})
            item = {"sheet": p["sheet"], "frame": p["frame"], "u": float(raw.get("u") or .85),
                    "scale": float(raw.get("scale") or p["height_frac"]), "anim": str(raw.get("anim") or "").split()}
            art = live_props.find(raw.get("asset") or pk)          # SVG থাকলে নড়বে, না থাকলে স্থির ছবি
            if art:
                try:
                    item["live"] = live_props.layers(art)
                except Exception as ex:
                    print("প্রপের SVG পড়া যায়নি:", pk, ex)
            props.append(item)
    time_ = sc.get("time") or bg["time"]
    tint = 0xffffff if time_ == bg["time"] else {"dusk": 0xffdcc8, "night": 0x8ca0ff}.get(time_, 0xffffff)
    return {"frames": max(int(round(total * FPS)), 2), "bg": bg["image"], "scenery": bg.get("scenery") or [], "night": time_ == "night", "ground": bg["ground_y"], "person": bg["person_height"],
            "tint": tint, "angle": angle, "camera": sc.get("camera") or "zoom_in", "emotion": emo_raw, "actors": actors, "props": props,
            "env": env, "speech": len(env) / ANIM_FPS, "words": sc["narration_bn"].split(), "emphasis": sc.get("emphasis", []),
            "bubble": sc.get("bubble") if isinstance(sc.get("bubble"), dict) else None,
            "transition": sc.get("transition", "cut"), "seed": s["seed"] + i, **s["notes"][i]}

def timeline(s):
    specs, world = [], {}
    for i, sc in enumerate(s["plan"]["scenes"]):
        spec = scene_spec(s, i)
        errors = add_timeline(s["plan"], sc, spec, world)
        for _ in range(2):                                     # ভুল হলে পরিকল্পক ভুলটা দেখে শুধরে দেয়
            if not (errors and strict() and scene_planner.repair(s["plan"], i, errors)):
                break
            errors = add_timeline(s["plan"], sc, spec, world)
        if errors and any(a.get("type") in tv.RECIPES for a in sc.get("actions") or []):
            print("রেসিপি বসানো গেল না, ওই কাজ বাদ:", errors[:3])   # বাড়তি কাজের জন্য পুরো রান থামবে না
            sc["actions"] = [a for a in sc["actions"] if a.get("type") not in tv.RECIPES]
            errors = add_timeline(s["plan"], sc, spec, world)
        if errors:
            if strict():
                raise animation_checks.ActionError(i, errors)
            print("দৃশ্যের action বাদ (STRICT_ACTIONS=0):", errors[:3])
        specs.append(spec)
    return {"specs": specs, "tries": 0}

def _clip_path(s, spec):
    code = b""
    for m in MODULES:
        with open(os.path.join(BASE, m), "rb") as f:
            code += f.read()
    code += f"{W}x{H}".encode()                         # রেশিও বদলালে পুরোনো ক্লিপ ব্যবহার হবে না
    sig = hashlib.md5(json.dumps(spec, sort_keys=True, ensure_ascii=False).encode() + code).hexdigest()[:12]
    return os.path.join(s["job"], f"shot_{sig}.mp4")

def _with_urls(spec, files):
    """স্থানীয় পথ → ব্রাউজারের ঠিকানা; শুধু তালিকাভুক্ত ফাইলই পরিবেশন হয়"""
    def url(path):
        key = hashlib.md5(path.encode()).hexdigest()[:12] + os.path.splitext(path)[1]
        files[key] = path
        return ORIGIN + "f/" + key
    out = json.loads(json.dumps(spec))
    out["bg"] = url(spec["bg"])
    for layer in out.get("scenery") or []:
        layer["png"] = url(layer["png"])
    for item in out["actors"] + out["props"]:
        png, data = item["sheet"]
        item["sheet"] = [url(png), url(data)]
    return out

def shoot(s):
    """যে দৃশ্যের ক্লিপ নেই শুধু সেগুলো: PixiJS-এ ফ্রেম এঁকে ffmpeg-এ পাঠানো"""
    paths = [_clip_path(s, sp) for sp in s["specs"]]
    todo = [(sp, p) for sp, p in zip(s["specs"], paths) if not os.path.exists(p)]
    if todo:
        from playwright.sync_api import sync_playwright
        lib, files = pixi_js(), {}
        font = E("FONT_PATH") or next((f for f in FONTS if os.path.exists(f)), None)

        def serve(route):
            u = route.request.url[len(ORIGIN):]
            if u == "":
                return route.fulfill(content_type="text/html", body=PAGE)
            path = {"pixi.js": lib, "font.ttf": font, **{m: os.path.join(BASE, m) for m in MODULES}}.get(u) or files.get(u[2:])
            if path and os.path.exists(path):
                kind = {".js": "text/javascript", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg"}
                return route.fulfill(path=path, content_type=kind.get(os.path.splitext(path)[1], "application/octet-stream"))
            route.fulfill(status=404, body="")

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
            try:
                budget, began = float(E("RENDER_BUDGET_MIN") or 80) * 60, time.time()
                for spec, out in todo:
                    if time.time() - began > budget:           # যা হয়েছে থাকে; পরের রানে বাকিটা
                        raise RuntimeError("রেন্ডারের সময়-সীমা শেষ")
                    started = time.time()
                    page = browser.new_page(viewport={"width": W, "height": H})
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.route(ORIGIN + "**", serve)
                    ff = None
                    try:
                        page.goto(ORIGIN)
                        page.evaluate("spec => window.stage.load(spec)", _with_urls(spec, files))
                        qa = None
                        if spec.get("timeline"):               # আঁকার আগে মাপ; ব্যর্থ হলে দৃশ্য বাতিল
                            qa = animation_checks.check([page.evaluate("k => window.stage.probe(k)", k)
                                                         for k in animation_checks.sample_frames(spec["frames"])], spec["timeline"])
                            if animation_checks.failed(qa):
                                only_recipe = all(i.startswith(("attach", "effects")) for i in qa["issues"])
                                if strict() and not only_recipe:
                                    raise animation_checks.ActionError(paths.index(out), qa["issues"])
                                print("অ্যানিমেশন QA সতর্কতা:", qa["issues"][:3])
                        with open(out + ".json", "w", encoding="utf-8") as f:
                            json.dump({"lead": spec.get("lead", 0), "qa": qa}, f, ensure_ascii=False)
                        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                                               "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
                                               "-f", "mp4", out + ".part"], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                        for k in range(spec["frames"]):
                            data = page.evaluate("k => window.stage.frame(k)", k)
                            ff.stdin.write(base64.b64decode(data.split(",", 1)[1]))
                        ff.stdin.close()
                        code = ff.wait()
                        err = (ff.stderr.read() or b"").decode("utf-8", "replace").strip()
                        if code != 0:
                            raise RuntimeError(f"ffmpeg exit {code}: {err[-500:]}")
                        os.replace(out + ".part", out)
                        print(f"দৃশ্য {os.path.basename(out)}: {spec['frames']} ফ্রেম, {time.time() - started:.0f}s")
                    except animation_checks.ActionError:       # পরিচালক/পরিকল্পক শুধরাবে; এখানে গিলে ফেলা নয়
                        raise
                    except Exception as e:
                        detail = "; ".join(errors[-3:])
                        print("দৃশ্য শ্যুট ব্যর্থ:", type(e).__name__, str(e)[:400], detail)
                        with open(out + ".error.json", "w", encoding="utf-8") as ef:
                            json.dump({"error": type(e).__name__, "message": str(e), "page_errors": errors}, ef, ensure_ascii=False, indent=2)
                        if ff:
                            ff.kill()
                    finally:
                        page.close()
            finally:
                browser.close()
    return {"clips": paths, "tries": s["tries"] + 1}

def verify(s):
    for p, sp in zip(s["clips"], s["specs"]):
        if os.path.exists(p) and abs(duration(p) - sp["frames"] / FPS) > .2:
            os.remove(p)
    missing = [i for i, p in enumerate(s["clips"]) if not os.path.exists(p)]
    if missing and s["tries"] >= 2:
        raise RuntimeError(f"PixiJS দৃশ্য বানানো যায়নি: {missing}")
    return {}

def again(s):
    return "shoot" if any(not os.path.exists(p) for p in s["clips"]) else "done"

def build_graph():
    from langgraph.graph import StateGraph, START, END
    g = StateGraph(S)
    for fn in (direct, timeline, shoot, verify):
        g.add_node(fn.__name__, fn)
    g.add_edge(START, "direct")
    g.add_edge("direct", "timeline")
    g.add_edge("timeline", "shoot")
    g.add_edge("shoot", "verify")
    g.add_conditional_edges("verify", again, {"shoot": "shoot", "done": END})
    return g.compile()

def run(plan, manifest, auds, job, seed):
    return build_graph().invoke({"plan": plan, "manifest": manifest, "auds": auds, "job": job, "seed": seed})["clips"]
