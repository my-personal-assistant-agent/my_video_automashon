# ================= Toon-আর্ট: প্রসিডিউরাল 2D কাট-আউট / পাপেট ইঞ্জিন =================
# কোনো মডেল/ডাউনলোড লাগে না (numpy + opencv + Pillow)। kaggle_runner.py-এর পরে জোড়া লাগে; তার গ্লোবাল (W,H,FPS,SEED,log) ব্যবহার করে।
import numpy as np, cv2, math, random, re
from PIL import Image, ImageDraw, ImageFont

SS = 3                      # সুপারস্যাম্পল (মসৃণ ধার)
ANIM_FPS = 12               # কাট-আউট/স্টপ-মোশনের "ধাপে ধাপে" অনুভূতি; ক্যামেরা ৩০fps-এ মসৃণ
INK = (46, 30, 38)          # RGB কালির রং
BGW = 1600                  # ব্যাকগ্রাউন্ড-লেয়ারের প্রস্থ (প্যান করার জায়গা)

# ---------- ছোট ড্রয়িং-সহায়ক ----------
def _lerp(a, b, t): return a + (b - a) * t
def _shade(c, k): return tuple(int(max(0, min(255, v * k))) for v in c)
def _mix(c1, c2, t): return tuple(int(_lerp(a, b, t)) for a, b in zip(c1, c2))

def paperize(a, ow=3, shadow=True, sh=(5, 6)):
    """RGBA(uint8, non-premult) → বাইরের কালির রেখা + নরম ছায়া = কাগজ-কাটা চেহারা।"""
    al = a[..., 3]; k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * ow + 1, 2 * ow + 1)); dil = cv2.dilate(al, k)
    m = (al.astype(np.float32) / 255)[..., None]; ink = np.array(INK, np.float32)
    rgb = a[..., :3].astype(np.float32) * m + ink * (1 - m); oa = dil.astype(np.float32)
    if shadow:
        sa = cv2.warpAffine(cv2.GaussianBlur(dil, (0, 0), 3).astype(np.float32) * 0.36, np.float32([[1, 0, sh[0]], [0, 1, sh[1]]]), (a.shape[1], a.shape[0]))
        ta = oa + sa * (1 - oa / 255); rgb = rgb * (oa / np.maximum(ta, 1))[..., None]; oa = ta
    return np.dstack([rgb, oa]).clip(0, 255).astype(np.uint8)

def prep(rgba):
    """RGBA → premultiplied BGRA uint8 (warp-এর সময় কালো-ধার এড়াতে)।"""
    a = rgba[..., 3:4].astype(np.float32) / 255; bgr = (rgba[..., 2::-1].astype(np.float32) * a)
    return np.dstack([bgr, rgba[..., 3:4].astype(np.float32)]).clip(0, 255).astype(np.uint8)

class Dr:
    def __init__(s, w, h, pad=14): s.p, s.w, s.h = pad, w + 2 * pad, h + 2 * pad; s.im = Image.new("RGBA", (s.w * SS, s.h * SS), (0, 0, 0, 0)); s.d = ImageDraw.Draw(s.im)
    def _c(s, pts): return [((x + s.p) * SS, (y + s.p) * SS) for x, y in pts]
    def ell(s, x0, y0, x1, y1, fill, line=None, lw=2): s.d.ellipse(sum(map(list, s._c([(x0, y0), (x1, y1)])), []), fill=fill, outline=line, width=int(lw * SS) if line else 0)
    def rr(s, x0, y0, x1, y1, r, fill, line=None, lw=2): s.d.rounded_rectangle(sum(map(list, s._c([(x0, y0), (x1, y1)])), []), radius=r * SS, fill=fill, outline=line, width=int(lw * SS) if line else 0)
    def poly(s, pts, fill, line=None, lw=2):
        s.d.polygon(s._c(pts), fill=fill)
        if line: s.d.line(s._c(list(pts) + [pts[0]]), fill=line, width=int(lw * SS), joint="curve")
    def line(s, pts, fill, lw=2): s.d.line(s._c(pts), fill=fill, width=max(1, int(lw * SS)), joint="curve")
    def arc(s, x0, y0, x1, y1, a0, a1, fill, lw=2): s.d.arc(sum(map(list, s._c([(x0, y0), (x1, y1)])), []), a0, a1, fill=fill, width=max(1, int(lw * SS)))
    def pie(s, x0, y0, x1, y1, a0, a1, fill): s.d.pieslice(sum(map(list, s._c([(x0, y0), (x1, y1)])), []), a0, a1, fill=fill)
    def arr(s): return np.array(s.im.resize((s.w, s.h), Image.LANCZOS))

def _font(px):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        try: return ImageFont.truetype(p, px * SS)
        except Exception: pass
    return None

# ---------- চরিত্র-নকশা (look-এর ইংরেজি বর্ণনা থেকে) ----------
COLORS = {"red": (214, 48, 49), "blue": (41, 98, 198), "green": (46, 160, 90), "yellow": (250, 204, 21), "orange": (245, 130, 32), "purple": (130, 70, 190), "pink": (240, 130, 180),
          "white": (245, 245, 245), "black": (35, 35, 40), "brown": (120, 72, 40), "gray": (140, 140, 150), "grey": (140, 140, 150), "golden": (230, 190, 70), "blonde": (235, 200, 100),
          "maroon": (128, 30, 50), "teal": (20, 150, 150), "navy": (30, 50, 110), "cream": (245, 230, 200), "khaki": (190, 170, 110), "saffron": (250, 150, 30)}
SKINS = [(255, 224, 189), (241, 194, 125), (224, 172, 105), (198, 134, 66), (150, 96, 52), (110, 70, 38)]
PALETTE = [(214, 48, 49), (41, 98, 198), (46, 160, 90), (250, 170, 30), (130, 70, 190), (20, 150, 150), (240, 110, 150)]

def _color_before(words, text, default):
    m = re.search(r"(" + "|".join(COLORS) + r")(?:\s+|-)(?:[a-z]+\s+){0,2}(?:" + "|".join(words) + ")", text)
    return COLORS[m.group(1)] if m else default

