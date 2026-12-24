"""টুডি-র ৩ডি ভাই: সব কিছু কোড থেকে তৈরি ৩ডি দুনিয়া (দোকান, রাস্তা, বাড়ি, গাছ, রিকশা, চরিত্র...)।
কোনো মডেল/ছবি/ডাউনলোড লাগে না: শুধু numpy + opencv। সফটওয়্যার রাস্টারাইজার (painter's algorithm) + টুন শেডিং।
toon.Studio-র মতোই: Studio3D(plan, seed).render(i, audio, pause, cap_png, out)"""
import math, random, subprocess, json
import numpy as np, cv2
import toon_art as T
import toon as T2

CW, CH, OW, OH = 900, 1600, 1080, 1920
RFPS, FPS = 24, 30            # ৩ডি ২৪fps-এ আঁকা হয়, ffmpeg ৩০fps করে দেয়
KMAX = 8                      # এক পলিগনে সর্বোচ্চ কোণ
FOCAL = (CH / 2) / math.tan(math.radians(30))
NEAR = 0.25

NAMED = dict(T.COLORS)
NAMED.update({"wood": (150, 100, 60), "tin": (150, 160, 170), "mud": (190, 150, 105), "brick": (178, 88, 70), "concrete": (185, 182, 175),
              "glass": (150, 200, 230), "asphalt": (70, 72, 80), "grass": (96, 175, 90), "water": (80, 160, 220), "sand": (226, 170, 100),
              "thatch": (200, 170, 95), "cyan": (60, 200, 210), "lime": (150, 210, 60), "magenta": (200, 60, 160)})

def col(v, default=(180, 180, 180)):
    if v is None: return tuple(default)
    if isinstance(v, str): return NAMED.get(v.lower().strip(), tuple(default))
    try:
        r = tuple(int(min(max(float(x), 0), 255)) for x in v)
        return r if len(r) == 3 else tuple(default)
    except (TypeError, ValueError): return tuple(default)

