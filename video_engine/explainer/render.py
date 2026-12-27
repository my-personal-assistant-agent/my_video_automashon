"""এক্সপ্লেইনার দৃশ্য রেন্ডার: stage.js → ফ্রেম → ffmpeg। বাকি পাইপলাইন (কণ্ঠ, মিউজিক, QA) আগেরটাই।"""
import os, json, base64, hashlib, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 30
ORIGIN = "http://explainer.local/"
FRAME_TIMEOUT_MS = 5000          # এজেন্টের কোডে অন্তহীন লুপ থাকলে থামিয়ে দেওয়া
# এজেন্টের লেখা কোড চলে, তাই পাতা থেকে বাইরে কোনো যোগাযোগ বন্ধ
PAGE = ('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'script-src http://explainer.local \'unsafe-eval\'; font-src http://explainer.local"><body style="margin:0">'
        '<script src="/kit.js"></script><script src="/stage.js"></script>')
FONTS = ("/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
         "/usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf",
         "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
         "/usr/share/fonts/truetype/freefont/FreeSans.ttf")

def build_spec(scene, index, speech, seed):
    """speech = এই দৃশ্যের কণ্ঠের দৈর্ঘ্য (সেকেন্ড)"""
    total = speech + float(scene.get("pause_after", .25)) + .15
    return {**scene["visual_spec"], "words": scene["narration_bn"].split(), "speech": round(speech, 3),
            "duration": round(total, 3), "frames": max(int(round(total * FPS)), 2), "fps": FPS, "seed": seed + index, "index": index}

class Stage:
    """একটা খোলা ব্রাউজার: spec লোড করে যেকোনো ফ্রেম আঁকে"""
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self.font = os.environ.get("FONT_PATH") or next((f for f in FONTS if os.path.exists(f)), None)
        if not self.font:
            raise RuntimeError("বাংলা ফন্ট নেই (fonts-noto-core ইনস্টল করুন)")
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        self.page = None
        return self

    def __exit__(self, *exc):
        self.browser.close()
        self.pw.stop()

    def _serve(self, route):
        name = route.request.url[len(ORIGIN):]
        if name == "":
            return route.fulfill(content_type="text/html", body=PAGE)
        path = {"stage.js": os.path.join(HERE, "stage.js"), "kit.js": os.path.join(HERE, "kit.js"), "font.ttf": self.font}.get(name)
        return route.fulfill(path=path) if path else route.fulfill(status=404, body="")

    def load(self, spec):
        if self.page:
            self.page.close()
        self.page = self.browser.new_page(viewport={"width": 1080, "height": 1920})
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.route("**/*", lambda route: route.abort())
        self.page.route(ORIGIN + "**", self._serve)          # পরে যোগ করা নিয়ম আগে খাটে
        self.page.goto(ORIGIN)
        self.cdp = self.page.context.new_cdp_session(self.page)
        self._run(f"window.stage.load({json.dumps(spec, ensure_ascii=False)})")

    def _run(self, expression):
        r = self.cdp.send("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True,
                                               "timeout": FRAME_TIMEOUT_MS})
        if r.get("exceptionDetails"):
            d = r["exceptionDetails"]
            raise RuntimeError(str(d.get("exception", {}).get("description") or d.get("text"))[:400])
        return r["result"].get("value")

    def frame(self, k):
        """JPEG বাইট"""
        return base64.b64decode(self._run(f"window.stage.frame({int(k)})").split(",", 1)[1])

def render(specs, job):
    """ফল: ক্লিপের পথ (যা আগে বানানো আছে তা আবার বানায় না)"""
    code = b""
    for name in ("stage.js", "kit.js"):
        with open(os.path.join(HERE, name), "rb") as f:
            code += f.read()
    paths = [os.path.join(job, "exp_%s.mp4" % hashlib.md5(json.dumps(s, sort_keys=True, ensure_ascii=False).encode() + code).hexdigest()[:12])
             for s in specs]
    todo = [(s, p) for s, p in zip(specs, paths) if not os.path.exists(p)]
    if not todo:
        return paths
    with Stage() as stage:
        for spec, out in todo:
            try:
                _clip(stage, spec, out)
            except Exception as e:
                if not spec.get("code"):
                    raise
                print("কাস্টম অ্যানিমেশন রেন্ডারে ভাঙল, সাধারণ লেআউট:", str(e)[:150])
                _clip(stage, {k: v for k, v in spec.items() if k != "code"}, out)
    return paths

def _clip(stage, spec, out):
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
                           "-f", "mp4", out + ".part"], stdin=subprocess.PIPE)
    try:
        stage.load(spec)
        for k in range(spec["frames"]):
            ff.stdin.write(stage.frame(k))
        ff.stdin.close()
        if ff.wait() != 0 or stage.errors:
            raise RuntimeError(f"দৃশ্য রেন্ডার ব্যর্থ: {stage.errors[:2]}")
        with open(out + ".json", "w") as f:
            json.dump({"lead": 0, "qa": None}, f)
        os.replace(out + ".part", out)
    finally:
        if ff.poll() is None:
            ff.kill()