def design_from_look(look, voice="male", cid="c1", seed=1, **over):
    t = (look or "").lower(); rng = random.Random(f"{cid}{seed}"); age_n = re.search(r"(\d{1,2})[- ]?(?:year|yr)", t)
    n = int(age_n.group(1)) if age_n else None
    age = "child" if (voice == "child" or re.search(r"\b(child|kid|little|toddler)\b", t) or (n and n < 13)) else "elder" if (voice == "elder" or re.search(r"\b(old|elder|grand|aged)\b", t) or (n and n > 60)) else "adult"
    female = voice == "female" or bool(re.search(r"\b(girl|woman|lady|she|female|mother|mom|aunt|grandmother|dress|saree|sari|braid|braids)\b", t))
    skin = SKINS[1] if re.search(r"\b(fair|light skin|pale)\b", t) else SKINS[4] if re.search(r"\b(dark skin|dark-skinned)\b", t) else SKINS[rng.choice([1, 2, 2, 3, 3, 4])]
    hair = _color_before(["hair", "braid", "braids", "beard", "mustache"], t, (235, 235, 235) if age == "elder" else rng.choice([(30, 25, 25), (30, 25, 25), (70, 45, 30), (20, 20, 25)]))
    style = "bald" if re.search(r"\b(bald)\b", t) else ("braids" if "braid" in t else "bun" if "bun" in t else "long" if (female and not re.search(r"short hair", t)) else "short")
    d = dict(id=cid, age=age, female=female, skin=skin, hair=hair, hair_style=style, shirt=_color_before(["shirt", "dress", "saree", "sari", "kurta", "panjabi", "jacket", "t-shirt", "top", "uniform", "clothes", "robe"], t, rng.choice(PALETTE)),
             pants=_color_before(["pants", "trousers", "jeans", "lungi", "skirt"], t, rng.choice([(50, 60, 90), (60, 50, 45), (40, 40, 48)])), dress=bool(re.search(r"\b(dress|saree|sari|skirt|gown)\b", t)),
             glasses=bool(re.search(r"glasses|spectacles", t)), beard=bool(re.search(r"beard", t)), mustache=bool(re.search(r"mustache|moustache", t)) or (age == "elder" and not female and rng.random() < .4),
             hat=(_color_before(["cap", "hat", "turban", "topi"], t, rng.choice(PALETTE)) if re.search(r"\b(cap|hat|turban|topi)\b", t) else None), build=1.25 if re.search(r"\b(fat|plump|stout|chubby)\b", t) else 0.85 if re.search(r"\b(thin|slim|skinny)\b", t) else 1.0,
             pattern=rng.choice(["plain", "stripe", "dots", "plain"]), u=47)
    if d["age"] == "child": d["u"] = 36
    if d["age"] == "elder": d["u"] = 44
    if d["beard"] or d["mustache"]: d["beard_col"] = hair
    d.update(over); return d

# ---------- আবেগ → মুখের ভঙ্গি ----------
EXPR = {"neutral": ("flat", "open", "smile"), "happy": ("up", "open", "smile_big"), "sad": ("sad", "open", "frown"), "angry": ("angry", "angry", "frown"), "surprised": ("high", "wide", "o"),
        "scared": ("sad_high", "wide", "wobble"), "excited": ("up", "wide", "smile_big"), "tender": ("sad", "happy", "smile"), "funny": ("up", "open", "smile_big")}
ICONS = {"sad": "sweat", "angry": "anger", "scared": "sweat", "surprised": "exclaim", "excited": "star", "tender": "heart", "funny": "star"}

