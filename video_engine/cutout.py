"""ছবি-পুতুল (cutout): আপনার PNG/JPG চরিত্র ও ব্যাকগ্রাউন্ড কেটে নড়ানো; প্রতি দৃশ্যে আলাদা জায়গা (ব্যাকগ্রাউন্ড ছবি)।
চরিত্রের নড়াচড়া: শ্বাস, কথার সাথে মাথা-দোলা ও কাত (মাথা/ধড় আলাদা টুকরো), মুখ খোলা-বন্ধ (ছবিতে মুখের বিন্দু থাকলে), আবেগ (লাফ, কাঁপুনি, ঝুঁকে পড়া),
প্রবেশে হেঁটে আসা। ক্যামেরা: ব্যাকগ্রাউন্ডের সাথে লেগে থাকা জুম/প্যান; দিনের সময়ের রং; ছায়া।
Studio interface: StudioCutout(plan, seed).render(i, audio, pause, cap_png, out)"""
import math, subprocess
import numpy as np, cv2
from PIL import Image
import toon_art as T
import toon as T2
import assets as A

CW, CH, OW, OH, FPS = 720, 1280, 1080, 1920, 30
CHAR_H = {"child": .66, "elder": .94, "adult": 1.0}
COUNT_K = {1: 1.0, 2: .9, 3: .78}
SLOTS = {1: [0.5], 2: [0.3, 0.7], 3: [0.18, 0.5, 0.82]}
ANGLE_K = {"wide": .8, "medium": 1.0, "close": 1.25}
ANGLE_MAP = {"wide": "wide", "high": "wide", "medium": "medium", "street": "medium", "profile": "medium", "low": "medium", "close": "close"}
GROUND_FR = {"wide": .78, "medium": .82, "close": .9}
TINT = {"day": (1, 1, 1), "dusk": (1.08, .93, .82), "night": (.62, .72, 1.1)}       # RGB গুণক
_img = {}

def load(path):
    if path not in _img:
        _img[path] = np.asarray(Image.open(path).convert("RGBA"))
    return _img[path]

