"""কোডে আঁকা কার্টুন চরিত্র: একই চেহারা সামনে, পাশে (ডানমুখী) ও পেছন থেকে। জোড়ার বিন্দু নিজেই জানা, তাই কাটার ভুল নেই।
build(look, voice, seed, folder) → {view: {"parts": {নাম: png}, "joints_of": ..., "size": [w, h], "eyes", "mouth", "skin", "skirt"}}"""
import os, hashlib, random
from PIL import Image, ImageDraw, ImageChops, ImageFilter

K, W, H = 3, 600, 1000                      # ৩ গুণ বড় করে এঁকে ছোট করা (মসৃণ কিনার)
INK = (43, 28, 24, 255)
COLORS = {"red": (200, 66, 62), "blue": (52, 104, 180), "green": (40, 140, 96), "yellow": (232, 182, 52), "white": (236, 232, 222),
          "black": (48, 46, 52), "pink": (222, 110, 148), "purple": (128, 88, 168), "orange": (228, 126, 48), "brown": (138, 92, 60)}
SKINS = [(236, 188, 146), (214, 160, 118), (190, 136, 98)]

def style(look, voice, seed):
    rnd = random.Random(int(hashlib.md5(f"{look}|{voice}|{seed}".encode()).hexdigest()[:8], 16))
    words = (look or "").lower()
    named = [c for w, c in sorted(COLORS.items(), key=lambda x: words.find(x[0])) if w in words]
    shirt = named[0] if named else rnd.choice(list(COLORS.values()))
    pants = named[1] if len(named) > 1 else rnd.choice([(58, 70, 110), (70, 62, 58), (44, 60, 72)])
    female = voice == "female" or any(w in words.split() for w in ("woman", "girl", "mother", "grandmother"))
    old = voice == "elder" or any(w in words for w in ("old", "elder", "grand"))
    return {"skin": rnd.choice(SKINS), "shirt": shirt, "pants": pants, "hair": (188, 186, 184) if old else rnd.choice([(34, 24, 22), (58, 36, 24)]),
            "female": female, "skirt": female and any(w in words for w in ("sari", "saree", "dress", "skirt", "burqa")) or female,
            "beard": "beard" in words or (old and not female and rnd.random() < .5), "glasses": "glasses" in words or "spectacles" in words,
            "bald": "bald" in words}