class Puppet:
    """একটি চরিত্রের সব কাগজ-অংশ (মাথা, ধড়, হাত, পা) + পোজ থেকে ছবি আঁকা।"""
    def __init__(s, d):
        s.d = d; s.u = u = d["u"]; s.head_cache = {}; hs = 1.18 if d["age"] == "child" else 1.0; s.hs = hs
        s.hw, s.hh = int(2.5 * u * hs), int(2.65 * u * hs); s.tw, s.th = int(2.1 * u * d["build"]), int(2.7 * u); s.neck = int(0.55 * u)
        s.leg_h = int(2.9 * u * (0.82 if d["age"] == "child" else 1)); s.arm_w = int(0.52 * u); s.arm_h = int(1.45 * u); s.build_body()

    def _pat(s, D, x0, y0, x1, y1, col):
        p = s.d["pattern"]
        if p == "stripe":
            for yy in range(int(y0) + 14, int(y1) - 6, 22): D.line([(x0 + 6, yy), (x1 - 6, yy)], _shade(col, 0.72), 5)
        elif p == "dots":
            for yy in range(int(y0) + 16, int(y1) - 8, 26):
                for xx in range(int(x0) + 20, int(x1) - 10, 34): D.ell(xx, yy, xx + 8, yy + 8, _shade(col, 1.25))

    def build_body(s):
        d, u = s.d, s.u; sh, tw, th, nk = d["shirt"], s.tw, s.th, s.neck; skirt = int(1.5 * u) if d["dress"] else 0; sw = int(tw * 1.25) if d["dress"] else tw
        W_ = sw + 4; D = Dr(W_, nk + th + skirt, 14); cx = W_ / 2
        D.rr(cx - nk / 2, 0, cx + nk / 2, nk + 10, 6, d["skin"], INK, 2)                              # গলা
        if d["dress"]: D.poly([(cx - tw / 2, nk + th * 0.55), (cx + tw / 2, nk + th * 0.55), (cx + sw / 2, nk + th + skirt), (cx - sw / 2, nk + th + skirt)], sh, INK, 2)
        D.rr(cx - tw / 2, nk - 4, cx + tw / 2, nk + th * (0.62 if d["dress"] else 1.0), int(0.5 * u), sh, INK, 2)    # ধড়
        s._pat(D, cx - tw / 2, nk, cx + tw / 2, nk + th, sh)
        D.poly([(cx - nk * .55, nk - 4), (cx + nk * .55, nk - 4), (cx, nk + .5 * u)], d["skin"], INK, 2)            # কলার-V
        if not d["dress"]: D.line([(cx - tw / 2 + 4, nk + th - 14), (cx + tw / 2 - 4, nk + th - 14)], _shade(d["pants"], 0.8), 8)  # বেল্ট
        a = D.arr(); s.torso = prep(paperize(a)); s.torso_pivot = (cx + 14, nk + th + 14 - (0 if not d["dress"] else skirt) * 0 - 6)
        s.neck_pt = (cx + 14, 14 + 6); s.sh_pts = [(cx - tw / 2 + 0.28 * u + 14, nk + 0.5 * u + 14), (cx + tw / 2 - 0.28 * u + 14, nk + 0.5 * u + 14)]
        s.hip_y_in_torso = nk + th + 14 - 6
        aw, ah = s.arm_w, s.arm_h
        D = Dr(aw, ah, 12); D.rr(0, 0, aw, ah, aw / 2, sh, INK, 2); s.uarm = prep(paperize(D.arr(), 2)); s.uarm_pivot = (aw / 2 + 12, aw / 2 + 12); s.elbow = (aw / 2 + 12, ah - aw / 2 + 12)
        fh = int(ah * 1.05); D = Dr(aw, fh, 12); D.rr(2, 0, aw - 2, fh - aw * .6, aw / 2, d["skin"], INK, 2); D.ell(-aw * .08, fh - aw * 1.15, aw * 1.08, fh - aw * .05, d["skin"], INK, 2)
        s.farm = prep(paperize(D.arr(), 2)); s.farm_pivot = (aw / 2 + 12, aw / 2 + 12)
        lw, lh = int(0.72 * u), s.leg_h; D = Dr(lw + int(.45 * u), lh, 12)
        D.rr(0, 0, lw, lh - 12, int(.3 * u), d["skin"] if d["dress"] else d["pants"], INK, 2); D.ell(-2, lh - int(.5 * u), lw + int(.5 * u), lh + 4, (60, 40, 40) if not d["dress"] else (170, 50, 70), INK, 2)
        s.leg = prep(paperize(D.arr(), 2)); s.leg_pivot = (lw / 2 + 12, 12 + 6)

    # ---------- মাথা (মুখের ভঙ্গিসহ; ক্যাশ করা) ----------
    def head(s, eyes="open", brow="flat", mouth="smile", look=0):
        key = (eyes, brow, mouth, look)
        if key in s.head_cache: return s.head_cache[key]
        d, u, hw, hh = s.d, s.u, s.hw, s.hh; Wc, Hc = int(hw * 1.3), int(hh * 1.45); D = Dr(Wc, Hc, 14); cx, cy = Wc / 2, Hc * 0.6; sk = d["skin"]; hr = d["hair"]; st = d["hair_style"]
        if st in ("long", "braids"): D.rr(cx - hw * .62, cy - hh * .3, cx + hw * .62, cy + hh * (0.95 if st == "long" else 0.35), int(hw * .3), hr, INK, 2)   # পেছনের চুল
        if st == "braids":
            for sx in (-1, 1):
                for k in range(4): D.ell(cx + sx * hw * .62 - 9, cy + hh * .3 + k * 22, cx + sx * hw * .62 + 11, cy + hh * .3 + k * 22 + 24, hr, INK, 2)
        D.ell(cx - hw * .53, cy - hh * .06, cx - hw * .43, cy + hh * .16, sk, INK, 2); D.ell(cx + hw * .43, cy - hh * .06, cx + hw * .53, cy + hh * .16, sk, INK, 2)   # কান
        D.ell(cx - hw / 2, cy - hh / 2, cx + hw / 2, cy + hh / 2, sk, INK, 2)                                                                                            # মুখ
        top = cy - hh / 2
        if st != "bald" and not d["hat"]:                                                                                                                                # সামনের চুল
            D.pie(cx - hw * .53, top - hh * .10, cx + hw * .53, top + hh * .62, 180, 360, hr)
            if st == "bun": D.ell(cx - hw * .17, top - hh * .27, cx + hw * .17, top + hh * .03, hr, INK, 2)
            D.arc(cx - hw * .53, top - hh * .10, cx + hw * .53, top + hh * .62, 180, 360, INK, 2)
        if d["hat"]:
            D.pie(cx - hw * .56, top - hh * .26, cx + hw * .56, top + hh * .52, 180, 360, d["hat"]); D.rr(cx - hw * .64, top + hh * .12, cx + hw * .64, top + hh * .22, 4, _shade(d["hat"], .8), INK, 2)
        ex = hw * .21; ey = cy - hh * .04; er = hw * .095
        for sx in (-1, 1):                                                                                                                                              # চোখ
            x = cx + sx * ex
            if eyes in ("open", "wide", "angry"):
                r = er * (1.35 if eyes == "wide" else 1.0); D.ell(x - r, ey - r * 1.15, x + r, ey + r * 1.15, (255, 255, 255), INK, 2); pr = r * (0.42 if eyes == "wide" else 0.55)
                D.ell(x + look * r * .35 - pr, ey - pr, x + look * r * .35 + pr, ey + pr, (25, 20, 30))
                if eyes == "angry": D.poly([(x - r * 1.1, ey - r * 1.3), (x + r * 1.1, ey - r * 1.3), (x + sx * -r * 1.1, ey - r * .1 + (0))], sk)
            elif eyes == "happy": D.arc(x - er, ey - er * .6, x + er, ey + er * 1.4, 200, 340, INK, 3)
            else: D.line([(x - er, ey + 2), (x + er, ey + 2)], INK, 3)
            by = ey - er * (2.7 if brow in ("high", "sad_high") else 2.2 if brow == "up" else 1.9)                                                                      # ভুরু
            if brow in ("angry",): D.line([(x - er * 1.1, by - sx * -er * .6 * -1), (x + er * 1.1, by + sx * -er * .2 + er * .55)] if sx < 0 else [(x - er * 1.1, by + er * .55), (x + er * 1.1, by - er * .1)], INK, 4)
            elif brow in ("sad", "sad_high"): D.line([(x - er * 1.1, by + (er * .5 if sx < 0 else -er * .3)), (x + er * 1.1, by + (-er * .3 if sx < 0 else er * .5))], INK, 4)
            else: D.line([(x - er * 1.1, by + (er * .1 if brow == "up" else 0)), (x + er * 1.1, by - (er * .35 if brow in ("up", "high") else 0))], INK, 4)
        if d["glasses"]:
            for sx in (-1, 1): D.ell(cx + sx * ex - er * 1.7, ey - er * 1.7, cx + sx * ex + er * 1.7, ey + er * 1.7, None, INK, 3)
            D.line([(cx - ex + er * 1.7, ey), (cx + ex - er * 1.7, ey)], INK, 3)
        D.ell(cx - hw * .045, cy + hh * .05, cx + hw * .045, cy + hh * .12, _shade(sk, .86), None)                                                                         # নাক
        my = cy + hh * .26; mw = hw * .17
        if d.get("beard"): D.pie(cx - hw * .48, cy - hh * .02, cx + hw * .48, cy + hh * .66, 0, 180, d["beard_col"]); D.arc(cx - hw * .48, cy - hh * .02, cx + hw * .48, cy + hh * .66, 0, 180, INK, 2)
        if mouth == "smile": D.arc(cx - mw, my - mw * .9, cx + mw, my + mw * .6, 20, 160, INK, 3)
        elif mouth == "frown": D.arc(cx - mw * .8, my, cx + mw * .8, my + mw * 1.4, 200, 340, INK, 3)
        elif mouth == "flat": D.line([(cx - mw * .7, my + 4), (cx + mw * .7, my + 4)], INK, 3)
        elif mouth == "small": D.ell(cx - mw * .45, my - mw * .2, cx + mw * .45, my + mw * .5, (110, 30, 40), INK, 2)
        elif mouth == "wide": D.pie(cx - mw, my - mw * .6, cx + mw, my + mw * 1.3, 0, 180, (110, 30, 40)); D.arc(cx - mw, my - mw * .6, cx + mw, my + mw * 1.3, 0, 180, INK, 3); D.line([(cx - mw, my + mw * .35), (cx + mw, my + mw * .35)], INK, 3)
        elif mouth == "o": D.ell(cx - mw * .5, my - mw * .2, cx + mw * .5, my + mw * 1.0, (110, 30, 40), INK, 3)
        elif mouth == "big":
            D.pie(cx - mw * 1.25, my - mw * 1.0, cx + mw * 1.25, my + mw * 1.4, 0, 180, (110, 30, 40)); D.pie(cx - mw * 1.25, my - mw * 1.0, cx + mw * 1.25, my + mw * .3, 0, 180, (255, 255, 255))
            D.arc(cx - mw * 1.25, my - mw * 1.0, cx + mw * 1.25, my + mw * 1.4, 0, 180, INK, 3); D.line([(cx - mw * 1.25, my + mw * .2), (cx + mw * 1.25, my + mw * .2)], INK, 2)
        elif mouth == "wobble": D.line([(cx - mw, my + 4), (cx - mw * .5, my - 3), (cx, my + 5), (cx + mw * .5, my - 3), (cx + mw, my + 4)], INK, 3)
        if d.get("mustache"): D.ell(cx - hw * .2, my - mw * 1.4, cx + hw * .2, my - mw * .35, d["hair"], INK, 2)
        spr = prep(paperize(D.arr())); piv = (cx + 14, cy + hh / 2 + 14 - 8); s.head_cache[key] = (spr, piv); return s.head_cache[key]

