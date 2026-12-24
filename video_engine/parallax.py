"""২.৫ডি প্যারালাক্স: একটা স্থির ছবি থেকে "ক্যামেরা সত্যিই নড়ছে" অনুভূতি।
ছোট depth-মডেল (MiDaS small, ONNX, CPU-তে চলে, ~৬৬MB, প্রথমবার GitHub থেকে নামে) ছবির গভীরতা মাপে; কাছের জিনিস বেশি, দূরের জিনিস কম সরে।
মডেল না নামলে/চললে সাধারণ আন্দাজি গভীরতা (নিচ = কাছে) দিয়ে চলে, ভিডিও কখনো আটকায় না।
ফল: ক্যাপশন ছাড়া ভিডিও (মুখ্য ধাপ pipeline.render_explainer / render_line-এ ঢোকে)।"""
import os, hashlib, math, subprocess
import numpy as np, cv2
import requests

E = os.environ.get
OW, OH, FPS = 1080, 1920, 30
W, H = 720, 1280          # হিসাব এই মাপে (৩ গুণ দ্রুত); আউটপুটে ffmpeg 1080x1920 করে দেয়
URL = E("DEPTH_MODEL_URL") or "https://github.com/isl-org/MiDaS/releases/download/v2_1/model-small.onnx"
MODEL = E("DEPTH_MODEL_PATH") or os.path.join(os.path.expanduser("~"), ".cache", "video_engine", "midas_small.onnx")
_sess = {"s": None, "failed": False}

def enabled():
    return (E("PARALLAX") or "1") != "0"

def _session():
    if _sess["s"] is not None or _sess["failed"]:
        return _sess["s"]
    try:
        import onnxruntime as ort
        if not os.path.exists(MODEL):
            os.makedirs(os.path.dirname(MODEL), exist_ok=True)
            r = requests.get(URL, stream=True, timeout=120)
            r.raise_for_status()
            with open(MODEL + ".part", "wb") as f:
                for ch in r.iter_content(1 << 20):
                    f.write(ch)
            os.replace(MODEL + ".part", MODEL)
        _sess["s"] = ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"])
    except Exception as e:
        print("depth-মডেল চালু হয়নি, আন্দাজি গভীরতা:", type(e).__name__, str(e)[:100])
        _sess["failed"] = True
    return _sess["s"]

def pseudo_depth(img):
    """মডেল ছাড়া আন্দাজ: নিচের দিক কাছে, মাঝখানের স্পষ্ট জিনিস কাছে"""
    h, w = img.shape[:2]
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None] * np.ones((1, w), np.float32)
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), 25).astype(np.float32) / 255
    x = np.abs(np.linspace(-1, 1, w, dtype=np.float32))[None, :]
    return np.clip(.62 * y + .2 * (1 - x) * (1 - y * .3) + .18 * (1 - g), 0, 1)

def depth_map(img, cache=None):
    """BGR ছবি → গভীরতা (h,w) float32: ০ = দূর, ১ = কাছে"""
    if cache and os.path.exists(cache):
        try:
            return np.load(cache)
        except Exception:
            pass
    h, w = img.shape[:2]
    s = _session()
    d = None
    if s is not None:
        try:
            x = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (256, 256), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
            x = ((x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).transpose(2, 0, 1)[None].astype(np.float32)
            out = s.run(None, {s.get_inputs()[0].name: x})[0][0]
            lo, hi = np.percentile(out, 2), np.percentile(out, 98)
            d = np.clip((out - lo) / max(hi - lo, 1e-6), 0, 1)
            d = cv2.resize(d.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
            d = .8 * d + .2 * pseudo_depth(img)           # খুব সমতল ছবিতেও কিছুটা গভীরতা থাকে
        except Exception as e:
            print("depth চালানো যায়নি, আন্দাজি:", type(e).__name__)
    if d is None:
        d = pseudo_depth(img)
    d = cv2.GaussianBlur(d.astype(np.float32), (0, 0), max(4, w / 140))     # নরম গভীরতা = ছেঁড়া-ফাটা কম
    d = cv2.bilateralFilter(d, 9, .12, 9)
    d = np.clip(d, 0, 1).astype(np.float32)
    if cache:
        try:
            np.save(cache, d)
        except Exception:
            pass
    return d

def ease(x):
    x = min(max(x, 0.0), 1.0)
    return .5 - .5 * math.cos(math.pi * x)

def cam_path(camera, e, ph=0.0):
    """(জুম, সরণ x, সরণ y) পিক্সেলে; e ০..১"""
    A = W * .03
    if camera == "zoom_in":   return 1.07 + .10 * e, A * .5 * (e - .5) * 2, 0.0
    if camera == "zoom_out":  return 1.17 - .10 * e, A * .5 * (.5 - e) * 2, 0.0
    if camera == "pan_left":  return 1.08, A * (1 - 2 * e), 0.0
    if camera == "pan_right": return 1.08, A * (2 * e - 1), 0.0
    if camera == "tilt_up":   return 1.08, 0.0, A * 1.1 * (1 - 2 * e)
    if camera == "tilt_down": return 1.08, 0.0, A * 1.1 * (2 * e - 1)
    return 1.06, A * .45 * math.sin(2 * math.pi * (e * .5 + ph)), A * .25 * math.sin(2 * math.pi * (e * .5 + ph) + 1.1)

def _load(path):
    im = cv2.imread(path, cv2.IMREAD_COLOR)
    if im is None:
        raise RuntimeError("ছবি পড়া যায়নি: " + path)
    ih, iw = im.shape[:2]
    s = max(W / iw, H / ih)
    im = cv2.resize(im, (int(round(iw * s)), int(round(ih * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    y0, x0 = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
    return np.ascontiguousarray(im[y0:y0 + H, x0:x0 + W])

def make_base(img_path, dur, camera, out, img_end=None, phase=0.0):
    """ক্যাপশন ছাড়া ২.৫ডি ভিডিও (মাপ W×H, FPS) → out (mp4)। img_end থাকলে মাঝপথে ক্রসফেড"""
    imgs = [_load(img_path)] + ([_load(img_end)] if img_end else [])
    depths = [depth_map(im, (p + ".depth.npy")) for im, p in zip(imgs, [img_path] + ([img_end] if img_end else []))]
    N = max(int(dur * FPS), 2)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W / 2, H / 2
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-vf", f"scale={OW}:{OH}:flags=lanczos", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", out]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for k in range(N):
            e = ease(k / (N - 1)); z, sx, sy = cam_path(camera, e, phase)
            frames = []
            for im, d in zip(imgs, depths):
                dd = d - .45
                zz = 1 + (z - 1) * (.75 + .5 * d)                       # কাছের জিনিস বেশি জুম হয়
                mx = (xx - cx) / zz + cx + dd * sx * 2.0
                my = (yy - cy) / zz + cy + dd * sy * 2.0
                frames.append(cv2.remap(im, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT))
            f = frames[0]
            if len(frames) == 2:
                a = min(max((k / FPS - dur * .45) / .4, 0), 1)
                if a > 0:
                    f = cv2.addWeighted(frames[0], 1 - a, frames[1], a, 0)
            pr.stdin.write(f.tobytes())
        pr.stdin.close()
    except BrokenPipeError:
        pass
    if pr.wait() != 0:
        raise RuntimeError("parallax ভিডিও বানানো ব্যর্থ")
    return out