def shade(c, k): return tuple(int(max(0, min(255, v * k))) for v in c)
def mix(a, b, t): return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
def rot_y(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
def rot_x(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def rot_z(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
def unit(v): v = np.asarray(v, float); n = np.linalg.norm(v); return v / n if n > 1e-9 else v

def newell(V):
    return np.cross(V, np.roll(V, -1, axis=1)).sum(1)

# ============================ মেশ (জ্যামিতি-ভাণ্ডার) ============================
# ফ্ল্যাগ: 1=দু-পাশ, 2=নিজে জ্বলে, 4=ডিটেইল (মূল তলের সামনে আঁকা), 8=মাটির দাগ, 16=ছায়া, 32=ধার নেই, 64=নরম ধার (গোল আকার), 128=চরিত্র (বাইরের কালো রেখা)
class Mesh:
    def __init__(s):
        s.ch, s.R, s.t, s.sc, s.stk, s.anc, s.lamps, s.cfl = [], np.eye(3), np.zeros(3), 1.0, [], None, [], 0

    def push(s, x=0, y=0, z=0, ry=0, sc=1.0, R=None):
        s.stk.append((s.R, s.t, s.sc, s.anc))
        s.t = s.t + s.R @ (np.array([x, y, z], float) * s.sc)
        s.R = s.R @ (rot_y(ry) if R is None else R); s.sc *= sc
    def pop(s): s.R, s.t, s.sc, s.anc = s.stk.pop()
    def tf(s, V): return (np.asarray(V, float) * s.sc) @ s.R.T + s.t
    def anchor(s, p): s.anc = None if p is None else np.asarray(p, float)

    def add(s, V, color, fl=0, center=None):
        V = s.tf(np.asarray(V, float)); n = V.shape[0]; fl |= s.cfl
        if center is not None:
            c = s.tf(np.asarray(center, float)); flip = (newell(V) * (V.mean(1) - c)).sum(1) < 0
            V = np.where(flip[:, None, None], V[:, ::-1], V)
        else: fl |= 1
        a = np.full((n, 3), np.nan) if s.anc is None else np.broadcast_to(s.tf(s.anc), (n, 3))
        s.ch.append((V, np.broadcast_to(np.asarray(color, float), (n, 3)), np.full(n, fl, np.int32), a))

    # ---------- আদিম আকার ----------
    def box(s, cx, cy, cz, w, h, d, color, fl=0, top=None):
        hx, hy, hz = w / 2, h / 2, d / 2
        v = np.array([[sx * hx, sy * hy, sz * hz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]) + [cx, cy, cz]
        idx = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        cols = [color, color, color, top or color, shade(color, .92), shade(color, .92)]
        for k, ids in enumerate(idx): s.add(v[list(ids)][None], cols[k], fl, (cx, cy, cz))
    def frus(s, p0, p1, r0, r1, color, n=6, caps=True, fl=0):
        p0, p1 = np.array(p0, float), np.array(p1, float); d = p1 - p0
        a = np.array([0, 1.0, 0]) if abs(unit(d)[1]) < .9 else np.array([1.0, 0, 0]); u = unit(np.cross(d, a)); v = unit(np.cross(d, u))
        ang = [2 * math.pi * k / n for k in range(n)]
        A = np.array([p0 + r0 * (math.cos(t) * u + math.sin(t) * v) for t in ang]); B = np.array([p1 + r1 * (math.cos(t) * u + math.sin(t) * v) for t in ang])
        fl |= 64; c = (p0 + p1) / 2; Q = np.stack([A, np.roll(A, -1, 0), np.roll(B, -1, 0), B], 1); s.add(Q, color, fl, c)
        if caps and n <= KMAX:
            if r0 > 0: s.add(A[None], color, fl, c)
            if r1 > 0: s.add(B[None], color, fl, c)
    def ball(s, c, r, color, nu=8, nv=5, sc=(1, 1, 1), v0=0.0, v1=1.0, fl=0):
        fl |= 64; th = math.pi * (v0 + (v1 - v0) * np.arange(nv + 1) / nv); ph = 2 * math.pi * np.arange(nu) / nu
        X = r * sc[0] * np.sin(th)[:, None] * np.cos(ph)[None]; Z = r * sc[2] * np.sin(th)[:, None] * np.sin(ph)[None]; Y = r * sc[1] * np.cos(th)[:, None] * np.ones(nu)[None]
        R_ = np.stack([X, Y, Z], -1) + np.asarray(c, float)
        Q = np.stack([R_[:-1], np.roll(R_[:-1], -1, 1), np.roll(R_[1:], -1, 1), R_[1:]], 2).reshape(-1, 4, 3); s.add(Q, color, fl, c)
    def flat(s, pts, color, fl=0):   # একটি সমতল পলিগন, দু-পাশ দেখা যায়
        s.add(np.asarray(pts, float)[None], color, fl | 1, None)
    def decal(s, pts, color): s.flat(pts, color, 8 | 32)
    def rect_ground(s, x0, z0, x1, z1, color, y=0.0, step=2.5):
        xs = np.linspace(x0, x1, max(2, int(abs(x1 - x0) / step) + 1)); zs = np.linspace(z0, z1, max(2, int(abs(z1 - z0) / step) + 1))
        for i in range(len(xs) - 1):
            for j in range(len(zs) - 1): s.decal([(xs[i], y, zs[j]), (xs[i + 1], y, zs[j]), (xs[i + 1], y, zs[j + 1]), (xs[i], y, zs[j + 1])], color)
    def shadow(s, x, z, r):
        a = [2 * math.pi * k / 8 for k in range(8)]; s.add(np.array([[(x + r * math.cos(t), 0.01, z + r * 0.55 * math.sin(t)) for t in a]]), (0, 0, 0), 1 | 16 | 32, None)

    def finalize(s):
        if not s.ch: return Arr(np.zeros((0, KMAX, 3)), np.zeros((0, 3)), np.zeros(0, np.int32), np.zeros((0, 3)))
        Ps, Cs, Fs, As = [], [], [], []
        for V, C, F, A in s.ch:
            k = V.shape[1]
            if k < KMAX: V = np.concatenate([V, np.repeat(V[:, -1:], KMAX - k, 1)], 1)
            Ps.append(V); Cs.append(C); Fs.append(F); As.append(A)
        return Arr(np.concatenate(Ps), np.concatenate(Cs), np.concatenate(Fs), np.concatenate(As))

class Arr:
    def __init__(s, P, C, F, A):
        s.P, s.C, s.F, s.A = P, C, F, A
        s.N = newell(P) if len(P) else np.zeros((0, 3)); s.cen = P.mean(1) if len(P) else np.zeros((0, 3))
        s.A = np.where(np.isnan(A), s.cen, A) if len(P) else A
    def part(s, m): return Arr.__new__(Arr)._set(s.P[m], s.C[m], s.F[m], s.A[m], s.N[m], s.cen[m])
    def _set(s, P, C, F, A, N, cen): s.P, s.C, s.F, s.A, s.N, s.cen = P, C, F, A, N, cen; return s

def cat(a, b):
    if not len(b.P): return a
    if not len(a.P): return b
    return Arr.__new__(Arr)._set(*(np.concatenate([getattr(a, k), getattr(b, k)]) for k in ("P", "C", "F", "A", "N", "cen")))

# ============================ জিনিসপত্র (প্রিফ্যাব) ============================
# প্রতিটি ফাংশন: f(m, rng, o, night) ; m-এর বর্তমান ফ্রেমে (০,০,০) = মাটিতে বসার বিন্দু, সামনের মুখ = +z (ডানে +x)
PALETTE = [(214, 48, 49), (41, 98, 198), (46, 160, 90), (250, 170, 30), (130, 70, 190), (20, 150, 150), (240, 110, 150), (230, 120, 60)]
WALLS = [(236, 214, 170), (220, 190, 150), (200, 215, 225), (235, 190, 190), (205, 225, 200), (245, 230, 190), (225, 200, 130), (190, 205, 235)]

def window(m, w, h, night, lit, y, x=0.0, z=0.0, frame=(90, 70, 55)):
    m.anchor((x, y, z)); m.box(x, y, z + .03, w + .16, h + .16, .06, frame, fl=4)
    glass = (255, 222, 130) if (night and lit) else (140, 195, 225)
    m.box(x, y, z + .07, w, h, .04, glass, fl=4 | (2 if night and lit else 0)); m.box(x, y, z + .1, .05, h, .03, frame, fl=4); m.anchor(None)

def o_building(m, r, o, night):
    w, d, fl, fh = o.get("w", r.uniform(4.2, 6.2)), o.get("d", 6), int(o.get("floors", r.randint(2, 4))), o.get("fh", 3.0)
    c = col(o.get("c"), r.choice(WALLS)); h = fl * fh
    m.box(0, h / 2, -d / 2, w, h, d, c); m.box(0, h + .18, -d / 2, w + .3, .36, d + .3, shade(c, .78), top=shade(c, .9))
    m.anchor((0, h / 2, 0))
    for f in range(1, fl):
        for k in range(max(1, int(w // 1.7))):
            x = (k - (max(1, int(w // 1.7)) - 1) / 2) * 1.7; window(m, .9, 1.25, night, r.random() < .55, f * fh + 1.3, x, 0)
        m.box(0, f * fh + .05, .12, w + .1, .12, .3, shade(c, .8), fl=4)       # বারান্দার কার্নিশ
    m.anchor(None)
    if fl > 1 and r.random() < .5:    # ব্যালকনি
        m.box(0, fh + .5, .55, w * .6, .1, 1.0, shade(c, .7)); m.box(0, fh + .95, 1.0, w * .6, .85, .06, (70, 70, 80))

SHOPKINDS = {"tea": ((150, 70, 50), (230, 60, 60), [(240, 240, 235), (250, 190, 60), (200, 120, 70)]),
             "grocery": ((70, 130, 90), (60, 160, 90), [(250, 170, 30), (214, 48, 49), (46, 160, 90), (250, 240, 200)]),
             "pharmacy": ((235, 245, 245), (30, 150, 100), [(255, 255, 255), (60, 170, 120)]),
             "tailor": ((130, 70, 120), (130, 70, 190), [(214, 48, 49), (41, 98, 198), (250, 200, 60)]),
             "sweets": ((240, 200, 150), (240, 110, 150), [(250, 220, 120), (255, 255, 255), (240, 110, 150), (160, 90, 50)]),
             "fruit": ((120, 170, 90), (250, 160, 30), [(250, 80, 60), (250, 210, 60), (120, 190, 70), (250, 140, 40)]),
             "electronics": ((60, 70, 110), (41, 98, 198), [(30, 30, 40), (150, 190, 240)])}

def o_shop(m, r, o, night):
    """নিচে খোলা দোকান (শাটার, ছাউনি, সাইনবোর্ড, মালপত্র) + ওপরে ১-২ তলা"""
    kind = o.get("kind") if o.get("kind") in SHOPKINDS else r.choice(list(SHOPKINDS)); body, awn, goods = SHOPKINDS[kind]
    w, d = o.get("w", r.uniform(3.6, 5.2)), 6; wall = col(o.get("c"), r.choice(WALLS)); fl = int(o.get("floors", r.randint(1, 3))); fh = 3.0; h = fl * fh
    m.box(0, h / 2, -d / 2, w, h, d, wall); m.box(0, h + .18, -d / 2, w + .3, .36, d + .3, shade(wall, .78), top=shade(wall, .9))
    m.anchor((0, 1.5, 0)); m.box(0, 1.35, .04, w - .5, 2.4, .08, (45, 40, 45), fl=4)         # খোলা দোকানঘর (অন্ধকার ভেতর)
    m.box(-w / 2 + .12, 1.35, .06, .22, 2.5, .12, body, fl=4); m.box(w / 2 - .12, 1.35, .06, .22, 2.5, .12, body, fl=4)
    if night: m.box(0, 1.5, .09, w - .9, 1.6, .03, (255, 215, 130), fl=4 | 2)               # ভেতরের আলো
    m.anchor(None)
    m.box(0, 2.78, .1, w, .5, .2, body)                                                       # সাইনবোর্ড-পট্টি
    m.box(0, 2.78, .22, w - .4, .34, .05, mix(body, (255, 255, 255), .55), fl=4); m.anchor(None)
    n = max(4, int(w * 2.2))                                                                  # ডোরাকাটা ছাউনি
    for k in range(n):
        x0, x1 = -w / 2 + w * k / n, -w / 2 + w * (k + 1) / n; m.flat([(x0, 2.5, .1), (x1, 2.5, .1), (x1, 2.05, 1.25), (x0, 2.05, 1.25)], awn if k % 2 == 0 else (250, 250, 245))
    m.box(0, 0.55, .75, w - .9, .1, .7, (120, 85, 55)); m.box(0, .27, .75, w - 1.1, .54, .6, (110, 78, 50))   # কাউন্টার
    for k in range(max(3, int(w * 1.6))):                                                     # মালপত্র
        x = -w / 2 + .6 + k * (w - 1.2) / max(2, int(w * 1.6) - 1); m.ball((x, .72, .75), .12, goods[k % len(goods)], 6, 4); m.box(x, .8 + (k % 2) * .25, .45, .22, .24, .2, goods[(k + 1) % len(goods)])
    m.anchor((0, h / 2, 0))
    for f in range(1, fl):
        for k in range(max(1, int(w // 1.7))):
            x = (k - (max(1, int(w // 1.7)) - 1) / 2) * 1.7; window(m, .9, 1.25, night, r.random() < .55, f * fh + 1.3, x, 0)
    m.anchor(None)
    if kind == "tea":      # চায়ের দোকান: বেঞ্চ + কেটলি
        m.box(-w / 3, .3, 1.5, 1.4, .1, .45, (140, 95, 55)); m.frus((-w / 3 - .5, 0, 1.5), (-w / 3 - .5, .3, 1.5), .05, .05, (90, 60, 40), 5); m.frus((-w / 3 + .5, 0, 1.5), (-w / 3 + .5, .3, 1.5), .05, .05, (90, 60, 40), 5)
        m.frus((.3, .6, .75), (.3, .95, .75), .16, .11, (200, 200, 205), 8)

def o_hut(m, r, o, night):
    w, d, h = o.get("w", 3.4), o.get("d", 3), 2.2; wall = col(o.get("c"), r.choice([(190, 150, 105), (205, 170, 120), (175, 135, 95)]))
    roof = col(o.get("roof"), r.choice([(150, 160, 170), (120, 130, 150), (200, 170, 95)]))
    m.box(0, h / 2, 0, w, h, d, wall)
    ov = .5; m.flat([(-w / 2 - ov, h, d / 2 + ov), (w / 2 + ov, h, d / 2 + ov), (w / 2 + ov, h + 1.1, 0), (-w / 2 - ov, h + 1.1, 0)], roof)
    m.flat([(-w / 2 - ov, h, -d / 2 - ov), (w / 2 + ov, h, -d / 2 - ov), (w / 2 + ov, h + 1.1, 0), (-w / 2 - ov, h + 1.1, 0)], shade(roof, .85))
    m.flat([(-w / 2, h, d / 2), (w / 2, h, d / 2), (0, h + 1.05, d / 2)], shade(wall, .9)); m.flat([(-w / 2, h, -d / 2), (w / 2, h, -d / 2), (0, h + 1.05, -d / 2)], shade(wall, .85))
    m.anchor((0, 1, d / 2)); m.box(-.5, .9, d / 2 + .03, .8, 1.7, .06, (110, 75, 45), fl=4); m.anchor(None); window(m, .7, .6, night, True, 1.3, .9, d / 2)
    m.box(-.5, .06, d / 2 + .5, 1.3, .12, 1.0, shade(wall, .8))

def o_house(m, r, o, night):
    o2 = dict(o); o2.setdefault("floors", r.randint(1, 2)); o2.setdefault("w", 6); o2.setdefault("d", 5); o_building(m, r, o2, night)
    m.anchor((0, 1.2, 0)); m.box(1.2, 1.1, .05, 1.0, 2.1, .1, (110, 75, 45), fl=4); m.anchor(None)

def o_tree(m, r, o, night):
    h = o.get("h", r.uniform(2.8, 3.8)); g = col(o.get("c"), (60, 140, 70))
    m.frus((0, 0, 0), (0, h * .55, 0), .17, .1, (110, 72, 42), 6)
    for dx, dy, dz, rad in ((0, h * .82, 0, h * .33), (h * .17, h * .6, .12, h * .24), (-h * .16, h * .66, -.1, h * .23)): m.ball((dx, dy, dz), rad, shade(g, r.uniform(.88, 1.15)), 8, 5)

def o_palm(m, r, o, night):
    h = o.get("h", r.uniform(4.2, 5.4)); lean = r.uniform(-.5, .5); pts = [(lean * k * k / 9, h * k / 3, 0) for k in range(4)]
    for k in range(3): m.frus(pts[k], pts[k + 1], .17 - k * .03, .14 - k * .03, (140, 105, 70), 6)
    top = pts[3]
    for k in range(8):
        a = k * 45 + r.uniform(-8, 8); m.push(top[0], top[1], 0, a)
        m.flat([(0, 0, 0), (.9, .35, .3), (1.9, -.45, 0), (.9, .35, -.3)], (70, 150, 70)); m.pop()
    m.ball((top[0], top[1] - .1, 0), .17, (120, 85, 50), 6, 4)

def o_bush(m, r, o, night):
    g = col(o.get("c"), (70, 150, 80))
    for dx, dz, rad in ((0, 0, .5), (.45, .1, .38), (-.4, -.05, .34)): m.ball((dx, rad * .7, dz), rad, shade(g, r.uniform(.9, 1.1)), 7, 4)

def o_lamp(m, r, o, night):
    h = o.get("h", 4.4); m.frus((0, 0, 0), (0, h, 0), .09, .05, (70, 75, 85), 6); m.box(.35, h, 0, .8, .07, .07, (70, 75, 85))
    m.box(.72, h - .08, 0, .34, .14, .24, (255, 235, 160) if night else (230, 230, 220), fl=2 if night else 0); m.lamps.append(tuple(m.tf((.72, h - .12, 0))))

def o_bench(m, r, o, night):
    c = col(o.get("c"), (150, 100, 60)); m.box(0, .5, 0, 1.6, .1, .5, c); m.box(0, .85, -.22, 1.6, .5, .08, c)
    for sx in (-.7, .7): m.box(sx, .25, 0, .1, .5, .45, (80, 80, 90))

def o_table(m, r, o, night):
    w, d, h = o.get("w", 1.4), o.get("d", .8), o.get("h", .75); c = col(o.get("c"), (150, 100, 60)); m.box(0, h, 0, w, .08, d, c)
    for sx in (-1, 1):
        for sz in (-1, 1): m.box(sx * (w / 2 - .07), h / 2, sz * (d / 2 - .07), .08, h, .08, shade(c, .8))

def o_chair(m, r, o, night):
    c = col(o.get("c"), (170, 110, 60)); m.box(0, .48, 0, .5, .07, .5, c); m.box(0, .8, -.22, .5, .6, .06, c)
    for sx in (-1, 1):
        for sz in (-1, 1): m.box(sx * .21, .22, sz * .21, .06, .44, .06, shade(c, .8))

def o_bed(m, r, o, night):
    c = col(o.get("c"), (90, 140, 210)); m.box(0, .3, 0, 2.1, .35, 1.5, (140, 95, 55)); m.box(0, .55, .05, 2.0, .22, 1.4, (245, 245, 240)); m.box(.35, .68, .05, 1.35, .1, 1.42, c)
    m.box(-.8, .72, .05, .5, .16, .9, (255, 250, 245)); m.box(-1.05, .75, 0, .1, .9, 1.5, (120, 80, 45))

def o_shelf(m, r, o, night):
    m.box(0, 1.0, 0, 1.2, 2.0, .4, (140, 95, 55))
    for k in range(4):
        m.box(0, .3 + k * .5, .03, 1.1, .05, .4, (110, 75, 45), fl=4)
        for j in range(5): m.box(-.45 + j * .22, .5 + k * .5, .05, .14, .3 + .1 * ((j + k) % 2), .2, PALETTE[(j + k) % len(PALETTE)], fl=4)

def o_tv(m, r, o, night): m.box(0, .9, 0, 1.0, .6, .1, (30, 30, 36)); m.box(0, .9, .06, .9, .5, .02, (110, 170, 230), fl=2 | 4); m.box(0, .4, 0, 1.2, .8, .5, (140, 95, 55))
def o_window(m, r, o, night): window(m, o.get("w", 1.4), o.get("h", 1.2), night, True, o.get("y", 1.6), 0, 0)
def o_door(m, r, o, night): m.box(0, 1.05, 0, 1.0, 2.1, .08, col(o.get("c"), (110, 75, 45))); m.ball((.35, 1.0, .07), .05, (240, 200, 80), 5, 3)
def o_blackboard(m, r, o, night): m.box(0, 1.6, 0, 3.4, 1.4, .08, (60, 70, 60)); m.box(0, 1.6, .05, 3.2, 1.25, .03, (36, 70, 52), fl=4); m.box(0, .86, .08, 3.4, .06, .14, (150, 100, 60), fl=4)
def o_desk(m, r, o, night): o_table(m, r, dict(w=1.1, d=.6, h=.7, c=(200, 160, 100)), night); m.push(0, 0, .65); o_chair(m, r, dict(c=(60, 100, 170)), night); m.pop()
def o_crate(m, r, o, night): s = o.get("s", .6); m.box(0, s / 2, 0, s, s, s, col(o.get("c"), (170, 125, 70)))
def o_sign(m, r, o, night): m.frus((0, 0, 0), (0, 2.4, 0), .05, .05, (80, 80, 90), 5); m.box(0, 2.3, 0, 1.0, .6, .08, col(o.get("c"), (41, 98, 198))); m.box(0, 2.3, .06, .8, .4, .02, (255, 255, 255), fl=4)
def o_fence(m, r, o, night):
    L = o.get("l", 6); n = max(2, int(L / 1.0)); c = col(o.get("c"), (150, 105, 65))
    for k in range(n + 1): m.box(-L / 2 + k * L / n, .5, 0, .09, 1.0, .09, c)
    for y in (.35, .75): m.box(0, y, 0, L, .07, .05, shade(c, .85))

def o_stall(m, r, o, night):
    """বাজারের ছাউনি-দোকান: খুঁটি, ডোরাকাটা ত্রিপল, কাউন্টার, ফল-সবজি"""
    w = o.get("w", 3.2); a = col(o.get("c"), r.choice(PALETTE)); goods = [(250, 80, 60), (250, 210, 60), (120, 190, 70), (250, 140, 40), (150, 70, 160)]
    for sx in (-1, 1):
        for sz in (-1, 1): m.frus((sx * w / 2, 0, sz * 1.1), (sx * w / 2, 2.4 if sz < 0 else 2.0, sz * 1.1), .05, .05, (120, 85, 55), 5)
    n = 6
    for k in range(n):
        x0, x1 = -w / 2 + w * k / n, -w / 2 + w * (k + 1) / n; m.flat([(x0, 2.4, -1.1), (x1, 2.4, -1.1), (x1, 2.0, 1.1), (x0, 2.0, 1.1)], a if k % 2 == 0 else (250, 248, 240))
    m.box(0, .5, .55, w - .3, .1, .8, (150, 100, 60)); m.box(0, .25, .55, w - .5, .5, .7, (120, 85, 55))
    for k in range(int(w * 2.2)):
        x = -w / 2 + .4 + k * (w - .8) / max(1, int(w * 2.2) - 1); m.ball((x, .66, .55 + .15 * ((k % 2) - .5)), .13, goods[k % 5], 6, 4)

def o_mosque(m, r, o, night):
    c = col(o.get("c"), (235, 238, 230)); m.box(0, 2, 0, 7, 4, 6, c); m.ball((0, 4, 0), 2.4, (60, 150, 110), 10, 5, v0=0, v1=.5)
    for sx in (-3.9, 3.9): m.frus((sx, 0, 2.3), (sx, 7.0, 2.3), .45, .3, shade(c, .95), 8); m.ball((sx, 7.3, 2.3), .45, (60, 150, 110), 8, 4, v1=.6)
    m.anchor((0, 2, 3)); m.box(0, 1.2, 3.02, 1.4, 2.4, .08, (70, 110, 90), fl=4); m.anchor(None)

def o_car(m, r, o, night):
    c = col(o.get("c"), r.choice(PALETTE)); m.box(0, .62, 0, 4.0, .7, 1.8, c); m.box(-.2, 1.22, 0, 2.2, .6, 1.6, shade(c, .9), top=shade(c, 1.1))
    m.box(-.2, 1.24, 0, 2.25, .45, 1.62, (110, 160, 200), fl=4)
    for sx in (-1.25, 1.25):
        for sz in (-.9, .9): m.frus((sx, .36, sz - .1 * np.sign(sz)), (sx, .36, sz + .1 * np.sign(sz)), .36, .36, (35, 35, 40), 8)
    for sz in (-.6, .6): m.box(2.0, .7, sz, .05, .18, .3, (255, 245, 190), fl=2)

def o_bus(m, r, o, night):
    c = col(o.get("c"), (230, 170, 40)); m.box(0, 1.5, 0, 8.0, 2.4, 2.5, c); m.box(0, 1.9, 0, 7.8, .8, 2.52, (110, 160, 200), fl=4)
    for sx in (-2.6, 2.6):
        for sz in (-1.25, 1.25): m.frus((sx, .45, sz - .15 * np.sign(sz)), (sx, .45, sz + .15 * np.sign(sz)), .5, .5, (35, 35, 40), 8)

def o_rickshaw(m, r, o, night):
    """সাইকেল-রিকশা (সামনে +x): রঙিন হুড, সিট, তিন চাকা, চালক"""
    hood = col(o.get("c"), r.choice([(214, 48, 49), (41, 98, 198), (250, 170, 30), (46, 160, 90), (240, 110, 150)]))
    m.box(-.35, .55, 0, 1.2, .1, .95, (60, 60, 70)); m.box(-.4, .8, 0, .9, .3, .8, (200, 60, 70)); m.box(-.72, 1.15, 0, .15, .55, .8, (200, 60, 70))
    for k in range(6):
        a0, a1 = math.radians(k * 30), math.radians((k + 1) * 30); y0, y1 = 1.05 + .85 * math.sin(a0), 1.05 + .85 * math.sin(a1); z0, z1 = .55 * math.cos(a0), .55 * math.cos(a1)
        for xx in (-1.0, -0.05): pass
        m.flat([(-1.0, y0, z0), (.2, y0, z0), (.2, y1, z1), (-1.0, y1, z1)], hood if k % 2 == 0 else shade(hood, .85))
    for sz in (-.62, .62): m.frus((-.5, .4, sz - .03), (-.5, .4, sz + .03), .4, .4, (40, 40, 45), 8)
    m.frus((1.2, .38, -.03), (1.2, .38, .03), .38, .38, (40, 40, 45), 8); m.frus((.2, .6, 0), (1.2, .9, 0), .04, .04, (60, 60, 70), 5); m.frus((.2, .5, 0), (-.4, .5, 0), .04, .04, (60, 60, 70), 5)
    m.box(.7, 1.0, 0, .35, .08, .35, (40, 40, 45)); m.frus((1.2, .9, -.35), (1.2, .9, .35), .03, .03, (60, 60, 70), 5)
    if o.get("driver", True):     # চালক
        d = T.design_from_look("man, red shirt, brown lungi", "male", "drv", 5)
        m.push(.7, .95, 0, 90, .5); build_character(m, d, {"emotion": "neutral", "ph": 1.0}, dict(bob=0, tilt=0, head=0, hop=0, legL=60, legR=-20, armL=25, foreL=-20, armR=25, foreR=-20, eyes="open", brow="flat", mouth="smile", look=0), 0.0, sit=True); m.pop()

def o_boat(m, r, o, night):
    top = [(-1.7, .5, 0), (-1.1, .5, .55), (1.1, .5, .55), (2.0, .7, 0), (1.1, .5, -.55), (-1.1, .5, -.55)]
    bot = [(-1.2, 0, 0), (-.8, 0, .3), (.8, 0, .3), (1.3, .08, 0), (.8, 0, -.3), (-.8, 0, -.3)]
    T_, B_ = np.array(top), np.array(bot); c = col(o.get("c"), (150, 90, 50))
    m.add(np.stack([T_, np.roll(T_, -1, 0), np.roll(B_, -1, 0), B_], 1), c, 0, (0, .25, 0)); m.add(T_[None], shade(c, .6), 0, (0, .25, 0))
    for k in range(6):
        a0, a1 = math.radians(k * 30), math.radians((k + 1) * 30); y0, y1 = .55 + .7 * math.sin(a0), .55 + .7 * math.sin(a1); z0, z1 = .5 * math.cos(a0), .5 * math.cos(a1)
        m.flat([(-.9, y0, z0), (.5, y0, z0), (.5, y1, z1), (-.9, y1, z1)], (190, 150, 80) if k % 2 == 0 else (170, 130, 70))
    m.frus((1.2, .5, 0), (1.2, 2.2, 0), .04, .03, (110, 80, 50), 5); m.flat([(1.2, 2.1, 0), (1.2, 1.5, 0), (1.9, 1.7, 0)], col(o.get("flag"), (214, 48, 49)))

def o_cylinder(m, r, o, night): m.frus((0, 0, 0), (0, o.get("h", 1), 0), o.get("r", .5), o.get("r", .5), col(o.get("c")), 8)
def o_cone(m, r, o, night): m.frus((0, 0, 0), (0, o.get("h", 1), 0), o.get("r", .5), 0.0, col(o.get("c")), 8)
def o_sphere(m, r, o, night): m.ball((0, o.get("r", .5) + o.get("y", 0), 0), o.get("r", .5), col(o.get("c")), 10, 6)
def o_box(m, r, o, night): m.box(0, o.get("y", 0) + o.get("h", 1) / 2, 0, o.get("w", 1), o.get("h", 1), o.get("d", 1), col(o.get("c")))
def o_road(m, r, o, night): m.rect_ground(-o.get("l", 20) / 2, -o.get("w", 5) / 2, o.get("l", 20) / 2, o.get("w", 5) / 2, col(o.get("c"), (70, 72, 80)), .01)
def o_grass(m, r, o, night): m.rect_ground(-o.get("l", 10) / 2, -o.get("w", 10) / 2, o.get("l", 10) / 2, o.get("w", 10) / 2, col(o.get("c"), (96, 175, 90)), .005)
def o_water(m, r, o, night): m.rect_ground(-o.get("l", 20) / 2, -o.get("w", 10) / 2, o.get("l", 20) / 2, o.get("w", 10) / 2, col(o.get("c"), (80, 160, 220)), .02, 4.0)
def o_flower(m, r, o, night):
    for k in range(6): x, z = r.uniform(-.5, .5), r.uniform(-.5, .5); m.frus((x, 0, z), (x, .3, z), .015, .015, (60, 140, 70), 4, False); m.ball((x, .33, z), .07, r.choice([(250, 90, 100), (255, 210, 60), (250, 250, 250), (240, 130, 180)]), 5, 3)

OBJ = {"building": o_building, "shop": o_shop, "house": o_house, "hut": o_hut, "tree": o_tree, "palm": o_palm, "bush": o_bush, "lamp": o_lamp, "bench": o_bench,
       "table": o_table, "chair": o_chair, "bed": o_bed, "shelf": o_shelf, "tv": o_tv, "window": o_window, "door": o_door, "blackboard": o_blackboard, "desk": o_desk,
       "crate": o_crate, "sign": o_sign, "fence": o_fence, "stall": o_stall, "mosque": o_mosque, "car": o_car, "bus": o_bus, "rickshaw": o_rickshaw, "boat": o_boat,
       "cylinder": o_cylinder, "cone": o_cone, "sphere": o_sphere, "box": o_box, "road": o_road, "grass": o_grass, "water": o_water, "flower": o_flower}

CATALOG = ("building{w,d,floors,c} shop{w,floors,kind:tea|grocery|pharmacy|tailor|sweets|fruit|electronics} house hut{w,d,c,roof} tree{h,c} palm bush lamp bench table{w,d,h,c} chair bed shelf tv "
           "window door blackboard desk crate{s} sign{c} fence{l} stall{w,c} mosque car{c} bus rickshaw{c,driver} boat{c,flag} cylinder{r,h,c} cone{r,h,c} sphere{r,y,c} box{w,h,d,y,c} "
           "road{l,w,c} grass{l,w,c} water{l,w,c} flower. Each object also takes x, z (metres, stage centre 0,0; -14..14), ry (degrees), s (scale), c (colour name or [r,g,b]).")

def place(m, r, o, night):
    f = OBJ.get(o.get("t"))
    if not f: return
    m.push(o.get("x", 0), o.get("y0", 0), o.get("z", 0), o.get("ry", 0), o.get("s", 1.0)); f(m, r, o, night); m.pop()

# ============================ দৃশ্যের ধরন (প্রিসেট দুনিয়া) ============================
def bg3d_kind(text):
    t = (text or "").lower()
    for k, ws in (("classroom", ("classroom", "school", "class room")), ("room", ("room", "kitchen", "indoors", "bedroom", "home interior", "house interior", "office", "hall")),
                  ("market", ("market", "bazaar", "stall", "haat")), ("river", ("river", "boat", "ghat", "pond", "lake", "water")),
                  ("street", ("street", "road", "city", "town", "shop", "traffic", "building", "bus stop")), ("village", ("village", "hut", "field", "paddy", "rural", "farm")),
                  ("park", ("park", "garden", "playground")), ("forest", ("forest", "jungle", "woods", "sundarban")), ("desert", ("desert", "sand", "dune"))):
        if any(w in t for w in ws): return k
    return None

def time_of(text):
    t = (text or "").lower()
    if any(w in t for w in ("night", "midnight", "moon", "dark")): return "night"
    if any(w in t for w in ("evening", "sunset", "dusk", "golden hour")): return "dusk"
    return "day"

SKY = {"day": ((110, 175, 240), (225, 238, 250)), "dusk": ((90, 100, 190), (255, 190, 140)), "night": ((10, 14, 42), (50, 52, 110))}
HAZE = {"day": (215, 232, 248), "dusk": (250, 195, 155), "night": (30, 34, 72)}
GROUND = {"street": (150, 150, 150), "market": (160, 150, 135), "village": (110, 170, 90), "river": (110, 170, 95), "room": (186, 130, 82), "classroom": (200, 175, 130),
          "park": (100, 175, 90), "forest": (60, 130, 80), "desert": (232, 180, 110)}

def build_world(kind, time, seed, extra):
    r = random.Random(f"{kind}{time}{seed}"); m = Mesh(); night = time == "night"; movers, placed = [], []
    def put(o, _n=None):
        place(m, r, o, night); placed.append(o)
    def row(zf, ry, x0, x1, fn):
        x = x0
        while x < x1:
            w = r.uniform(3.8, 6.0); o = dict(t="shop" if fn == "shop" else "building", w=w, x=x + w / 2, z=zf, ry=ry)
            put(o, night); x += w + r.uniform(0, .15)
    if kind in ("street", "market"):
        m.rect_ground(-45, -3.2, 45, 1.6, (192, 186, 176), .004, 5); m.rect_ground(-45, 1.6, 45, 1.85, (140, 136, 128), .006, 5)          # ফুটপাথ, কার্ব
        m.rect_ground(-45, 1.85, 45, 8.0, (68, 70, 78), .006, 5); m.rect_ground(-45, 8.0, 45, 9.4, (192, 186, 176), .004, 5)
        for x in np.arange(-44, 44, 2.6): m.decal([(x, .01, 4.85), (x + 1.2, .01, 4.85), (x + 1.2, .01, 4.99), (x, .01, 4.99)], (245, 240, 220))
        if kind == "street":
            row(-3.2, 0, -40, 40, "shop"); row(10.0, 180, -40, 40, "shop")
            for x in range(-31, 38, 13): put(dict(t="lamp", x=x, z=1.2), night)
            for x in range(-33, 34, 11):
                if r.random() < .8 and abs(x) > 9: put(dict(t="tree", x=x + r.uniform(-1, 1), z=1.1), night)
            put(dict(t="mosque", x=-22, z=-12), night)
        else:
            for x in np.arange(-34, 36, 4.2): put(dict(t="stall", x=x + r.uniform(-.2, .2), z=-2.3, ry=0, c=r.choice(PALETTE)), night)
            row(-9, 0, -40, 40, "shop")
            for x in range(-31, 36, 13): put(dict(t="lamp", x=x, z=1.3), night)
        movers = [dict(t="rickshaw", z=3.3, speed=1.6, dir=1, ph=r.uniform(0, 80), span=60, ry=0), dict(t="car", z=6.5, speed=3.2, dir=-1, ph=r.uniform(0, 80), span=70, ry=180, c=r.choice(PALETTE)),
                  dict(t="rickshaw", z=4.1, speed=1.1, dir=-1, ph=r.uniform(0, 80), span=50, ry=180),
                  dict(t="bus", z=6.9, speed=2.0, dir=1, ph=r.uniform(0, 80), span=150, ry=0)]
        for k, (zz, sp) in enumerate(((-2.3, .42), (-2.9, .5), (8.7, .45), (-2.6, .38))):
            movers.append(dict(t="walker", z=zz, speed=sp, dir=1 if k % 2 == 0 else -1, ph=r.uniform(0, 60), span=60, k=k))
        for x in (-30, -12, 11, 26):
            put(dict(t=r.choice(["car", "car", "rickshaw"]), x=x + r.uniform(-2, 2), z=7.3, ry=0 if r.random() < .5 else 180, driver=False), night)
    elif kind == "village":
        m.rect_ground(-45, -.9, 45, 3.6, (176, 140, 96), .006, 5); m.rect_ground(-3, -11, 3, -.9, (176, 140, 96), .006, 4)
        for k, x in enumerate(range(-30, 32, 9)):
            put(dict(t="hut", x=x + r.uniform(-2, 2), z=-7 - r.uniform(0, 3), ry=r.uniform(-10, 10)), night)
            if r.random() < .6: put(dict(t="hut", x=x + 4 + r.uniform(-1, 1), z=9 + r.uniform(0, 4), ry=180 + r.uniform(-10, 10)), night)
        for k in range(30): put(dict(t=r.choice(["palm", "tree", "tree", "bush"]), x=r.uniform(-34, 34), z=(-r.uniform(6, 18)) if r.random() < .8 else r.uniform(13, 19)), night)
        m.rect_ground(9, -9, 17, -3, (80, 160, 220), .02, 4)
        for k in range(8): put(dict(t="fence", x=-12 + k * 6, z=-4.5, l=5.5), night)
        movers = [dict(t="walker", z=2.9, speed=.4, dir=1, ph=r.uniform(0, 60), span=60, k=0), dict(t="walker", z=-0.4, speed=.35, dir=-1, ph=r.uniform(0, 60), span=60, k=3)]
    elif kind == "river":
        m.rect_ground(-45, -45, 45, -1.5, (70, 150, 215), .015, 6); m.rect_ground(-45, -1.5, 45, 12, (110, 175, 95), .004, 6); m.rect_ground(-45, -1.5, 45, -0.3, (176, 140, 96), .007, 6)
        for k in range(30): x, z = r.uniform(-40, 40), r.uniform(-30, -3); m.decal([(x, .03, z), (x + 1.6, .03, z), (x + 1.6, .03, z + .08), (x, .03, z + .08)], (225, 242, 255))
        for k in range(16): x = r.uniform(-38, 38); put(dict(t=r.choice(["palm", "tree"]), x=x if abs(x) > 8 else x + 14, z=r.uniform(.5, 6) if abs(x) > 8 else -r.uniform(30, 34)), night)
        for k in range(5): put(dict(t="hut", x=-30 + k * 14, z=-34 + r.uniform(-2, 2), ry=r.uniform(-12, 12), s=1.2), night)
        for x in np.arange(-8, 8, 1.0): m.box(x, .08, -.9, .95, .12, 1.2, (150, 105, 65))
        movers = [dict(t="walker", z=1.6, speed=.4, dir=1, ph=r.uniform(0, 60), span=60, k=1), dict(t="boat", z=-6, speed=.35, dir=1, ph=r.uniform(0, 50), span=50, ry=0, c=(150, 90, 50)), dict(t="boat", z=-12, speed=.22, dir=-1, ph=r.uniform(0, 50), span=60, ry=180, c=(100, 120, 170), flag=(250, 190, 30))]
    elif kind == "park":
        m.rect_ground(-45, -45, 45, 45, (100, 175, 90), .002, 8); m.rect_ground(-45, .8, 45, 3.4, (205, 190, 150), .006, 5)
        for k in range(22): put(dict(t="tree", x=r.uniform(-30, 30), z=-r.uniform(5, 18)), night)
        for x in (-7, 6): put(dict(t="bench", x=x, z=-1.2, ry=0), night)
        for x in (-22, -14, 9, 17, 25): put(dict(t="lamp", x=x, z=-0.2), night)
        movers = [dict(t="walker", z=2.1, speed=.4, dir=1, ph=r.uniform(0, 60), span=60, k=2), dict(t="walker", z=2.9, speed=.33, dir=-1, ph=r.uniform(0, 60), span=60, k=4)]
        for k in range(7): put(dict(t="flower", x=r.uniform(-12, 12), z=r.uniform(-6, -2.5)), night); put(dict(t="bush", x=r.uniform(-14, 14), z=r.uniform(-10, -5)), night)
    elif kind == "forest":
        m.rect_ground(-45, -45, 45, 45, (62, 128, 78), .002, 8); m.rect_ground(-3, -45, 3, 45, (130, 105, 70), .006, 5)
        for k in range(60): x = r.uniform(-30, 30); x = x if abs(x) > 3 else x + 6; put(dict(t=r.choice(["tree", "tree", "palm", "bush"]), x=x, z=r.uniform(-30, 14), c=(40, 110, 60)), night)
    elif kind == "desert":
        m.rect_ground(-45, -45, 45, 45, (232, 180, 110), .002, 8)
        for k in range(10): x, z = r.uniform(-30, 30), r.uniform(-28, -6); m.ball((x, 0, z), r.uniform(3, 6), (226, 170, 100), 10, 4, sc=(1.5, .55, 1), v1=.5)
        for k in range(8): put(dict(t="cylinder", x=r.uniform(-14, 14), z=-r.uniform(4, 14), r=.22, h=r.uniform(1.2, 2.2), c=(80, 150, 90)), night)
    elif kind in ("room", "classroom"):
        fl = (186, 130, 82) if kind == "room" else (200, 175, 130)
        m.rect_ground(-5, -4, 5, 8, fl, .003, 2.5)
        for x in np.arange(-5, 5, .7): m.decal([(x, .006, -4), (x + .03, .006, -4), (x + .03, .006, 8), (x, .006, 8)], shade(fl, .85))
        wall = (235, 214, 170) if kind == "room" else (225, 232, 220)
        m.box(0, 1.8, -4.1, 10.4, 3.6, .2, wall); m.box(-5.1, 1.8, 2, .2, 3.6, 12.4, shade(wall, .93)); m.box(5.1, 1.8, 2, .2, 3.6, 12.4, shade(wall, .93)); m.box(0, .08, -3.95, 10, .16, .1, shade(wall, .7), fl=4)
        if kind == "room":
            put(dict(t="window", x=-1.8, z=-3.98, y=1.7, w=1.8, h=1.3), night); put(dict(t="window", x=2.5, z=-3.98, y=1.7, w=1.2, h=1.3), night)
            put(dict(t="bed", x=3.4, z=-2.8), night); put(dict(t="shelf", x=-4.6, z=-1, ry=90), night); put(dict(t="table", x=-3.2, z=-3.0), night)
            put(dict(t="chair", x=-3.2, z=-2.2, ry=180, c=(200, 90, 90)), night); put(dict(t="tv", x=-0.2, z=-3.7), night); put(dict(t="door", x=4.98, z=0.5, ry=-90), night)
            m.rect_ground(-1.8, -1.5, 1.8, 1.3, (190, 80, 90), .012, 1.5)
        else:
            put(dict(t="blackboard", x=0, z=-3.95), night); put(dict(t="window", x=-4.98, z=1, y=1.8, w=1.5, h=1.2, ry=90), night)
            for cc in range(3): put(dict(t="desk", x=-3 + cc * 3, z=-2.5, ry=0), night)
            put(dict(t="shelf", x=-4.6, z=0.5, ry=90), night)
    for o in extra: put(o, night)
    W = m.finalize(); W.lamps = m.lamps; W.movers = movers; W.kind, W.time = kind, time
    block = [o for o in placed if o.get("t") in ("tree", "palm", "lamp", "bench", "bush", "sign", "car", "rickshaw", "fence", "stall") and o.get("z", 0) > -2.6]
    W.clear_x = [x for x in range(-26, 27, 2) if all(abs(x - o.get("x", 0)) > 3.4 for o in block)] or [0]
    RAD = {"tree": .9, "palm": .5, "lamp": .3, "bench": 1.0, "bush": .7, "sign": .3, "car": 2.1, "rickshaw": 1.3, "fence": .5, "stall": 1.7, "hut": 2.4, "mosque": 3.5, "shop": 0, "building": 0}
    W.obs = [(o.get("x", 0), o.get("z", 0), RAD.get(o.get("t"), 0)) for o in placed if RAD.get(o.get("t"), 0) > 0 and o.get("z", 0) > -2.6]
    return W

# ============================ ৩ডি চরিত্র ============================
def hair_style_mesh(m, d, hr, hr_col, st):
    if st == "bald" or d.get("hat"): return
    m.ball((0, .3 * hr, -.06 * hr), hr * 1.1, d["hair"], 9, 5, sc=(1, .8, 1), v0=0, v1=.5, fl=4)
    m.ball((0, -.1 * hr, -.3 * hr), hr * .95, d["hair"], 8, 4, fl=4)
    if st == "long": m.box(0, -hr * .6, -hr * .7, hr * 2.0, hr * 1.7, hr * .55, d["hair"], fl=4)
    elif st == "bun": m.ball((0, hr * 1.18, -hr * .2), hr * .38, d["hair"], 7, 4, fl=4)
    elif st == "braids":
        for sx in (-1, 1): m.frus((sx * hr * 1.02, -hr * .2, -hr * .3), (sx * hr * 1.08, -hr * 1.6, -hr * .3), hr * .2, hr * .12, d["hair"], 5, fl=4)

def face_details(m, d, pose, hr, amp_t):
    """মাথার সামনে চোখ, ভুরু, মুখ, নাক (গোলকের গায়ে লাগানো সমতল আকার)"""
    ink = (35, 25, 32); front = lambda x, y, dz=.0: hr * (math.sqrt(max(1 - (x / hr) ** 2 - (y / hr) ** 2, .05))) + dz
    m.anchor((0, 0, hr * 1.02))
    def ell(cx, cy, rx, ry, c, dz, fl=6):
        m.anchor((0, 0, hr * 1.02 + dz * 5)); a = [2 * math.pi * k / 8 for k in range(8)]; m.flat([(cx + rx * math.cos(t), cy + ry * math.sin(t), front(cx + rx * math.cos(t), cy + ry * math.sin(t), dz)) for t in a], c, fl)
    def strip(pts, w, c, dz=.01):
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            dx, dy = x1 - x0, y1 - y0; L = math.hypot(dx, dy) or 1; nx, ny = -dy / L * w / 2, dx / L * w / 2
            q = [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]; m.anchor((0, 0, hr * 1.02 + dz * 5)); m.flat([(x, y, front(x, y, dz)) for x, y in q], c, 6)
    ex, ey, er = hr * .38, -hr * .02, hr * .15; eyes = pose["eyes"]
    for sx in (-1, 1):
        x = sx * ex
        if eyes in ("open", "wide", "angry"):
            rr = er * (1.3 if eyes == "wide" else 1.0); ell(x, ey, rr, rr * 1.2, (255, 255, 255), .012); ell(x + pose["look"] * rr * .3, ey, rr * .55, rr * .65, (25, 20, 30), .02)
        elif eyes == "happy": strip([(x - er, ey - .01), (x, ey + er * .8), (x + er, ey - .01)], hr * .05, ink, .02)
        else: strip([(x - er, ey), (x + er, ey)], hr * .05, ink, .02)
        by = ey + er * (1.95 if pose["brow"] in ("high", "sad_high") else 1.7 if pose["brow"] == "up" else 1.45); ang = 0
        if pose["brow"] == "angry": ang = -sx * er * .7
        elif pose["brow"] in ("sad", "sad_high"): ang = sx * er * .6
        strip([(x - er * 1.1, by - ang), (x + er * 1.1, by + ang)], hr * .07, d["hair"] if d["hair"] != (235, 235, 235) else (120, 120, 120), .018)
    m.ball((0, -hr * .05, hr * 1.0), hr * .11, shade(d["skin"], .88), 6, 3)
    my, mw, mo = -hr * .42, hr * .26, pose["mouth"]; dark = (110, 30, 40)
    if mo == "smile": strip([(-mw, my + hr * .05), (0, my - hr * .07), (mw, my + hr * .05)], hr * .06, ink, .02)
    elif mo == "frown": strip([(-mw * .8, my - hr * .03), (0, my + hr * .07), (mw * .8, my - hr * .03)], hr * .06, ink, .02)
    elif mo == "flat": strip([(-mw * .7, my), (mw * .7, my)], hr * .06, ink, .02)
    elif mo == "small": ell(0, my, mw * .45, hr * .1, dark, .02)
    elif mo == "wide": ell(0, my, mw * .8, hr * .16, dark, .02); ell(0, my + hr * .11, mw * .7, hr * .04, (255, 255, 255), .028)
    elif mo == "o": ell(0, my, hr * .12, hr * .15, dark, .02)
    elif mo == "big": ell(0, my - hr * .02, mw * 1.05, hr * .24, dark, .02); ell(0, my + hr * .17, mw * .95, hr * .06, (255, 255, 255), .03)
    elif mo == "wobble": strip([(-mw, my), (-mw * .5, my + hr * .05), (0, my - hr * .03), (mw * .5, my + hr * .05), (mw, my)], hr * .05, ink, .02)
    m.anchor(None)
    if d.get("glasses"):
        for sx in (-1, 1): strip([(sx * ex + er * 1.7 * math.cos(2 * math.pi * k / 8), ey + er * 1.7 * math.sin(2 * math.pi * k / 8)) for k in range(9)], hr * .04, (30, 30, 35), .03)
        strip([(-ex + er * 1.7, ey), (ex - er * 1.7, ey)], hr * .04, (30, 30, 35), .03)
    if d.get("beard"): m.ball((0, -hr * .38, hr * .08), hr * 1.04, d["beard_col"], 9, 4, sc=(1, 1, 1), v0=.52, v1=.92)
    if d.get("mustache"): m.ball((0, my + hr * .2, hr * .93), hr * .2, d["hair"], 6, 3, sc=(1.4, .4, .6))

def build_character(m, d, a, pose, t, sit=False):
    """m-এর বর্তমান ফ্রেমে (মাটিতে পায়ের মাঝখান, সামনে +z) একটি চরিত্র আঁকে"""
    age, build = d["age"], d["build"]; H = {"child": .64, "elder": .94, "adult": 1.0}[age]; hs = 1.18 if age == "child" else 1.0
    legh, torh, hr = .78 * (.85 if age == "child" else 1), .55, .22 * hs; tw, td = .46 * build, .26
    sk, shirt, pants = d["skin"], d["shirt"], (d["skin"] if d["dress"] else d["pants"]); ink = (50, 35, 40)
    bob, hop = pose["bob"] * .006, pose["hop"] * .012; amp = a.get("amp", 0.0); prev_cfl = m.cfl; m.cfl = 128
    m.push(0, hop, 0, 0, H); m.push(R=rot_z(pose["tilt"] * .6) @ rot_x(amp * 4))
    hipy = legh
    # পা
    for s_, w in ((-1, pose["legL"]), (1, pose["legR"])):
        w1 = w if not sit else 80; w2 = (w - abs(w) * .5) if not sit else -5
        hp = np.array([s_ * .12 * build, hipy, 0.0]); k = hp + np.array([0, -math.cos(math.radians(w1)), math.sin(math.radians(w1))]) * legh * .5
        an = k + np.array([0, -math.cos(math.radians(w2)), math.sin(math.radians(w2))]) * legh * .5
        m.frus(hp, k, .085, .07, pants, 6, False); m.ball(k, .075, pants, 5, 3); m.frus(k, an, .07, .06, pants, 6, False)
        m.box(an[0], an[1] + .03, an[2] + .06, .15, .07, .28, (60, 40, 40) if not d["dress"] else (170, 50, 70))
    m.push(0, bob, 0)
    ty = hipy + torh / 2
    m.box(0, ty, 0, tw, torh, td, shirt, top=shade(shirt, 1.1))
    if d["dress"]: m.frus((0, hipy + torh * .55, 0), (0, hipy - .2, 0), tw * .55, tw * .95, shirt, 8)
    if d["pattern"] == "stripe":
        for k in range(3): m.box(0, ty - .12 + k * .15, td / 2 + .004, tw * 1.01, .045, .01, shade(shirt, .7), fl=4)
    elif d["pattern"] == "dots":
        for k in range(6): m.ball(((k % 3 - 1) * tw * .28, ty - .1 + (k // 3) * .22, td / 2 + .01), .03, shade(shirt, 1.3), 4, 2)
    m.box(0, hipy + .02, 0, tw * 1.02, .07, td * 1.02, shade(pants if not d["dress"] else shirt, .8))
    shy = hipy + torh - .08
    for s_, (ua, fa) in ((-1, (pose["armL"], pose["foreL"])), (1, (pose["armR"], pose["foreR"]))):
        sp = np.array([s_ * (tw / 2 + .03), shy, 0.0]); u = unit([s_ * math.sin(math.radians(ua)), -math.cos(math.radians(ua)), 0]); L1, L2 = .3, .3
        el = sp + u * L1; b = math.radians(min(max(-fa, 0), 110)); f = unit(u * math.cos(b) + np.array([0, .4, 1]) * math.sin(b)); hd = el + f * L2
        m.ball(sp, .075, shirt, 6, 3); m.frus(sp, el, .062, .055, shirt, 6, False); m.frus(el, hd, .055, .045, sk, 6, False); m.ball(hd, .062, sk, 6, 3)
    m.frus((0, hipy + torh, 0), (0, hipy + torh + .09, 0), .07, .06, sk, 6, False)
    # মাথা
    m.push(0, hipy + torh + .06 + hr, 0.0, 0, 1.0, R=rot_z(pose["head"] * .7) @ rot_x(-amp * 3 + (4 if a.get("emotion") in ("sad", "tender") else 0)))
    m.ball((0, 0, 0), hr, sk, 10, 6, sc=(1, 1.06, .97))
    for sx in (-1, 1): m.ball((sx * hr * .97, 0, 0), hr * .2, shade(sk, .93), 5, 3)
    hair_style_mesh(m, d, hr, d["hair"], d["hair_style"])
    if d.get("hat"): m.ball((0, hr * .1, -.02 * hr), hr * 1.14, d["hat"], 9, 5, sc=(1, .85, 1), v0=0, v1=.55, fl=4); m.frus((0, hr * .36, 0), (0, hr * .4, 0), hr * 1.5, hr * 1.45, shade(d["hat"], .8), 8, fl=4)
    face_details(m, d, pose, hr, amp)
    ico = T.ICONS.get(a.get("emotion", "neutral"))
    if ico and (a.get("speaking") or a.get("emotion") in ("angry", "scared")):
        bx, by = hr * 1.25, hr * 1.25 + math.sin(t * 5) * .02
        if ico == "sweat": m.ball((bx, by - .06, .1), .05, (120, 190, 255), 5, 3); m.frus((bx, by - .02, .1), (bx, by + .1, .1), .05, 0.0, (120, 190, 255), 5, False)
        elif ico == "anger":
            for k in range(2): m.box(bx, by, .1, .22, .045, .03, (230, 40, 40), fl=2); m.push(bx, by, .1, 0, 1.0, R=rot_z(90)); m.box(0, 0, 0, .22, .045, .03, (230, 40, 40), fl=2); m.pop(); break
        elif ico == "exclaim": m.box(bx, by + .06, .1, .06, .18, .04, (255, 210, 40), fl=2); m.ball((bx, by - .09, .1), .035, (255, 210, 40), 5, 3)
        elif ico == "heart": m.ball((bx - .04, by + .03, .1), .045, (240, 70, 110), 6, 3); m.ball((bx + .04, by + .03, .1), .045, (240, 70, 110), 6, 3); m.frus((bx, by - .09, .1), (bx, by + .02, .1), 0.0, .08, (240, 70, 110), 5, False)
        else: m.flat([(bx - .12, by, .1), (bx, by + .12, .1), (bx + .12, by, .1), (bx, by - .12, .1)], (255, 220, 60), 2); m.flat([(bx - .05, by, .1), (bx, by + .05, .1), (bx + .05, by, .1), (bx, by - .05, .1)], (255, 240, 150), 2)
    m.pop(); m.pop(); m.pop(); m.pop(); m.cfl = prev_cfl

# ============================ রেন্ডারার (সফটওয়্যার রাস্টারাইজার) ============================
def cam_basis(pos, target):
    fwd = unit(np.asarray(target, float) - pos); right = unit(np.cross(fwd, [0, 1, 0])); up = np.cross(right, fwd); return np.stack([right, up, fwd]), fwd

def backdrop(cam_pos, fwd, Rm, kind, time, t):
    hy = CH / 2 + FOCAL * math.tan(math.asin(max(-.99, min(.99, fwd[1])))); hy = min(max(hy, -400), CH + 400)
    top, hor = SKY[time]; gc = GROUND[kind]; haze = HAZE[time]
    if kind in ("room", "classroom"): top = hor = (235, 222, 195) if kind == "room" else (225, 232, 220); gc = GROUND[kind]
    ys = np.arange(CH, dtype=np.float32)[:, None]; f = np.clip((hy - ys) / max(hy, 1), 0, 1) ** 0.8
    sky = np.array(top, np.float32) * f[..., None] + np.array(hor, np.float32) * (1 - f[..., None])
    g = np.clip((ys - hy) / (CH * .45), 0, 1); gnd = np.array(haze, np.float32) * (1 - g[..., None]) + np.array(gc, np.float32) * g[..., None]
    img = np.where((ys < hy)[..., None], sky, gnd) * np.ones((1, CW, 1), np.float32)
    img = img.astype(np.uint8)[..., ::-1].copy()
    if kind not in ("room", "classroom"):
        yaw = math.atan2(fwd[0], -fwd[2]); cols = np.arange(0, CW, 8)
        for amp, fq, ph, shd in ((38, 3, 0, .86), (24, 7, 1.3, .78)) if kind in ("village", "river", "forest", "park", "desert") else ():
            ang = yaw + np.arctan((cols - CW / 2) / FOCAL); hh = amp * (1 + .6 * np.sin(fq * ang + ph) + .3 * np.sin(2.7 * fq * ang)) + 10
            base = mix(haze, GROUND[kind] if kind != "desert" else (240, 190, 120), .5 + .3 * shd); base = shade(base, shd if time != "night" else .35)
            pts = np.concatenate([np.stack([cols, hy - hh], 1), [[CW, hy + 4], [0, hy + 4]]]).astype(np.int32); cv2.fillPoly(img, [pts], base[::-1])
        def proj(dv):
            v = Rm @ unit(dv); return None if v[2] <= .05 else (CW / 2 + FOCAL * v[0] / v[2], CH / 2 - FOCAL * v[1] / v[2])
        rng = random.Random(7)
        if time == "night":
            for k in range(70):
                p = proj((rng.uniform(-1, 1), rng.uniform(.15, 1), rng.uniform(-1, 1)))
                if p: cv2.circle(img, (int(p[0]), int(p[1])), 1, (230, 240, 255), -1)
            p = proj((-.5, .55, -.7))
            if p: cv2.circle(img, (int(p[0]), int(p[1])), 46, (255, 245, 215)[::-1], -1, cv2.LINE_AA)
        else:
            p = proj((.35, .42 if time == "day" else .12, -.85))
            if p: cv2.circle(img, (int(p[0]), int(p[1])), 70, (255, 235, 160)[::-1], -1, cv2.LINE_AA); cv2.circle(img, (int(p[0]), int(p[1])), 44, (255, 214, 80)[::-1] if time == "day" else (255, 150, 70)[::-1], -1, cv2.LINE_AA)
            cc = (255, 255, 255) if time == "day" else (255, 215, 200)
            for k in range(7):
                p = proj((math.cos(k * 1.1 + 1), rng.uniform(.18, .42), math.sin(k * 1.1 + 1)))
                if p:
                    for dx, dy, rr in ((0, 0, 40), (45, -8, 48), (92, 0, 38), (46, 14, 40)): cv2.circle(img, (int(p[0] + dx), int(p[1] + dy)), rr, cc[::-1], -1, cv2.LINE_AA)
    return img

def project(P, pos, Rm):
    V = P.reshape(-1, 3); Vc = (V - pos) @ Rm.T; z = Vc[:, 2]; zs = np.where(z < NEAR, NEAR, z)
    sx = CW / 2 + FOCAL * Vc[:, 0] / zs; sy = CH / 2 - FOCAL * Vc[:, 1] / zs
    n = P.shape[0]; return sx.reshape(n, -1), sy.reshape(n, -1), z.reshape(n, -1)

def draw_polys(img, sx, sy, cols, ecols=None, edge=True):
    pts = np.round(np.stack([sx, sy], -1) * 16).astype(np.int32)
    for i in range(len(pts)):
        c = cols[i]; cv2.fillConvexPoly(img, pts[i], c, cv2.LINE_8, 4)
        if edge and ecols is not None: cv2.polylines(img, [pts[i]], True, ecols[i], 1, cv2.LINE_AA, 4)

def clip_near(Vc):
    out, k = [], len(Vc)
    for a in range(k):
        p, q = Vc[a], Vc[(a + 1) % k]; pin, qin = p[2] >= NEAR, q[2] >= NEAR
        if pin: out.append(p)
        if pin != qin: out.append(p + (q - p) * ((NEAR - p[2]) / (q[2] - p[2])))
    return out

INKC = (30, 22, 34)

def render_frame(st, dyn, cam_pos, target, kind, time, t):
    Rm, fwd = cam_basis(cam_pos, target); img = backdrop(cam_pos, fwd, Rm, kind, time, t); night = time == "night"
    amb = {"day": .58, "dusk": .52, "night": .5}[time]; tint = np.array({"day": (1, 1, 1), "dusk": (1.08, .92, .84), "night": (.74, .82, 1.15)}[time]); haze = np.array(HAZE[time], np.float32)
    L = unit({"day": (-.45, .8, .55), "dusk": (-.8, .35, .5), "night": (.3, .7, .6)}[time])
    A = cat(st, dyn)
    def shade_cols(C, zc, lit):
        c = C * lit[:, None] * tint; f = np.clip((zc - 10) / 60, 0, 1)[:, None] * .75
        return np.clip(c * (1 - f) + haze * f, 0, 255)
    # ---- মাটির দাগ (রাস্তা, ফুটপাথ, ঘাস...): আঁকার ক্রমে; ক্যামেরার পেছনে পড়া অংশ ছেঁটে ----
    gi = np.where((A.F & 8) > 0)[0]
    if len(gi):
        P = A.P[gi]; V = P.reshape(-1, 3); Vc = ((V - cam_pos) @ Rm.T).reshape(len(gi), KMAX, 3); zmin, zmax = Vc[..., 2].min(1), Vc[..., 2].max(1)
        zs = np.where(Vc[..., 2] < NEAR, NEAR, Vc[..., 2]); sx = CW / 2 + FOCAL * Vc[..., 0] / zs; sy = CH / 2 - FOCAL * Vc[..., 1] / zs
        full = zmin >= NEAR; part = (~full) & (zmax > NEAR); ok = (zmax > NEAR) & ((full & (sx.max(1) > -50) & (sx.min(1) < CW + 50) & (sy.max(1) > -50) & (sy.min(1) < CH + 50)) | part)
        zc = np.where(full, Vc[..., 2].mean(1), NEAR + 1); c = shade_cols(A.C[gi], zc, np.full(len(gi), .92 if not night else .6))
        for k in np.where(ok)[0]:
            if full[k]: pts = np.round(np.stack([sx[k], sy[k]], -1) * 16).astype(np.int32)
            else:
                q = np.array(clip_near(Vc[k]))
                if len(q) < 3: continue
                pts = np.round(np.stack([CW / 2 + FOCAL * q[:, 0] / q[:, 2], CH / 2 - FOCAL * q[:, 1] / q[:, 2]], -1) * 16).astype(np.int32)
            cv2.fillConvexPoly(img, pts, tuple(int(v) for v in c[k][::-1]), cv2.LINE_8, 4)
    # ---- ছায়া ----
    si = np.where((A.F & 16) > 0)[0]
    if len(si):
        sx, sy, z = project(A.P[si], cam_pos, Rm); mk = np.zeros((CH // 4, CW // 4), np.uint8)
        for k in range(len(si)):
            if z[k].min() > NEAR: cv2.fillConvexPoly(mk, np.round(np.stack([sx[k], sy[k]], -1) / 4 * 16).astype(np.int32), 255, cv2.LINE_8, 4)
        mk = cv2.resize(cv2.GaussianBlur(mk, (0, 0), 2), (CW, CH)).astype(np.float32)[..., None] / 255 * .38; img = (img * (1 - mk)).astype(np.uint8)
    # ---- সোজা তল: দূর থেকে কাছে (painter) ----
    ui = np.where((A.F & 24) == 0)[0]; idb = np.zeros((CH, CW), np.uint8)
    if len(ui):
        P, N, F, C, An = A.P[ui], A.N[ui], A.F[ui], A.C[ui], A.A[ui]
        two = (F & 1) > 0; nn = np.linalg.norm(N, axis=1) + 1e-9; Nn = N / nn[:, None]; fcing = (Nn * (cam_pos - P[:, 0])).sum(1)
        Nn = np.where((two & (fcing < 0))[:, None], -Nn, Nn); vis = (two | (fcing > 0)) & (nn > 1e-6)
        sx, sy, z = project(P, cam_pos, Rm); vis &= z.min(1) > NEAR; vis &= (sx.max(1) > 0) & (sx.min(1) < CW) & (sy.max(1) > 0) & (sy.min(1) < CH)
        idx = np.where(vis)[0]
        if len(idx):
            za = (An[idx] - cam_pos) @ Rm[2]; key = za - np.where((F[idx] & 4) > 0, .06, 0.0); order = idx[np.argsort(-key)]
            zc = z[order].mean(1); Fo = F[order]; emis = (Fo & 2) > 0; dn = np.clip((Nn[order] * L).sum(1), 0, 1)
            band = np.where(dn > .55, 1.0, np.where(dn > .18, .72, .5)); lit = np.where(emis, 1.0, amb + (1 - amb) * (band - .5) * 2)
            lit = np.where((Fo & 128) > 0, np.where(emis, 1.0, (.8 + .2 * (band - .5) * 2) * (1.0 if time != 'night' else .95)), lit)
            base = C[order]; cl = shade_cols(base, zc, lit); cl = np.where(emis[:, None], base, cl)
            ec = np.clip(cl * np.where((Fo & 64) > 0, .74, .45)[:, None], 0, 255); big = ((sx[order].max(1) - sx[order].min(1)) + (sy[order].max(1) - sy[order].min(1))) > 3
            cb = [tuple(int(v) for v in x[::-1]) for x in cl]; eb = [tuple(int(v) for v in x[::-1]) for x in ec]
            pts = np.round(np.stack([sx[order], sy[order]], -1) * 16).astype(np.int32); noedge = (Fo & 32) > 0; chf = ((Fo & 128) > 0).tolist()
            for i in range(len(order)):
                cv2.fillConvexPoly(img, pts[i], cb[i], cv2.LINE_8, 4); cv2.fillConvexPoly(idb, pts[i], 255 if chf[i] else 0, cv2.LINE_8, 4)
                if big[i] and not noedge[i]: cv2.polylines(img, [pts[i]], True, eb[i], 1, cv2.LINE_AA, 4)
            chm = (idb == 255).astype(np.uint8)
            if chm.any(): ring = cv2.dilate(chm, np.ones((5, 5), np.uint8)) - chm; img[ring > 0] = INKC[::-1]    # চরিত্রের বাইরের কালো রেখা
    # ---- রাতের বাতির আভা ----
    lamps = getattr(st, "lamps", [])
    if night and lamps:
        gl = np.zeros((CH // 4, CW // 4), np.float32)
        for p in lamps:
            v = Rm @ (np.array(p) - cam_pos)
            if v[2] > .5: cv2.circle(gl, (int((CW / 2 + FOCAL * v[0] / v[2]) / 4), int((CH / 2 - FOCAL * v[1] / v[2]) / 4)), max(2, int(160 / v[2] / 4)), 1.0, -1, cv2.LINE_AA)
        gl = cv2.resize(cv2.GaussianBlur(gl, (0, 0), 6), (CW, CH))[..., None] * 90; img = np.clip(img.astype(np.float32) + gl * np.array([60, 120, 160]) / 160, 0, 255).astype(np.uint8)
    return img

# ============================ স্টুডিও ============================
SLOTS3 = {1: [0.0], 2: [-.85, .85], 3: [-1.35, 0.0, 1.35]}
DIST = {1: 3.4, 2: 4.5, 3: 5.7}
ANGLES = ("wide", "medium", "close", "street", "high", "profile", "low")
AUTO = ["wide", "medium", "street", "close", "medium", "high", "profile", "medium", "low", "close", "street", "medium"]
OPEN = ("street", "market", "village", "river", "park", "forest", "desert")      # যেখানে মঞ্চ সরিয়ে অন্য পরিবেশ দেখানো যায়
OFFS = [0, 15, -15, 8, -8, 22, -22, 4]
# (দূরত্ব, ক্যামেরার উচ্চতা, কোণ°, লক্ষ্যের উচ্চতা): n = দৃশ্যে চরিত্র সংখ্যা
RIGS = {"wide": lambda n: (9.5 + n, 4.0, 24, 1.0), "medium": lambda n: (DIST[n], 1.5, 9, .95), "close": lambda n: (DIST[n] * {1: .66, 2: .82, 3: .92}[n], 1.55, 6, 1.3),
        "street": lambda n: (7.5 + n * .5, 1.8, 62, 1.1), "high": lambda n: (7.0 + n * .6, 6.0, 16, .9), "profile": lambda n: (5.0 + n * .5, 1.5, 76, 1.1),
        "low": lambda n: (DIST[n] * {1: .9, 2: .95, 3: 1.0}[n], .55, 11, 1.45)}
WALK_LOOKS = ["man, grey shirt, blue lungi", "woman, green saree, long hair", "boy, school uniform, bag", "man, white panjabi, cap", "woman, purple kameez, scarf",
              "old man, white beard, stick", "girl, red dress, ponytail"]

def ease(x): return T2.ease(x)

class Studio3D:
    def __init__(s, plan, seed):
        s.plan, s.seed = plan, seed; s.designs = {c["id"]: T.design_from_look(c.get("look", ""), c.get("voice", "male"), c["id"], c.get("design_seed", seed)) for c in plan["characters"]}
        s.home = {c["id"]: k for k, c in enumerate(plan["characters"])}; s.worlds = {}
        w = plan.get("world") or {}; s.base_kind = w.get("set") if w.get("set") in GROUND else "street"; s.base_time = w.get("time") if w.get("time") in SKY else "day"
        s.base_objs = w.get("objects") or []; s.kinds, s.times, s.angles = [], [], []; last, lt = s.base_kind, s.base_time
        s.walkers = {k: T.design_from_look(l, "male", f"w{k}", seed + k) for k, l in enumerate(WALK_LOOKS)}
        for i, sc in enumerate(plan["scenes"]):
            vis = sc.get("visual", ""); last = sc.get("set") if sc.get("set") in GROUND else (bg3d_kind(vis) or last)
            lt = sc.get("time") if sc.get("time") in SKY else (time_of(vis) if time_of(vis) != "day" or "day" in vis.lower() else lt)
            s.kinds.append(last); s.times.append(lt)
            ang = sc.get("angle") if sc.get("angle") in ANGLES else AUTO[i % len(AUTO)]
            if i == 0 and not sc.get("angle"): ang = "wide"
            elif not sc.get("angle") and sc.get("emotion") in ("shock", "panic", "fear", "sad", "tender") and ang in ("wide", "high"): ang = "close"
            if i and ang == s.angles[-1] and not sc.get("angle"): ang = AUTO[(i + 1) % len(AUTO)]
            s.angles.append(ang)
        s.stage, g, prev = [], -1, None                       # মঞ্চ কোথায় (রাস্তার কোন অংশ): জায়গা/সময় বদলালে বা নতুন ওয়াইড শটে সরে যায়
        for i in range(len(plan["scenes"])):
            key = (s.kinds[i], s.times[i])
            if key != prev or (i and (s.angles[i] == "wide" or i % 3 == 0)): g += 1
            prev = key
            s.stage.append(OFFS[g % len(OFFS)] if s.kinds[i] in OPEN else 0)

    def world(s, i):
        sc = s.plan["scenes"][i]; extra = list(s.base_objs) + list(sc.get("objects") or []); key = (s.kinds[i], s.times[i], json.dumps(extra, sort_keys=True, default=str))
        if key not in s.worlds: s.worlds[key] = build_world(s.kinds[i], s.times[i], s.seed, extra)
        return s.worlds[key]

    def stage_x(s, i):
        d = s.stage[i]
        if not d: return 0.0
        cx = getattr(s.world(i), "clear_x", [0]); return float(min(cx, key=lambda x: abs(x - d)))

    def camera(s, i, n, e, tl):
        """মঞ্চ-কেন্দ্রিক (০,০,০) ক্যামেরা; ঢালু শট-ধরন + সরানোর ধরন"""
        sc = s.plan["scenes"][i]; mv = sc.get("camera", "zoom_in"); D, h, th, ty = RIGS[s.angles[i]](n); sign = 1 if i % 2 == 0 else -1; th *= sign
        room = s.kinds[i] in ("room", "classroom")
        if room: D, th = min(D, 5.4), max(min(th, 30), -30) if abs(th) > 30 else th; h = min(h, 3.6)
        th += 1.5 * math.sin(tl * .9)
        if mv == "zoom_in": D *= 1.1 - .2 * e
        elif mv == "zoom_out": D *= .9 + .2 * e
        elif mv == "pan_left": th += -14 * e + 4
        elif mv == "pan_right": th += 14 * e - 4
        elif mv == "tilt_up": ty += -.3 + .7 * e; h += -.2 + .3 * e
        elif mv == "tilt_down": ty += .4 - .7 * e; h += .3 - .4 * e
        else: D *= 1 + .01 * math.sin(tl)
        obs = getattr(s.world(i), "obs", []); sx = s.stage_x(i); tgt = np.array([0.0, ty, 0.0])
        def place_cam(th_, D_):
            c = math.cos(math.radians(th_))
            if s.kinds[i] in ("street", "market") and c > .2: D_ = min(D_, 9.0 / c)       # উল্টো পাশের দোকানের ভেতরে ক্যামেরা ঢুকবে না
            if room and c > .2: D_ = min(D_, 6.2 / c)
            return np.array([D_ * math.sin(math.radians(th_)), h, D_ * c])
        def blocked(pos):                      # ক্যামেরার গায়ে বা ক্যামেরা-মঞ্চের মাঝখানে বাতি/গাছ/গাড়ি পড়লে
            for ox, oz, rad in obs:
                ox -= sx; dx, dz = pos[0], pos[2]; L2 = dx * dx + dz * dz + 1e-9; t = max(0.0, min(1.0, (ox * dx + oz * dz) / L2))
                if math.hypot(ox - t * dx, oz - t * dz) < rad + (.5 if 0 < t < 1 else 1.0): return True
            return False
        pos = place_cam(th, D)
        tries = [(th, D, h, ty)] + [(t2 * sign, d2, h2, ty2) for t2, d2, h2, ty2 in [(lambda r: (r[2], r[0], r[1], r[3]))(RIGS[a_](n)) for a_ in ("medium", "street")]]
        for th0, D0, h0, ty0 in tries:
            ok = False
            for sg, k in ((1, 1.0), (-1, 1.0), (1, .8), (-1, .8), (1, .62), (-1, .62), (1, 1.25), (-1, 1.25)):
                cand = place_cam(th0 * sg, D0 * k)
                if not blocked(cand): pos, tgt, ok = cand, np.array([0.0, ty0, 0.0]), True; pos[1] = h0; break
            if ok: break
        return pos, tgt

    def render(s, i, audio, pause, cap_png, out):
        plan, sc = s.plan, s.plan["scenes"][i]; ids, prev = T2.ids_for(plan, i), (T2.ids_for(plan, i - 1) if i else [])
        spk = sc.get("speaker"); emo = T2.EMO.get(sc.get("emotion"), "neutral"); env = T2.envelope(audio); d = len(env) / T.ANIM_FPS; total = d + pause + .2
        N = max(int(total * RFPS), 1); xs = SLOTS3[len(ids)]; world = s.world(i); rng = np.random.default_rng(s.seed + i); sx = s.stage_x(i)
        shake = .02 if sc.get("emotion") in ("shock", "panic") else 0.0
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{CW}x{CH}", "-r", str(RFPS), "-i", "-", "-i", audio,
               "-framerate", str(FPS), "-loop", "1", "-i", cap_png, "-filter_complex",
               f"[0:v]scale={OW}:{OH}:flags=lanczos,format=yuv420p[a];[2:v]format=rgba,fade=t=in:st=0.1:d=0.2:alpha=1[c];[a][c]overlay=eof_action=repeat,format=yuv420p[v]",
               "-map", "[v]", "-map", "1:a", "-af", "apad", "-t", f"{total:.2f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE); T0 = i * 7.3
        for k in range(N):
            tl = k / RFPS; tq = math.floor(tl * T.ANIM_FPS) / T.ANIM_FPS; e = ease(tl / max(total, 1e-6)); dyn = Mesh(); tt = T0 + tl
            cam_l, tgt_l = s.camera(i, len(ids), e, tl); off = np.array([sx, 0.0, 0.0])
            for mv in world.movers:      # চলন্ত রিকশা/গাড়ি/বাস/নৌকা/পথচারী
                x = ((mv["ph"] + mv["speed"] * tt * mv["dir"] * 3) % mv["span"]) - mv["span"] / 2
                if mv["t"] != "walker" and 1.0 < mv["z"] < cam_l[2] - .5 and abs(x - (cam_l[0] + sx)) < 8: continue      # ক্যামেরার সামনে দিয়ে বড় গাড়ি গেলে দৃশ্য ঢেকে যায়, তাই বাদ
                if mv["t"] == "walker":
                    sw = math.sin(tt * 6.0 + mv["k"]) * 26; a = dict(id="w", emotion="neutral", speaking=False, amp=0.0, ph=mv["k"], look=0, local_t=tt, walk=1.0)
                    pose = dict(bob=abs(math.sin(tt * 6.0 + mv["k"])) * 2, tilt=0, head=0, hop=0, legL=sw, legR=-sw, armL=5 + sw * .12, foreL=-6, armR=5 - sw * .12, foreR=-6,
                                eyes="open", brow="flat", mouth="flat", look=0)
                    dyn.shadow(x, mv["z"], .4); dyn.push(x, 0, mv["z"], 90 if mv["dir"] > 0 else -90); build_character(dyn, s.walkers[mv["k"] % len(s.walkers)], a, pose, tt); dyn.pop(); continue
                dyn.push(x, 0.0 + (.04 * math.sin(tt * 2) if mv["t"] == "boat" else 0), mv["z"], 0 if mv["dir"] > 0 else 180); dyn.shadow(0, 0, 1.2)
                OBJ[mv["t"]](dyn, random.Random(7), mv, s.times[i] == "night"); dyn.pop()
            cam_pos = cam_l + off
            for j, cid in enumerate(ids):
                x = xs[j]; entering = cid not in prev and tq < .5; walk = 0.0
                face = math.degrees(math.atan2(cam_l[0] - x, cam_l[2])); yaw = .85 * face + (-math.copysign(8, x) if x else 0.0)     # সবসময় ক্যামেরার দিকে মুখ
                if entering:
                    f = ease(tq / .5); side = -1 if xs[j] < 0 else 1; x = xs[j] + (1 - f) * side * 4.0; walk = 1.0 - f * .2; yaw = (1 - f) * (-side * 90) + f * yaw
                talking = cid == spk and tq < d - .25; amp = float(env[min(int(tq * T.ANIM_FPS), len(env) - 1)]) if talking else 0.0
                a = dict(id=cid, emotion=emo if (cid == spk or len(ids) == 1) else ("neutral" if emo in ("angry", "surprised") else emo), speaking=talking, amp=amp, ph=(s.home[cid] * 1.7) % 6.28,
                         look=(1 if xs[j] < xs[ids.index(spk)] else -1) if (spk in ids and cid != spk) else 0, local_t=tq, hop_on_start=(emo in ("surprised", "excited", "scared") and cid == spk), walk=walk,
                         gesture=(sc.get("gesture", "talk") if cid == spk else "listen"))
                pose = T.pose_for(a, T0 + tq); dd = s.designs[cid]
                dyn.shadow(sx + x, 0, .5 * {"child": .62, "elder": .95, "adult": 1.0}[dd["age"]] + .15); dyn.push(sx + x, 0, 0, yaw); build_character(dyn, dd, a, pose, tq); dyn.pop()
            tgt = tgt_l + off
            if shake and tl < .6: cam_pos = cam_pos + rng.uniform(-1, 1, 3) * shake * math.exp(-tl * 7)
            pr.stdin.write(render_frame(world, dyn.finalize(), cam_pos, tgt, world.kind, world.time, tt).tobytes())
        pr.stdin.close()
        if pr.wait() != 0: raise RuntimeError("৩ডি টুন ক্লিপ রেন্ডার ব্যর্থ")

# ============================ এজেন্টের লেখা দুনিয়ার যাচাই ============================
def validate_world(w):
    out = {"set": "street", "time": "day", "objects": []}
    if not isinstance(w, dict): return out
    out["set"] = w.get("set") if w.get("set") in GROUND else "street"; out["time"] = w.get("time") if w.get("time") in SKY else "day"
    for o in (w.get("objects") or [])[:40]:
        if not isinstance(o, dict) or o.get("t") not in OBJ: continue
        c = {"t": o["t"]}
        for k, lo, hi in (("x", -14, 14), ("z", -14, 14), ("ry", -360, 360), ("s", .3, 4), ("w", .3, 14), ("d", .3, 14), ("h", .1, 12), ("l", .5, 40), ("r", .05, 8), ("y", 0, 8), ("floors", 1, 5), ("fh", 2, 4.5), ("s", .3, 4)):
            try:
                if k in o: c[k] = min(max(float(o[k]), lo), hi)
            except (TypeError, ValueError): pass
        for k in ("c", "roof", "flag", "kind"):
            if k in o: c[k] = o[k]
        if "driver" in o: c["driver"] = bool(o["driver"])
        if "floors" in c: c["floors"] = int(c["floors"])
        out["objects"].append(c)
    return out