# ---------- ম্যাট্রিক্স ও ব্লিট ----------
def Tr(x, y): return np.array([[1, 0, x], [0, 1, y], [0, 0, 1]], np.float64)
def Rz(deg): c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg)); return np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]], np.float64)
def Sc(sx, sy): return np.array([[sx, 0, 0], [0, sy, 0], [0, 0, 1]], np.float64)

def blit(canvas, spr, M):
    h, w = spr.shape[:2]; M = M[:2]; q = (M[:, :2] @ np.float64([[0, 0], [w, 0], [w, h], [0, h]]).T).T + M[:, 2]
    x0, y0 = np.floor(q.min(0)).astype(int); x1, y1 = np.ceil(q.max(0)).astype(int); x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, canvas.shape[1]), min(y1, canvas.shape[0])
    if x1 <= x0 or y1 <= y0: return
    M2 = M.copy(); M2[0, 2] -= x0; M2[1, 2] -= y0
    r = cv2.warpAffine(spr, M2, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0)); a = r[..., 3:4].astype(np.float32) / 255
    roi = canvas[y0:y1, x0:x1]; roi[:] = (r[..., :3].astype(np.float32) + roi.astype(np.float32) * (1 - a)).clip(0, 255).astype(np.uint8)

def _noise(t, ph, f=1.0): return math.sin(2 * math.pi * f * t + ph) * 0.6 + math.sin(2 * math.pi * f * 2.3 * t + ph * 1.7) * 0.4

