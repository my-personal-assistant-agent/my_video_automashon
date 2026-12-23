"""টুডি কাট-আউট কার্টুন: চরিত্রের হাত-পা-মুখ নড়ে, মুখ কণ্ঠের জোরের সাথে মেলে (কোনো ছবি-মডেল লাগে না)"""
import math, subprocess
import numpy as np, cv2
import toon_art as T

CW, CH, OW, OH, FPS = 720, 1280, 1080, 1920, 30
EMO = {"neutral": "neutral", "calm": "neutral", "tender": "tender", "sad": "sad", "hopeful": "happy",
       "joy": "happy", "laugh": "funny", "excited": "excited", "fear": "scared", "panic": "scared",
       "shock": "surprised", "anger": "angry"}
SLOTS = {1: [(360, 2.0)], 2: [(190, 1.62), (530, 1.62)], 3: [(115, 1.22), (360, 1.22), (605, 1.22)]}
GROUND = 1060
MOVES = [((1.0, 1.09), (0, 0)), ((1.09, 1.0), (0, 0)), ((1.03, 1.06), (-30, 30)), ((1.0, 1.05), (30, -30))]

def ease(x):
    x = min(max(x, 0.0), 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * x)

def envelope(audio):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", audio, "-ac", "1", "-ar", "22050", "-f", "f32le", "-"],
                       capture_output=True, check=True)
    y = np.frombuffer(r.stdout, dtype="<f4")
    w = max(1, 22050 // T.ANIM_FPS)
    n = len(y) // w
    if n < 1:
        return np.zeros(1)
    e = np.sqrt((y[:n * w].reshape(n, w) ** 2).mean(1))
    return np.clip(e / ((np.percentile(e, 95) if n > 5 else e.max()) + 1e-6), 0, 1)

def ids_for(plan, i):
    chars = [c["id"] for c in plan["characters"]]
    sc = plan["scenes"][i]
    ids = [c for c in sc.get("shot", []) if c in chars]
    if sc.get("speaker") in chars and sc["speaker"] not in ids:
        ids.append(sc["speaker"])
    ids = sorted(dict.fromkeys(ids), key=chars.index)[:3]
    return ids or chars[:1]

def kinds_for(plan):
    out, last = [], None
    base = T.bg_kind(plan.get("style_bible", "")) or "day"
    for sc in plan["scenes"]:
        last = T.bg_kind(sc.get("visual", "")) or last or base
        out.append(last)
    return out

class Studio:
    def __init__(self, plan, seed):
        self.plan, self.seed = plan, seed
        self.kinds = kinds_for(plan)
        self.home = {c["id"]: k for k, c in enumerate(plan["characters"])}
        self.puppets = {c["id"]: T.Puppet(T.design_from_look(c.get("look", ""), c.get("voice", "male"), c["id"], seed))
                        for c in plan["characters"]}
        self.stage = T.Stage("cutout", self.puppets, seed, CW, CH)

    def render(self, i, audio, pause, cap_png, out):
        plan, sc = self.plan, self.plan["scenes"][i]
        ids, prev = ids_for(plan, i), (ids_for(plan, i - 1) if i else [])
        spk = sc.get("speaker")
        emo = EMO.get(sc.get("emotion"), "neutral")
        env = envelope(audio)
        d = len(env) / T.ANIM_FPS
        total = d + pause + 0.2
        N = max(int(total * FPS), 1)
        slots = SLOTS[len(ids)]
        (z0, z1), (p0, p1) = MOVES[i % 4]
        fx = next((slots[k][0] for k, c in enumerate(ids) if c == spk), CW / 2)
        rng = np.random.default_rng(self.seed + i)
        shake = 9.0 if sc.get("emotion") in ("shock", "panic") else 0.0
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{CW}x{CH}",
               "-r", str(FPS), "-i", "-", "-i", audio, "-framerate", str(FPS), "-loop", "1", "-i", cap_png,
               "-filter_complex",
               f"[0:v]scale={OW}:{OH}:flags=lanczos,format=yuv420p[a];[2:v]format=rgba,fade=t=in:st=0.1:d=0.2:alpha=1[c];"
               "[a][c]overlay=eof_action=repeat,format=yuv420p[v]",
               "-map", "[v]", "-map", "1:a", "-af", "apad", "-t", f"{total:.2f}", "-r", str(FPS),
               "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        last_q, comp = None, None
        for k in range(N):
            tl = k / FPS
            tq = math.floor(tl * T.ANIM_FPS) / T.ANIM_FPS
            e = ease(tl / max(total, 1e-6))
            if tq != last_q:
                acts = []
                for (x, scale), cid in zip(slots, ids):
                    entering = cid not in prev and tq < 0.5
                    xx, walk = x, 0.0
                    if entering:
                        f = ease(tq / 0.5)
                        xx = T._lerp(-200 if x < CW / 2 else CW + 200, x, f)
                        walk = 1.0 - f * 0.2
                    talking = cid == spk and tq < d - 0.25
                    amp = float(env[min(int(tq * T.ANIM_FPS), len(env) - 1)]) if talking else 0.0
                    acts.append(dict(id=cid, x=xx, y=GROUND, scale=scale, flip=x > CW / 2,
                                     emotion=emo if (cid == spk or len(ids) == 1) else
                                     ("neutral" if emo in ("angry", "surprised") else emo),
                                     speaking=talking, amp=amp, ph=(self.home[cid] * 1.7) % 6.28,
                                     look=(1 if x < fx else -1) if cid != spk else 0, local_t=tq,
                                     hop_on_start=(emo in ("surprised", "excited", "scared") and cid == spk), walk=walk))
                comp = self.stage.frame(self.kinds[i], acts, i * 7.3 + tq, pan=T._lerp(p0, p1, e))
                last_q = tq
            z = T._lerp(z0, z1, e)
            px = (CW / 2 - fx) * (z - 1) * 1.2
            shk = shake * math.exp(-tl * 7) if shake and tl < 0.6 else 0.0
            pr.stdin.write(T.cam_warp(comp, z, px, -(z - 1) * 50, shk, rng).tobytes())
        pr.stdin.close()
        if pr.wait() != 0:
            raise RuntimeError("টুন ক্লিপ রেন্ডার ব্যর্থ")
