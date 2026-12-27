"""অ্যানিমেটর এজেন্ট: দৃশ্যের বর্ণনা → নিজে অ্যানিমেশন কোড লেখে → চালিয়ে দেখে → ছবি দেখে বিচার → শুধরায়।
পাস না করলে None: তখন সাধারণ লেআউট দেখানো হয়, ভিডিও আটকায় না। পাস করা কোড জমা থাকে, পরে উদাহরণ হিসেবে কাজে লাগে।"""
import os, re, io, json, base64, hashlib
from llm import _llm, vision_model
from tools.net import safe
from explainer import render

E = os.environ.get
HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY = os.path.join(os.path.dirname(HERE), "animation_library")
BANNED = re.compile(r"\b(window|document|globalThis|fetch|XMLHttpRequest|WebSocket|import|require|eval|Function|"
                    r"setTimeout|setInterval|requestAnimationFrame|navigator|localStorage|constructor|__proto__)\b")

def model():
    return E("ANIMATION_MODEL") or vision_model()

API = """You write the BODY of a JavaScript function (kit, t) that draws ONE frame of a flat 2D cartoon animation.
t goes 0..1 over the spoken line. It is called once per frame, so it keeps NO state: compute every position from t.
Canvas is 1080 wide. Draw only inside x 40..1040, y 340..1360 (title above, captions below). The background already exists.
Helpers (colours are CSS strings; o = options object):
 kit.seg(t,a,b) eased 0..1 between times a and b | kit.keys(t,[[time,value],...]) value = number or [x,y] | kit.lerp(a,b,k)
 kit.rect(x,y,w,h,{fill,stroke,width,r,rot}) kit.circle(x,y,r,o) kit.poly([[x,y],...],o) kit.line(points,{color,width,progress,dash,offset})
 kit.arrow(x1,y1,x2,y2,{color,width,progress}) kit.text(str,x,y,{size,color,maxWidth}) kit.emoji(char,x,y,size,rot)
 kit.person({x,y,scale,hand:[x,y],hand2:[x,y],face:'happy'|'focus'|'surprised',wear:'mask'|'helmet'|'cap'|'glasses',shirt,flip})
   -> {hand,head}. (x,y) is under the feet; the person is about 520*scale tall; the arm reaches at most 270*scale from the shoulder
   (x+25*scale, y-330*scale). Draw a held tool AFTER the person, starting at the returned hand.
 kit.glow(x,y,radius,color,power) kit.sparks(x,y,t,power) kit.smoke(x,y,t,power) kit.drops(x,y,height,t,power,color)
 kit.flame(x,y,size,t) kit.gear(x,y,r,angle,teeth,color) kit.metal(x,y,w,h,{heat,hotX,reach}) kit.bead(x1,y1,x2,y2,progress,color,size)
 kit.ctx = the CanvasRenderingContext2D, for any shape the helpers lack (machines, plants, animals, organs, buildings).
Quality: large clear objects that fill the area; show cause, then action, then result; ease every movement; hold the final
result during the last 15% of t; a tool must touch what it works on; label at most 3 things in Bangla with kit.text."""

def problems_in(code):
    """চালানোর আগের যাচাই"""
    if not isinstance(code, str) or len(code) < 80:
        return "code is missing or too short"
    if len(code) > 9000:
        return "code is too long"
    bad = BANNED.search(code)
    return f"forbidden word: {bad.group(1)}" if bad else ""

def probe(stage, spec):
    """কোড চালিয়ে ৬টা ফ্রেম। ফল: (ফ্রেম, সমস্যা)"""
    from PIL import Image, ImageChops
    frames = []
    try:
        stage.load(spec)
        last = max(int(spec["speech"] * render.FPS) - 1, 1)
        frames = [Image.open(io.BytesIO(stage.frame(round(last * k)))).convert("RGB") for k in (0, .2, .4, .6, .8, 1)]
    except Exception as e:
        return [], f"runtime error: {str(e)[:300]}"
    if stage.errors:
        return [], f"runtime error: {stage.errors[0][:300]}"
    # মাঝের এলাকা (শিরোনাম ও ক্যাপশন বাদে) আসলে বদলাচ্ছে কিনা
    areas = [f.crop((40, 340, 1040, 1380)).resize((250, 260)).convert("L") for f in frames]
    moved = max(sum(ImageChops.difference(areas[0], a).histogram()[30:]) for a in areas[1:]) / (250 * 260)
    return frames, "" if moved > .01 else "nothing visibly moves or appears; animate the action"