def pose_for(a, t):
    """a: actor dict → পোজ (কোণ/অফসেট)। t = অ্যানিমেশন-সময় (সেকেন্ড)।"""
    ph = a.get("ph", 0.0); sp = a.get("speaking", False); amp = a.get("amp", 0.0) if sp else 0.0; emo = a.get("emotion", "neutral"); lt = a.get("local_t", 9.0); walking = a.get("walk", 0.0)
    expr = EXPR.get(emo, EXPR["neutral"]); blink = ((t + ph * 3) % 3.7) < 0.14
    p = dict(bob=math.sin(2 * math.pi * 0.9 * t + ph) * 2.5 + amp * 5, tilt=_noise(t, ph, 0.35) * 1.4, head=_noise(t, ph + 1, 0.5) * 2.2 + (math.sin(2 * math.pi * 3.1 * t) * amp * 5 if sp else 0), hop=0.0, legL=0.0, legR=0.0)
    g = max(0.0, math.sin(2 * math.pi * (0.5 + 0.1 * (ph % 1)) * t + ph * 2)) * (0.35 + amp) if sp else 0.0
    ua, fa = 7 + math.sin(t * 1.3 + ph) * 3, 4; ub, fb = 7 + math.cos(t * 1.1 + ph) * 3, 4
    if emo in ("angry",): p["head"] += 3 * math.sin(t * 20) * (1 if sp else .3); ua, fa, ub, fb = 40 + g * 25, -70, 40 + g * 25, -70
    elif emo in ("surprised", "scared"): ua, fa, ub, fb = 70, -25, 70, -25; p["bob"] -= 3
    elif emo in ("happy", "excited", "funny"): ua, fa = 18 + g * 70, -30 - g * 50; ub, fb = 12 + g * 40, -20 - g * 30; p["bob"] += math.sin(t * 7) * (2 if emo != "happy" else 0.8)
    elif emo in ("sad", "tender"): p["head"] += 6; ua, ub = 4, 4; p["bob"] *= 0.5; p["tilt"] += 2
    else: ua, fa = 8 + g * 62, -10 - g * 50; ub, fb = 8 + g * 14, -8 - g * 10
    p.update(armL=ua, foreL=fa, armR=ub, foreR=fb)
    if lt < 0.45 and a.get("hop_on_start"): p["hop"] = abs(math.sin(lt / 0.45 * math.pi * 2)) * 24
    if walking > 0: sw = math.sin(t * 14) * 22 * walking; p["legL"], p["legR"] = sw, -sw; p["bob"] += abs(math.sin(t * 14)) * 5 * walking; p["armL"] += -sw * .6; p["armR"] += sw * .6
    gesture = a.get("gesture", "talk")
    if gesture == "point": ua, fa, ub, fb = 72, -38, 8, -8
    elif gesture == "shrug": ua, fa, ub, fb = 48, -25, 48, 25
    elif gesture == "hands_up": ua, fa, ub, fb = 115, -35, 115, 35
    elif gesture == "arms_open": ua, fa, ub, fb = 82, -12, 82, 12
    elif gesture == "crossed": ua, fa, ub, fb = -48, 82, -48, -82
    elif gesture == "thinking": ua, fa, ub, fb = 65, -75, 4, -4
    elif gesture == "listen": ua, fa, ub, fb = 5, 3, 5, -3
    lvl = 0 if not sp else (0 if amp < .06 else 1 if amp < .22 else 2 if amp < .5 else 3)
    if lvl == 0: mouth = {"smile_big": "smile", "wobble": "wobble", "o": "o"}.get(expr[2], expr[2]) if not sp else ("smile" if expr[2] not in ("frown",) else "frown")
    elif lvl == 1: mouth = "small"
    elif lvl == 2: mouth = "wide"
    else: mouth = ("o" if int(t * ANIM_FPS) % 2 else "big") if emo not in ("sad", "tender") else "wide"
    eyes = "closed" if blink and expr[1] != "angry" else expr[1]
    p.update(eyes=eyes, brow=expr[0], mouth=mouth, look=a.get("look", 0)); return p

def draw_puppet(canvas, P, a, t, style="cutout"):
    """একটি চরিত্র canvas-এ আঁকে। a: x, y (পায়ের মাটি), scale, flip, emotion, speaking, amp, ..."""
    p = pose_for(a, t); sc = a.get("scale", 1.0); fl = -1 if a.get("flip") else 1; u = P.u
    G = Tr(a["x"], a["y"] - p["hop"] * sc) @ Sc(sc * fl, sc); hip = -P.leg_h + 6
    if style == "puppet": hip = -8; p["legL"] = p["legR"] = 0
    Wt = G @ Tr(0, hip - p["bob"]) @ Rz(p["tilt"] + (a.get("rock", 0.0))) @ Tr(-P.torso_pivot[0], -P.torso_pivot[1])
    parts = []; lh, lw = P.leg.shape[0], P.leg.shape[1]
    if style != "puppet":
        for sx, ang in ((-1, p["legL"]), (1, p["legR"])): parts.append((P.leg, G @ Tr(sx * 0.5 * u * P.d["build"], hip - p["bob"] * 0.5) @ Rz(ang) @ Tr(-P.leg_pivot[0], -P.leg_pivot[1])))
    if style == "puppet":   # রড-পাপেট: পেছনে কাঠের লাঠি
        top = G @ np.array([0, hip - P.th * .6, 1.0]); cv2.line(canvas, (int(top[0]), int(top[1])), (int(top[0]), canvas.shape[0] + 10), (40, 70, 110), max(4, int(10 * sc)), cv2.LINE_AA); cv2.line(canvas, (int(top[0]), int(top[1])), (int(top[0]), canvas.shape[0] + 10), (90, 150, 205), max(2, int(5 * sc)), cv2.LINE_AA)
    arms = []
    for k, (sp_, ang, fang) in enumerate(((P.sh_pts[0], p["armL"], p["foreL"]), (P.sh_pts[1], -p["armR"], -p["foreR"]))):
        Wu = Wt @ Tr(*sp_) @ Rz(ang) @ Tr(-P.uarm_pivot[0], -P.uarm_pivot[1]); Wf = Wu @ Tr(*P.elbow) @ Rz(fang) @ Tr(-P.farm_pivot[0], -P.farm_pivot[1]); arms.append(((P.uarm, Wu), (P.farm, Wf)))
    for spr, M in parts: blit(canvas, spr, M)
    blit(canvas, *arms[1][0]); blit(canvas, *arms[1][1]); blit(canvas, P.torso, Wt)
    hs, hp = P.head(p["eyes"], p["brow"], p["mouth"], p["look"]); Wh = Wt @ Tr(*P.neck_pt) @ Rz(p["head"]) @ Tr(-hp[0], -hp[1] - 4); blit(canvas, hs, Wh)
    blit(canvas, *arms[0][0]); blit(canvas, *arms[0][1])
    hc = Wh @ np.array([hs.shape[1] / 2, hs.shape[0] * 0.3, 1.0]); fc = Wh @ np.array([hs.shape[1] / 2, 14 + (hs.shape[0] - 28) * 0.6, 1.0]); return (hc[0], hc[1], P.hh * sc * 0.55, fc[0], fc[1])   # মাথার-উপর বিন্দু, আইকন-ব্যাসার্ধ, মুখের কেন্দ্র