def premult(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    return np.concatenate([rgba[..., :3].astype(np.float32) * a, a * 255], 2)

def blit(frame, pm, M):
    """premultiplied BGRA (float32) → ফ্রেমে affine M (২x৩) দিয়ে বসানো; শুধু প্রয়োজনীয় আয়তক্ষেত্রে কাজ"""
    h, w = pm.shape[:2]
    pts = np.array([[0, 0, 1], [w, 0, 1], [w, h, 1], [0, h, 1]], np.float32) @ M.T
    x0, y0 = int(max(np.floor(pts[:, 0].min()), 0)), int(max(np.floor(pts[:, 1].min()), 0))
    x1, y1 = int(min(np.ceil(pts[:, 0].max()), CW)), int(min(np.ceil(pts[:, 1].max()), CH))
    if x1 <= x0 or y1 <= y0:
        return
    M2 = M.copy(); M2[0, 2] -= x0; M2[1, 2] -= y0
    warped = cv2.warpAffine(pm, M2, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    a = warped[..., 3:4] / 255
    reg = frame[y0:y1, x0:x1]
    frame[y0:y1, x0:x1] = warped[..., :3] + reg * (1 - a)

def affine(tx, ty, sx=1.0, sy=None, rot=0.0, px=0.0, py=0.0):
    """px,py = ঘূর্ণন/স্কেলের কেন্দ্র (সোর্সের পিক্সেল); ফল: ২x৩"""
    sy = sx if sy is None else sy
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    R = np.array([[c * sx, -s * sy], [s * sx, c * sy]], np.float32)
    t = np.array([tx, ty], np.float32) - R @ np.array([px, py], np.float32)
    return np.concatenate([R, t[:, None]], 1).astype(np.float32)

class Sprite:
    """একটি চরিত্র-ছবি: ছাঁটা, মাথা/ধড় দুই টুকরো, প্রি-মাল্টিপ্লাই"""
    def __init__(s, path, meta, flip):
        im = load(path)
        if flip:
            im = im[:, ::-1]
        a = im[..., 3]
        ys, xs = np.where(a > 12)
        if len(ys) == 0:
            ys, xs = np.array([0, im.shape[0] - 1]), np.array([0, im.shape[1] - 1])
        im = np.ascontiguousarray(im[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
        s.h, s.w = im.shape[:2]
        ny = int(meta.get("head_bottom_y", .34) * s.h); ov = max(4, int(.035 * s.h))
        s.ny = ny
        bgr = np.ascontiguousarray(im[..., [2, 1, 0, 3]])
        body = bgr[max(ny - ov, 0):].copy(); head = bgr[:min(ny + ov, s.h)].copy()
        f = np.linspace(1, 0, 2 * ov)[:, None]                                  # মাথার নিচের কিনারা নরম
        head[-2 * ov:, :, 3] = (head[-2 * ov:, :, 3] * f).astype(np.uint8)
        s.body, s.head, s.body_y0 = premult(body), premult(head), max(ny - ov, 0)
        mo = meta.get("mouth")
        s.mouth = None if not (meta.get("mouth_overlay") and mo) else ((1 - mo[0]) if flip else mo[0], mo[1])

class StudioCutout:
    def __init__(s, plan, seed):
        s.plan, s.seed = plan, seed
        s.home = {c["id"]: k for k, c in enumerate(plan["characters"])}
        s.cut = plan["cutout"]
        s.times = []
        last = None
        for sc in plan["scenes"]:
            bg = s.cut["bgs"][sc["bg_key"]]
            s.times.append(sc.get("time") if sc.get("time") in TINT else bg.get("time", "day"))
        s._sp = {}

    def sprite(s, cid, emo, flip):
        e = s.cut["chars"][cid]
        cls = A.EMO_CLASS.get(emo, "neutral"); path = e["path"]
        for c in [cls] + A.CLOSE.get(cls, []):
            if c in e.get("variants", {}):
                path = e["variants"][c]; break
        k = (path, flip)
        if k not in s._sp:
            s._sp[k] = Sprite(path, e, flip)
        return s._sp[k]

    def render(s, i, audio, pause, cap_png, out):
        plan, sc = s.plan, s.plan["scenes"][i]; ids, prev = T2.ids_for(plan, i), (T2.ids_for(plan, i - 1) if i else [])
        spk = sc.get("speaker"); emo_raw = sc.get("emotion"); emo = T2.EMO.get(emo_raw, "neutral"); env = T2.envelope(audio); d = len(env) / T.ANIM_FPS; total = d + pause + .2
        N = max(int(total * FPS), 1); bg = s.cut["bgs"][sc["bg_key"]]; bgimg = load(bg["path"]); bh, bw = bgimg.shape[:2]
        bgbgr = np.ascontiguousarray(bgimg[..., [2, 1, 0]]).astype(np.float32)
        ang = ANGLE_MAP.get(sc.get("angle") or ("wide" if i == 0 else ("close" if emo in ("sad", "scared", "tender") else "medium")), "medium")
        mv = sc.get("camera") or "zoom_in"; n = len(ids); rng = np.random.default_rng(s.seed + i)
        gy, ph = bg["ground_y"], bg["person_height"]
        slots = SLOTS[n]; pos = sc.get("positions") or {}
        for k, cid in enumerate(ids):
            if pos.get(cid) in ("left", "center", "right"):
                slots = list(slots); slots[k] = {"left": .25, "center": .5, "right": .75}[pos[cid]]
        base_s = max(CW / bw, CH / bh) * (1.0 + {"wide": 0.0, "medium": .12, "close": .3}[ang])
        zoom0, zoom1 = {"zoom_in": (1.0, 1.1), "zoom_out": (1.1, 1.0)}.get(mv, (1.04, 1.04)); pan0, pan1 = {"pan_left": (30, -30), "pan_right": (-30, 30)}.get(mv, (0, 0))
        shake = 8.0 if emo_raw in ("shock", "panic") else 0.0
        fx = slots[ids.index(spk)] if spk in ids else .5
        native = bg.get("time", "day"); tmode = s.times[i] if (sc.get("time") in TINT and sc.get("time") != native) else "day"     # ছবির নিজের সময়ের সাথে মিললে রং বদলানো নয়
        tint = np.array(TINT[tmode][::-1], np.float32)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{CW}x{CH}", "-r", str(FPS), "-i", "-", "-i", audio,
               "-framerate", str(FPS), "-loop", "1", "-i", cap_png, "-filter_complex",
               f"[0:v]scale={OW}:{OH}:flags=lanczos,format=yuv420p[a];[2:v]format=rgba,fade=t=in:st=0.1:d=0.2:alpha=1[c];[a][c]overlay=eof_action=repeat,format=yuv420p[v]",
               "-map", "[v]", "-map", "1:a", "-af", "apad", "-t", f"{total:.2f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        yy, xx = np.mgrid[0:CH, 0:CW].astype(np.float32)
        vign = (1 - .22 * (((xx - CW / 2) / (CW / 2)) ** 2 + ((yy - CH / 2) / (CH / 2)) ** 2) / 2)[..., None]
        for k in range(N):
            tl = k / FPS; tq = math.floor(tl * T.ANIM_FPS) / T.ANIM_FPS; e = T2.ease(tl / max(total, 1e-6))
            z = zoom0 + (zoom1 - zoom0) * e; sB = base_s * z
            gfr = GROUND_FR[ang]
            ty = CH * gfr - sB * gy * bh; ty = min(0, max(CH - sB * bh, ty))
            cu = .5 + (fx - .5) * .35                                             # বক্তার দিকে সামান্য ঝোঁক
            tx = CW / 2 - sB * cu * bw + (pan0 + (pan1 - pan0) * e)
            tx = min(0, max(CW - sB * bw, tx))
            if shake and tl < .6:
                tx += rng.uniform(-1, 1) * shake * math.exp(-tl * 7); ty += rng.uniform(-1, 1) * shake * math.exp(-tl * 7)
            Mbg = np.array([[sB, 0, tx], [0, sB, ty]], np.float32)
            frame = cv2.warpAffine(bgbgr, Mbg, (CW, CH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            ground_y = sB * gy * bh + ty
            draws, shadows = [], []
            for j, cid in enumerate(ids):
                meta = s.cut["chars"][cid]; ux = slots[j]; x = ux * CW
                want_right = ux < .5 or (ux == .5 and j % 2 == 0)
                flip = ((meta.get("facing") == "left") == want_right) if meta.get("facing") in ("left", "right") else False
                spx = s.sprite(cid, emo if (cid == spk or n == 1) else ("neutral" if emo in ("angry", "surprised") else emo), bool(flip))
                voice = next((c.get("voice") for c in plan["characters"] if c["id"] == cid), "male")
                hpx = ph * bh * sB * ANGLE_K[ang] * COUNT_K[n] * CHAR_H.get(voice, 1.0) 
                sc_ = hpx / spx.h
                entering = cid not in prev and tq < .5; walk = 0.0
                if entering:
                    f = T2.ease(tq / .5); side = -1 if ux < .5 else 1; x += (1 - f) * side * (CW * .75); walk = 1 - f * .2
                talking = cid == spk and tq < d - .25; amp = float(env[min(int(tq * T.ANIM_FPS), len(env) - 1)]) if talking else 0.0
                ph_ = (s.home[cid] * 1.7) % 6.28; t = i * 7.3 + tq
                bob = abs(math.sin(t * 9)) * .03 * walk; rock = math.sin(t * 9) * 3 * walk + math.sin(t * .9 + ph_) * .8
                squash = 1 + .012 * math.sin(t * 2 * math.pi * .9 + ph_) - amp * .02
                dx = dy = 0.0; head_tilt = math.sin(t * 7 + ph_) * amp * 3 + math.sin(t * 1.3 + ph_) * 1.2; head_dy = -amp * .014 * spx.h * sc_
                hop = 0.0
                if emo in ("surprised", "excited", "scared") and cid == spk and tq < .45: hop = .09 * math.sin(math.pi * tq / .45) * spx.h * sc_
                if emo == "angry" and cid == spk: dx = math.sin(t * 40) * .004 * spx.h * sc_; head_tilt += 3
                if emo == "scared": dx = math.sin(t * 33 + ph_) * .004 * spx.h * sc_
                if emo == "sad": head_tilt -= 5; squash *= .985; head_dy += .012 * spx.h * sc_
                if emo == "funny" and (cid == spk or n == 1): hop = max(hop, abs(math.sin(t * 8)) * .035 * spx.h * sc_)
                feet = (x + dx, ground_y - hop - bob * spx.h * sc_)
                shadows.append((feet[0], ground_y, spx.w * sc_ * .42))
                draws.append((ground_y, (spx, sc_, feet, squash, rock, head_tilt, head_dy, amp, flip)))
            mk = np.zeros((CH // 4, CW // 4), np.uint8)
            for sx_, sy_, rr in shadows:
                cv2.ellipse(mk, (int(sx_ / 4), int(sy_ / 4)), (max(2, int(rr / 4)), max(1, int(rr / 12))), 0, 0, 360, 255, -1)
            mk = cv2.resize(cv2.GaussianBlur(mk, (0, 0), 2), (CW, CH)).astype(np.float32)[..., None] / 255 * .35
            frame *= (1 - mk)
            items = []                                               # প্রপ + চরিত্র: মাটির রেখার ক্রমে (পেছন আগে)
            for pk in sc.get("prop_keys") or []:
                pe = s.cut["props"].get(pk); pr = next((q for q in sc.get("props") or [] if q.get("key") == pk), {})
                if not pe: continue
                im = load(pe["path"]); pu = float(pr.get("u", .85)); hf = float(pr.get("scale", pe.get("height_frac", .4))) * ph * bh * sB
                psc = hf / im.shape[0]; pm = A_pm(im); px_, py_ = tx + sB * (pu * bw), ty + sB * float(pr.get("v", gy)) * bh
                items.append((py_, ("prop", pm, psc, px_, py_)))
            for g, d_ in draws: items.append((g, ("char", d_)))
            for _, it in sorted(items, key=lambda q: q[0]):
                if it[0] == "prop":
                    _, pm, psc, px_, py_ = it
                    blit(frame, pm, affine(px_, py_, psc, psc, math.sin(i + k * .03) * 1.2, pm.shape[1] / 2, pm.shape[0]))
                    continue
                spx, sc_, feet, squash, rock, head_tilt, head_dy, amp, flip = it[1]
                blit(frame, spx.body, affine(feet[0], feet[1], sc_, sc_ * squash, rock, spx.w / 2, spx.h - spx.body_y0))
                # মাথা: গলার বিন্দু (ধড়ের সাথে যুক্ত) ঘূর্ণন-কেন্দ্র
                Bm = affine(feet[0], feet[1], sc_, sc_ * squash, rock, spx.w / 2, spx.h - spx.body_y0)
                neck_src = np.array([spx.w / 2, spx.ny - spx.body_y0, 1.0], np.float32)       # ধড়-টুকরোর স্থানাঙ্কে
                neck = Bm @ neck_src
                Mh = affine(neck[0], neck[1] + head_dy, sc_, sc_, rock + head_tilt, spx.w / 2, spx.ny)
                blit(frame, spx.head, Mh)
                if spx.mouth and amp > .08:
                    mxy = Mh @ np.array([spx.mouth[0] * spx.w, spx.mouth[1] * spx.h, 1.0], np.float32)
                    rw = max(3, spx.w * sc_ * .055); rh = max(2, rw * (.35 + amp * 1.1))
                    cv2.ellipse(frame, (int(mxy[0]), int(mxy[1])), (int(rw), int(rh)), rock + head_tilt, 0, 360, (36, 18, 70), -1, cv2.LINE_AA)
                    cv2.ellipse(frame, (int(mxy[0]), int(mxy[1] + rh * .35)), (int(rw * .6), int(max(1, rh * .4))), rock + head_tilt, 0, 360, (90, 90, 200), -1, cv2.LINE_AA)
            frame = np.clip(frame * tint * vign, 0, 255).astype(np.uint8)
            pr.stdin.write(frame.tobytes())
        pr.stdin.close()
        if pr.wait() != 0:
            raise RuntimeError("ছবি-পুতুল ক্লিপ রেন্ডার ব্যর্থ")

_pm = {}
def A_pm(im):
    k = id(im)
    if k not in _pm:
        b = np.ascontiguousarray(im[..., [2, 1, 0, 3]]); _pm[k] = premult(b)
    return _pm[k]