def sheet(frames):
    from PIL import Image
    page = Image.new("RGB", (1080, 1280))
    for i, f in enumerate(frames):
        page.paste(f.resize((360, 640)), ((i % 3) * 360, (i // 3) * 640))
    buf = io.BytesIO()
    page.save(buf, "JPEG", quality=85)
    return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}

def review(frames, action, line):
    out = _llm("Six frames in time order (left to right, top to bottom) of a cartoon animation. Intended action: "
               f"{action}\nNarration: {line}\nJudge strictly as a viewer: is the action understandable without the words, do tools "
               "touch their targets, does nothing overlap wrongly or leave the screen, does it look clean? Return JSON "
               "{score: 0-10, problems: [short concrete drawing fixes]}", parts=[sheet(frames)], model=vision_model())
    try:
        return float(out.get("score", 0)), [str(p) for p in out.get("problems") or []][:5]
    except (TypeError, ValueError):
        return 0.0, ["review failed"]

# ---------- জমানো অ্যানিমেশন ----------
def _words(text):
    return set(re.findall(r"[a-z]{4,}", str(text).lower()))

def examples(action, k=2):
    rows = []
    for name in os.listdir(LIBRARY) if os.path.isdir(LIBRARY) else []:
        try:
            with open(os.path.join(LIBRARY, name), encoding="utf-8") as f:
                rows.append(json.load(f))
        except (OSError, ValueError):
            pass
    rows.sort(key=lambda r: -len(_words(action) & _words(r.get("action"))))
    return [r for r in rows[:k] if _words(action) & _words(r.get("action"))]

def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

def create(spec, line, job):
    """spec["action"] অনুযায়ী কোড; পাস না করলে None। ফল job-এ মনে থাকে, তাই পরের রানে আবার LLM ডাকা হয় না"""
    action = spec["action"]
    key = hashlib.md5(f"{action}|{line}".encode()).hexdigest()[:12]
    memo = os.path.join(job, f"anim_{key}.json")
    if os.path.exists(memo):
        with open(memo, encoding="utf-8") as f:
            return json.load(f).get("code")
    need = float(E("ANIMATION_MIN_SCORE") or 7)
    shown = "".join(f"\nA previously accepted animation for '{r['action'][:200]}':\n{r['code'][:3500]}" for r in examples(action))
    feedback, best = "", (0.0, None)
    try:
        with render.Stage() as stage:
            for _ in range(int(E("ANIMATION_TRIES") or 3)):
                out = _llm(f"{API}\nAction to animate: {action}\nNarration (Bangla): {line}{shown}{feedback}\n"
                           'Return JSON {"code": "<function body>"}', model=model())
                code = out.get("code")
                problem = problems_in(code)
                if not problem:
                    frames, problem = probe(stage, {**spec, "code": code})
                if problem:
                    notes = [problem]
                else:
                    score, notes = review(frames, action, line)
                    if score > best[0]:
                        best = (score, code)
                    if score >= need:
                        break
                print("অ্যানিমেশন শুধরানো হচ্ছে:", "; ".join(notes)[:160])
                feedback = f"\nYour previous code:\n{str(code)[:6000]}\nFix these problems: {json.dumps(notes)}"
    except (RuntimeError, ValueError, KeyError, AttributeError) as e:
        print("অ্যানিমেশন বানানো যায়নি:", safe(e)[:160])
        return None                                   # সাময়িক সমস্যা (কোটা ইত্যাদি) মনে রাখা হয় না
    code = best[1] if best[0] >= need else None
    _save(memo, {"code": code, "score": best[0]})
    if code:
        _save(os.path.join(LIBRARY, f"{key}.json"), {"action": action, "code": code, "score": best[0]})
    print(f"অ্যানিমেশন নম্বর {best[0]:.0f}/10:", "ব্যবহার হবে" if code else "সাধারণ লেআউট ব্যবহার হবে")
    return code

def fill(specs, lines, job):
    """যে দৃশ্যে action আছে সেগুলোর কোড বসানো (প্রতি ভিডিওতে সর্বোচ্চ ANIMATION_MAX_SCENES টা)"""
    left = int(E("ANIMATION_MAX_SCENES") or 3)
    for spec, line in zip(specs, lines):
        if spec.get("action") and left > 0:
            left -= 1
            code = create(spec, line, job)
            if code:
                spec["code"] = code
    return specs