# ---------- আবেগ-আইকন ----------
_ICON = {}
def icon(kind):
    if kind in _ICON: return _ICON[kind]
    D = Dr(70, 70, 10)
    if kind == "sweat": D.poly([(35, 4), (14, 40), (56, 40)], (120, 190, 255), INK, 2); D.ell(14, 28, 56, 64, (120, 190, 255), INK, 2)
    elif kind == "anger":
        for dx, dy in ((0, 0), (36, 36)): D.arc(dx, dy, dx + 34, dy + 34, 90, 180, (230, 40, 40), 7); D.arc(dx, dy, dx + 34, dy + 34, 270, 360, (230, 40, 40), 7)
        D.arc(36, 0, 70, 34, 0, 90, (230, 40, 40), 7); D.arc(36, 0, 70, 34, 180, 270, (230, 40, 40), 7); D.arc(0, 36, 34, 70, 0, 90, (230, 40, 40), 7); D.arc(0, 36, 34, 70, 180, 270, (230, 40, 40), 7)
    elif kind == "exclaim": D.rr(26, 2, 44, 44, 8, (255, 210, 40), INK, 3); D.ell(25, 50, 45, 68, (255, 210, 40), INK, 3)
    elif kind == "heart": D.ell(6, 10, 38, 42, (240, 70, 110), INK, 2); D.ell(32, 10, 64, 42, (240, 70, 110), INK, 2); D.poly([(8, 32), (62, 32), (35, 66)], (240, 70, 110), None)
    elif kind == "star":
        pts = [(35 + (30 if i % 2 == 0 else 13) * math.sin(math.pi * i / 5), 36 - (30 if i % 2 == 0 else 13) * math.cos(math.pi * i / 5)) for i in range(10)]; D.poly(pts, (255, 220, 60), INK, 2)
    _ICON[kind] = prep(paperize(D.arr(), 2)); return _ICON[kind]

# ---------- ব্যাকগ্রাউন্ড: কাগজ-কাটা লেয়ার ----------
def bg_kind(text):
    t = (text or "").lower()
    for k, ws in (("night", ("night", "moon", "midnight", "dark sky", "star")), ("room", ("room", "kitchen", "house interior", "indoors", "school", "classroom", "bedroom", "office", "hall", "shop")), ("river", ("river", "boat", "lake", "pond", "water", "sea", "beach", "ghat")),
                  ("city", ("city", "street", "market", "road", "bazaar", "town", "building", "traffic")), ("forest", ("forest", "jungle", "woods", "sundarban", "mangrove")), ("desert", ("desert", "sand", "dune", "camel"))):
        if any(w in t for w in ws): return k
    return None      # কিছু না মিললে None → ডাকার জায়গা আগের দৃশ্যের ব্যাকগ্রাউন্ড ধরে রাখে (ধারাবাহিকতা)

def _grad(h, w, c0, c1):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]; row = np.array(c0, np.float32) * (1 - t) + np.array(c1, np.float32) * t; return np.repeat(row, w, 1)

def _wave(rng, w, base, amp, n=3):
    ph = [rng.uniform(0, 6.28) for _ in range(n)]; return [(x, base + sum(amp / (k + 1) * math.sin(x / (170 + k * 90) + ph[k]) for k in range(n))) for x in range(0, w + 40, 20)]

def _tree(D, x, y, s, rng, col):
    D.rr(x - 9 * s, y - 70 * s, x + 9 * s, y, 4, (110, 70, 40), INK, 2)
    for dx, dy, r in ((0, -100, 48), (-30, -80, 34), (30, -82, 36)): D.ell(x + (dx - r) * s, y + (dy - r) * s, x + (dx + r) * s, y + (dy + r) * s, _shade(col, rng.uniform(.9, 1.1)), INK, 2)

def _cloud(D, x, y, s):
    for dx, dy, r in ((0, 0, 30), (34, -10, 36), (70, 0, 30), (34, 12, 30)): D.ell(x + (dx - r) * s, y + (dy - r) * s, x + (dx + r) * s, y + (dy + r) * s, (255, 255, 255), None)
    D.rr(x - 30 * s, y + 6 * s, x + 100 * s, y + 40 * s, 14 * s, (255, 255, 255), None)