class Part:
    """একটি অংশ: আকার আঁকা হয় mask-এ, তারপর রং + কালো কিনার"""
    def __init__(self):
        self.im = Image.new("RGBA", (W * K, H * K))

    def shape(self, color, draw, outline=True):
        mask = Image.new("L", self.im.size)
        draw(ImageDraw.Draw(mask))
        box = mask.getbbox()
        if not box:
            return self
        box = (max(box[0] - 20, 0), max(box[1] - 20, 0), min(box[2] + 20, W * K), min(box[3] + 20, H * K))
        m = mask.crop(box)
        if outline:
            self.im.paste(Image.new("RGBA", m.size, INK), box[:2], m.filter(ImageFilter.MaxFilter(2 * 3 * K // 2 * 2 + 1)))
        self.im.paste(Image.new("RGBA", m.size, tuple(color[:3]) + (255,)), box[:2], m)
        return self

def _s(*v):
    return [x * K for x in v]

def capsule(a, b, ra, rb):
    def f(d):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = max((dx * dx + dy * dy) ** .5, 1e-6)
        px, py = -dy / n, dx / n
        d.polygon([tuple(_s(a[0] + px * ra, a[1] + py * ra)), tuple(_s(b[0] + px * rb, b[1] + py * rb)),
                   tuple(_s(b[0] - px * rb, b[1] - py * rb)), tuple(_s(a[0] - px * ra, a[1] - py * ra))], fill=255)
        for p, r in ((a, ra), (b, rb)):
            d.ellipse(_s(p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=255)
    return f

def oval(x, y, rx, ry):
    return lambda d: d.ellipse(_s(x - rx, y - ry, x + rx, y + ry), fill=255)

def poly(*pts):
    return lambda d: d.polygon([tuple(_s(*p)) for p in pts], fill=255)

def dark(c, f=.78):
    return tuple(int(v * f) for v in c[:3])

def _head(st, view):
    p, skin, hair = Part(), st["skin"], st["hair"]
    cx, cy = 300, 170
    if st["female"] and view != "front":
        p.shape(hair, oval(cx - (45 if view == "side" else 0), cy + 70, 105 if view == "back" else 70, 120))
    if st["female"] and view == "front":
        p.shape(hair, oval(cx, cy + 40, 138, 150))
    p.shape(skin, capsule((cx, 270), (cx, 345), 30, 32))
    p.shape(skin, oval(cx, cy, 112 if view != "side" else 105, 128))
    if view == "side":
        p.shape(skin, poly((398, 165), (432, 204), (398, 212)))                     # নাক
    if view == "back":
        if not st["bald"]:
            p.shape(hair, oval(cx, cy - 8, 118, 124))
        return p, [], None
    if not st["bald"]:
        cap = Part().shape(hair, oval(cx if view == "front" else cx - 16, cy - 22, 120, 118))
        cut = Image.new("L", p.im.size, 0)
        ImageDraw.Draw(cut).polygon([tuple(_s(*q)) for q in (((150, 0), (450, 0), (450, 128), (150, 128)) if view == "front"
                                     else ((150, 0), (450, 0), (450, 118), (318, 122), (296, 250), (150, 250)))], fill=255)
        cap.im.putalpha(ImageChops.multiply(cap.im.getchannel("A"), cut))
        p.im.alpha_composite(cap.im)
    d = ImageDraw.Draw(p.im)
    eyes = [(256, 176), (344, 176)] if view == "front" else [(366, 176)]
    for x, y in eyes:
        d.ellipse(_s(x - 17, y - 20, x + 17, y + 20), fill=(255, 255, 255, 255), outline=INK, width=3 * K)
        d.ellipse(_s(x - 8, y - 9, x + 8, y + 11), fill=INK)
        d.line(_s(x - 20, y - 34, x + 20, y - 38), fill=dark(hair, .7) + (255,), width=8 * K)
        if st["glasses"]:
            d.ellipse(_s(x - 30, y - 30, x + 30, y + 30), outline=INK, width=5 * K)
    mouth = (300, 244) if view == "front" else (376, 244)
    if st["beard"]:
        p.shape(dark(hair, .92), poly((mouth[0] - 66, 232), (mouth[0] - 20, 258), (mouth[0] + 20, 258), (mouth[0] + 40, 236),
                                      (mouth[0] + 26, 312), (mouth[0] - 26, 312)))
        d = ImageDraw.Draw(p.im)
    if view == "front":
        d.arc(_s(292, 190, 308, 218), 20, 160, fill=INK, width=4 * K)
    d.arc(_s(mouth[0] - 26, mouth[1] - 22, mouth[0] + 26, mouth[1] + 10), 25, 155, fill=(130, 40, 50, 255), width=6 * K)
    return p, eyes, mouth

def draw(st, view):
    """→ {নাম: (Part, জোড়া, অভিভাবক, z)}, চোখ, মুখ"""
    skin, shirt, pants, shoe = st["skin"], st["shirt"], st["pants"], (52, 36, 32)
    side = view == "side"
    hips, neck = (300, 610), (300, 305)
    parts = {}
    half_top, half_low = (58, 56) if side else (92, 70)
    torso = Part().shape(shirt, poly((300 - half_top + 14, 322), (300 + half_top - 14, 322), (300 + half_top, 356),
                                     (300 + half_low, 640), (300 - half_low, 640), (300 - half_top, 356)))
    if not side and view == "front":
        torso.shape(dark(shirt), poly((272, 322), (328, 322), (300, 368)), outline=False)
    parts["torso"] = (torso, hips, "root", 0)
    head, eyes, mouth = _head(st, view)
    parts["head"] = (head, neck, "torso", 2)
    for d in "lr":
        out = -1 if d == "l" else 1
        far = side and d == "l"
        c = (lambda col: dark(col, .72)) if far else (lambda col: col)
        if side:
            sh, el, wr, tip = (300, 366), (304, 476), (310, 578), (314, 628)
            hx, knee, ankle, toe = 300, (300, 782), (300, 946), (358, 976)
        else:
            sh, el, wr, tip = (300 + out * 92, 366), (300 + out * 124, 474), (300 + out * 150, 574), (300 + out * 160, 624)
            hx, knee, ankle, toe = 300 + out * 40, (300 + out * 44, 782), (300 + out * 48, 946), (300 + out * 68, 976)
        parts[f"uarm_{d}"] = (Part().shape(c(shirt), capsule(sh, el, 30, 25)), sh, "torso", -3 if far else 3)
        parts[f"farm_{d}"] = (Part().shape(c(skin), capsule(el, wr, 22, 17)), el, f"uarm_{d}", 1)
        parts[f"hand_{d}"] = (Part().shape(c(skin), capsule((wr[0], wr[1] + 8), (tip[0], tip[1] - 8), 24, 17)), wr, f"farm_{d}", 1)
        if not st["skirt"]:
            parts[f"thigh_{d}"] = (Part().shape(c(pants), capsule((hx, 620), knee, 41 if side else 37, 31)), (hx, 620), "root", -2 if far else -1)
            parts[f"shin_{d}"] = (Part().shape(c(pants), capsule(knee, ankle, 30, 23)), knee, f"thigh_{d}", 1)
        shoe_shape = capsule((ankle[0], 966), (toe[0], 974), 25, 21)
        parts[f"foot_{d}"] = (Part().shape(c(shoe), shoe_shape), ankle, "root" if st["skirt"] else f"shin_{d}", -2 if st["skirt"] else 1)
    if st["skirt"]:
        low = 92 if side else 132
        parts["skirt"] = (Part().shape(pants, poly((300 - half_low, 606), (300 + half_low, 606), (300 + low, 942), (300 - low, 942))), hips, "root", -1)
    return parts, eyes, mouth

def build(look, voice, seed, folder):
    st = style(look, voice, seed)
    key = hashlib.md5(f"v2|{sorted(st.items())}".encode()).hexdigest()[:10]
    out = {}
    for view in ("main", "side", "back"):
        parts, eyes, mouth = draw(st, "front" if view == "main" else view)
        full = Image.new("RGBA", (W, H))
        small = {n: (p.im.resize((W, H), Image.LANCZOS), j, par, z) for n, (p, j, par, z) in parts.items()}
        for im, *_ in sorted(small.values(), key=lambda v: v[3]):
            full.alpha_composite(im)
        box = full.getbbox()
        x0, y1 = box[0], box[3]
        cx = 300                                   # root = শরীরের মাঝখান, পায়ের তলা
        size = [2 * max(cx - box[0], box[2] - cx), y1 - box[1]]
        x0, y0 = cx - size[0] / 2, box[1]
        entry = {"parts": {}, "joints_of": {}, "size": size, "skirt": st["skirt"]}
        for n, (im, joint, parent, z) in small.items():
            b = im.getbbox()
            path = os.path.join(folder, f"pup_{key}_{view}_{n}.png")
            im.crop(b).save(path)
            entry["parts"][n] = path
            entry["joints_of"][n] = {"pivot": [joint[0] - b[0], joint[1] - b[1]], "joint": [joint[0] - x0, joint[1] - y0], "parent": parent, "z": z}
        rel = lambda q: [(q[0] - x0) / size[0], (q[1] - y0) / size[1]]
        entry.update(eyes=[rel(e) for e in eyes], eye_size=34 / size[0], mouth=rel(mouth) if mouth else None,
                     skin=st["skin"][0] << 16 | st["skin"][1] << 8 | st["skin"][2])
        entry["preview"] = os.path.join(folder, f"pup_{key}_{view}.png")
        full.crop((int(x0), int(y0), int(x0 + size[0]), y1)).save(entry["preview"])
        out[view] = entry
    return out
