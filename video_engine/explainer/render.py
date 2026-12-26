"""এক্সপ্লেইনার দৃশ্য রেন্ডার: stage.js → ফ্রেম → ffmpeg। বাকি পাইপলাইন (কণ্ঠ, মিউজিক, QA) আগেরটাই।"""
import os, json, base64, hashlib, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 30
ORIGIN = "http://explainer.local/"
FONTS = ("/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
         "/usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf",
         "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
         "/usr/share/fonts/truetype/freefont/FreeSans.ttf")

def build_spec(scene, index, speech, seed):
    """speech = এই দৃশ্যের কণ্ঠের দৈর্ঘ্য (সেকেন্ড)"""
    total = speech + float(scene.get("pause_after", .25)) + .15
    return {**scene["visual_spec"], "words": scene["narration_bn"].split(), "speech": round(speech, 3),
            "duration": round(total, 3), "frames": max(int(round(total * FPS)), 2), "fps": FPS, "seed": seed + index, "index": index}

def render(specs, job):
    """ফল: ক্লিপের পথ (যা আগে বানানো আছে তা আবার বানায় না)"""
    with open(os.path.join(HERE, "stage.js"), "rb") as f:
        code = f.read()
    paths = [os.path.join(job, "exp_%s.mp4" % hashlib.md5(json.dumps(s, sort_keys=True, ensure_ascii=False).encode() + code).hexdigest()[:12])
             for s in specs]
    todo = [(s, p) for s, p in zip(specs, paths) if not os.path.exists(p)]
    if not todo:
        return paths
    from playwright.sync_api import sync_playwright
    font = os.environ.get("FONT_PATH") or next((f for f in FONTS if os.path.exists(f)), None)
    if not font:
        raise RuntimeError("বাংলা ফন্ট নেই (fonts-noto-core ইনস্টল করুন)")

    def serve(route):
        name = route.request.url[len(ORIGIN):]
        if name == "":
            return route.fulfill(content_type="text/html", body='<!doctype html><meta charset="utf-8"><body style="margin:0"><script src="/stage.js"></script>')
        path = {"stage.js": os.path.join(HERE, "stage.js"), "font.ttf": font}.get(name)
        return route.fulfill(path=path) if path else route.fulfill(status=404, body="")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for spec, out in todo:
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.route(ORIGIN + "**", serve)
                ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                                       "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
                                       "-f", "mp4", out + ".part"], stdin=subprocess.PIPE)
                try:
                    page.goto(ORIGIN)
                    page.evaluate("s => window.stage.load(s)", spec)
                    for k in range(spec["frames"]):
                        ff.stdin.write(base64.b64decode(page.evaluate("k => window.stage.frame(k)", k).split(",", 1)[1]))
                    ff.stdin.close()
                    if ff.wait() != 0 or errors:
                        raise RuntimeError(f"দৃশ্য রেন্ডার ব্যর্থ: {errors[:2]}")
                    with open(out + ".json", "w") as f:
                        json.dump({"lead": 0, "qa": None}, f)
                    os.replace(out + ".part", out)
                finally:
                    if ff.poll() is None:
                        ff.kill()
                    page.close()
        finally:
            browser.close()
    return paths