def make_bg(kind, seed=1, w=BGW, h=None):
    """রিটার্ন: [(premult-BGRA ছবি, প্যারালাক্স-ফ্যাক্টর)], প্রথমটি অস্বচ্ছ। ছবি আঁকা হয় 1600x720-এ।"""
    h = h or 720; rng = random.Random(f"{kind}{seed}"); L = []
    sky = {"day": ((120, 200, 250), (230, 245, 255)), "night": ((16, 22, 60), (70, 60, 120)), "river": ((140, 205, 245), (250, 235, 205)), "city": ((150, 190, 235), (250, 220, 200)),
           "forest": ((140, 200, 170), (235, 245, 200)), "desert": ((250, 190, 120), (255, 235, 190)), "room": ((235, 220, 190), (235, 220, 190))}[kind]
    base = _grad(h, w, sky[0], sky[1]).astype(np.uint8); L.append((np.dstack([base[..., ::-1], np.full((h, w), 255, np.uint8)]), 0.0))
    def layer(fn, f, ow=3, shadow=True):
        D = Dr(w, h, 0); fn(D); L.append((prep(paperize(D.arr(), ow, shadow, (4, 7))), f))
    gy = int(h * 0.80)
    if kind == "room":
        def wall(D):
            D.rr(0, 0, w, int(h * .72), 0, (235, 214, 170)); [D.rr(x, 0, x + 40, int(h * .72), 0, (226, 202, 156)) for x in range(0, w, 160)]
        layer(wall, .05, 0, False)
        def furn(D):
            D.rr(200, 120, 440, 330, 6, (170, 220, 245), INK, 4); D.line([(320, 120), (320, 330)], INK, 4); D.line([(200, 225), (440, 225)], INK, 4); D.rr(160, 100, 220, 360, 8, (200, 70, 80), INK, 3); D.rr(420, 100, 480, 360, 8, (200, 70, 80), INK, 3)
            D.rr(760, 140, 940, 280, 6, (250, 245, 235), INK, 4); D.rr(776, 156, 924, 264, 4, (120, 190, 150), None); D.ell(830, 180, 880, 230, (255, 210, 90), None)
            D.rr(1100, 300, 1400, 340, 6, (150, 100, 60), INK, 3); D.rr(1120, 340, 1140, 520, 4, (120, 80, 50), INK, 3); D.rr(1360, 340, 1380, 520, 4, (120, 80, 50), INK, 3)
            for k, c in enumerate(((220, 90, 90), (90, 150, 220), (240, 190, 70))): D.rr(1130 + k * 60, 250, 1170 + k * 60, 300, 4, c, INK, 2)
        layer(furn, .35)
        def floor(D): D.rr(0, int(h * .72), w, h, 0, (186, 130, 82), INK, 3); [D.line([(x, int(h * .72)), (x - 120, h)], _shade((186, 130, 82), .8), 3) for x in range(0, w + 200, 140)]
        layer(floor, .6, 3, True); return L
    if kind == "night":
        def sky_(D):
            [D.ell(x, y, x + 6, y + 6, (255, 250, 200), None) for x, y in ((rng.randint(0, w), rng.randint(0, int(h * .55))) for _ in range(70))]; D.ell(1100, 70, 1240, 210, (255, 245, 200), None); D.ell(1150, 60, 1260, 170, sky[0], None)
        layer(sky_, .03, 0, False)
    elif kind in ("day", "river", "city", "forest", "desert"):
        sunx = rng.randint(250, 1250)
        def sun(D): D.ell(sunx - 90, 70, sunx + 90, 250, (255, 240, 170), None); D.ell(sunx - 60, 100, sunx + 60, 220, (255, 214, 80) if kind != "desert" else (255, 170, 60), None)
        layer(sun, .02, 0, False)
        if kind != "desert":
            def clouds(D): [_cloud(D, rng.randint(0, w - 150), rng.randint(40, 230), rng.uniform(.8, 1.3)) for _ in range(5)]
            layer(clouds, .08, 2, True)
    hill1 = {"day": (150, 205, 150), "night": (30, 50, 90), "river": (140, 200, 150), "city": (185, 195, 215), "forest": (60, 130, 90), "desert": (240, 190, 120)}.get(kind, (150, 205, 150))
    hill2 = _shade(hill1, .82); ground = {"day": (96, 175, 90), "night": (24, 44, 70), "river": (110, 180, 100), "city": (110, 112, 125), "forest": (50, 110, 70), "desert": (226, 170, 100)}[kind]
    if kind == "city":
        def bld(D, col_k, hmin, hmax, ws):
            x = -20
            while x < w:
                bw = rng.randint(*ws); bh = rng.randint(hmin, hmax); c = _shade((170 + rng.randint(-25, 25), 175 + rng.randint(-25, 25), 195 + rng.randint(-20, 20)), col_k); D.rr(x, gy - bh, x + bw, gy, 3, c, INK, 3)
                for wy in range(gy - bh + 20, gy - 30, 38):
                    for wx in range(x + 14, x + bw - 24, 34): D.rr(wx, wy, wx + 18, wy + 22, 2, (255, 235, 150) if rng.random() < .45 else (120, 150, 190), None)
                x += bw + rng.randint(-4, 14)
        layer(lambda D: bld(D, .92, 160, 340, (90, 150)), .2); layer(lambda D: bld(D, 1.0, 120, 260, (110, 190)), .4)
    else:
        layer(lambda D: D.poly(_wave(rng, w, gy - 150, 55) + [(w + 40, h), (0, h)], hill1, INK, 3), .15)
        def mid(D):
            D.poly(_wave(rng, w, gy - 70, 38) + [(w + 40, h), (0, h)], hill2, INK, 3)
            if kind in ("day", "river", "forest", "night"):
                for _ in range(8 if kind != "forest" else 16): _tree(D, rng.randint(0, w), gy - 36 + rng.randint(-10, 12), rng.uniform(.7, 1.15), rng, _shade(hill2, .85))
            if kind == "desert": [(D.rr(x - 12, gy - 130, x + 12, gy - 20, 10, (80, 150, 90), INK, 3), D.rr(x - 38, gy - 100, x - 20, gy - 60, 8, (80, 150, 90), INK, 3), D.rr(x + 20, gy - 90, x + 38, gy - 50, 8, (80, 150, 90), INK, 3)) for x in (rng.randint(100, w - 100) for _ in range(4))]
            if kind == "river":
                for hx in (rng.randint(80, w - 200) for _ in range(3)): D.rr(hx, gy - 110, hx + 130, gy - 20, 4, (225, 190, 130), INK, 3); D.poly([(hx - 14, gy - 108), (hx + 65, gy - 170), (hx + 144, gy - 108)], (170, 100, 60), INK, 3); D.rr(hx + 50, gy - 70, hx + 80, gy - 20, 3, (110, 70, 40), INK, 2)
        layer(mid, .35)
    if kind == "river":
        def riv(D):
            D.poly([(0, gy - 10), (w, gy - 30)] + [(w, h), (0, h)], (90, 170, 225), INK, 3); [D.line([(x, y), (x + 40, y)], (230, 245, 255), 4) for x, y in ((rng.randint(0, w), rng.randint(gy + 10, h - 10)) for _ in range(26))]
            bx = 900; D.poly([(bx, gy + 10), (bx + 230, gy + 10), (bx + 190, gy + 50), (bx + 40, gy + 50)], (150, 90, 50), INK, 3); D.line([(bx + 115, gy + 10), (bx + 115, gy - 80)], INK, 4); D.poly([(bx + 118, gy - 78), (bx + 118, gy), (bx + 190, gy)], (250, 245, 235), INK, 3)
        layer(riv, .6)
    else:
        def gnd(D):
            D.rr(0, gy, w, h, 0, ground, INK, 3)
            if kind == "city": [D.line([(x, int(h * .93)), (x + 70, int(h * .93))], (245, 240, 220), 6) for x in range(0, w, 150)]
            else: [D.poly([(x, gy + 3), (x + 7, gy - 22), (x + 14, gy + 3)], _shade(ground, 1.15), INK, 2) for x in range(0, w, 46)]
        layer(gnd, .6)
    if kind in ("day", "forest", "river"):
        def fg(D):
            for _ in range(7):
                x = rng.randint(0, w); y = h - rng.randint(8, 40); D.ell(x - 40, y - 28, x + 40, y + 28, _shade(ground, .72), INK, 3)
                for k in range(3): D.ell(x - 28 + k * 28, y - 40, x - 10 + k * 28, y - 22, rng.choice([(250, 90, 100), (255, 210, 60), (250, 250, 250)]), None)
        layer(fg, .95)
    return L

def compose_bg(L, pan, W_=1280, H_=720):
    """লেয়ার-সহ প্যারালাক্স যোগ → BGR ছবি (W_xH_)।"""
    out = None; ox0 = (BGW - W_) // 2
    for img, f in L:
        ox = int(max(0, min(BGW - W_, ox0 + pan * f))); crop = img[:H_, ox:ox + W_]
        if out is None: out = crop[..., :3].copy()
        else: a = crop[..., 3:4].astype(np.float32) / 255; out = (crop[..., :3].astype(np.float32) + out.astype(np.float32) * (1 - a)).clip(0, 255).astype(np.uint8)
    return out

# ---------- থিয়েটার-মঞ্চ (পাপেট-স্টাইল): পর্দা, কাঠের মেঝে, স্পটলাইট ----------
_STAGE = {}
def stage_frame(W_=1280, H_=720):
    if "f" in _STAGE: return _STAGE["f"]
    D = Dr(W_, H_, 0); D.poly([(0, 0), (W_, 0), (W_, 92), (0, 92)], (150, 25, 40), INK, 4)
    for x in range(0, W_, 64): D.poly([(x, 92), (x + 32, 124), (x + 64, 92)], (170, 30, 48), INK, 3)
    for sx in (0, 1):
        x0 = 0 if sx == 0 else W_ - 150; D.rr(x0, 0, x0 + 150, H_, 0, (160, 28, 44), INK, 4)
        for k in range(1, 6): D.line([(x0 + k * 25, 60), (x0 + k * 25 + (6 if sx == 0 else -6), H_)], (120, 18, 34), 5)
    D.rr(0, int(H_ * .86), W_, H_, 0, (170, 110, 60), INK, 4); [D.line([(x, int(H_ * .86)), (x - 90, H_)], (130, 80, 45), 3) for x in range(0, W_ + 200, 120)]
    s = prep(paperize(D.arr(), 3, True, (0, 8))); sp = np.zeros((H_, W_), np.float32); yy, xx = np.mgrid[0:H_, 0:W_]; sp = np.clip(1 - (np.abs(xx - W_ / 2) / (W_ * .45) + np.clip((H_ * .9 - yy) / H_, 0, 1) * .3), 0, 1) ** 1.5
    _STAGE["f"] = (s, sp.astype(np.float32)); return _STAGE["f"]

def paper_grain(img, rng_seed=7, k=4.5):
    rng = np.random.default_rng(rng_seed); g = rng.normal(0, k, img.shape[:2]).astype(np.float32); return (img.astype(np.float32) + g[..., None]).clip(0, 255).astype(np.uint8)

def cam_warp(img, z, px, py, shake=0.0, rng=None):
    Hh, Ww = img.shape[:2]; sx = (rng.uniform(-1, 1) * shake) if shake > 0.5 and rng else 0; sy = (rng.uniform(-1, 1) * shake) if shake > 0.5 and rng else 0
    return cv2.warpAffine(img, np.float32([[z, 0, (1 - z) * Ww / 2 + px + sx], [0, z, (1 - z) * Hh / 2 + py + sy]]), (Ww, Hh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

class Stage:  # (প্রস্থ/উচ্চতা প্যারামিটার যোগ: পোর্ট্রেট 9:16-এর জন্য)
    """একটি দৃশ্যের কম্পোজিটর: ব্যাকগ্রাউন্ড + চরিত্র-অভিনেতা। frame() ANIM_FPS-এ ডাকা হয়।"""
    def __init__(s, style, puppets, seed=1, w=1280, h=720): s.style, s.puppets, s.seed, s.w, s.h = style, puppets, seed, w, h; s.bgc = {}; s.rain = None
    def bg(s, kind):
        if kind not in s.bgc: s.bgc[kind] = make_bg(kind, s.seed, BGW, s.h)
        return s.bgc[kind]
    def frame(s, kind, actors, t, pan=0.0, rain=False, particles=None):
        img = compose_bg(s.bg(kind), pan, s.w, s.h); H_, W_ = img.shape[:2]; gy = int(H_ * (0.86 if s.style == "puppet" else 0.93)); marks = []
        if s.style != "puppet":                                         # মাটির ছায়া (নরম)
            sh_ = np.zeros(img.shape[:2], np.uint8)
            for a in actors: cv2.ellipse(sh_, (int(a["x"]), int(a["y"]) - 2), (int(90 * a.get("scale", 1)), int(13 * a.get("scale", 1))), 0, 0, 360, 255, -1, cv2.LINE_AA)
            sh_ = cv2.GaussianBlur(sh_, (0, 0), 6).astype(np.float32)[..., None] / 255 * 0.35; img = (img.astype(np.float32) * (1 - sh_)).astype(np.uint8)
        for a in actors:
            P = s.puppets[a["id"]]; a["pan"] = pan; hc = draw_puppet(img, P, a, t, s.style); marks.append((a, hc))
        for a, hc in marks:
            k = ICONS.get(a.get("emotion", "neutral"))
            if k and (a.get("speaking") or a.get("emotion") in ("angry", "scared")) and hc: ic = icon(k); fl = 1 + 0.06 * math.sin(t * 6); blit(img, ic, Tr(hc[0] + hc[2] * 1.15, hc[1] - hc[2] * 1.6 + math.sin(t * 5) * 3) @ Sc(fl * .8, fl * .8))
        if rain:
            rng = np.random.default_rng(int(t * ANIM_FPS)); xs = rng.integers(0, W_, 90); ys = rng.integers(0, H_, 90); [cv2.line(img, (int(x), int(y)), (int(x - 8), int(y + 26)), (235, 215, 190), 2, cv2.LINE_AA) for x, y in zip(xs, ys)]
        if s.style == "puppet":
            fr, sp = stage_frame(W_, H_); a = fr[..., 3:4].astype(np.float32) / 255; img = (fr[..., :3].astype(np.float32) + img.astype(np.float32) * (1 - a)); img = (img * (0.72 + 0.38 * sp[..., None])).clip(0, 255).astype(np.uint8)
        return paper_grain(img, int(t * ANIM_FPS) % 5)
