"""গতির মাপ: ক্যামেরা কোন দিকে সরল, কতটা দূরত্ব, কত গতিতে, কখন থামল, ট্রানজিশন কেমন।
শুধু numpy + ffmpeg (OpenCV লাগে না)। সব সংখ্যা 1080x1920 পর্দার পিক্সেল ও শতাংশে।"""
import os, subprocess
import numpy as np
from PIL import Image

import frame
W0, H0 = frame.size()
FPS, SW, SH = 15, 160, 288
KX, KY = W0 / SW, H0 / SH
WIN = np.outer(np.hanning(SH), np.hanning(SW)).astype(np.float32)
MIN_MOVE_PCT = 1.5          # এর চেয়ে কম সরলে চোখে ধরা পড়ে না (অভিজ্ঞতালব্ধ সীমা)

def read_frames(video):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-an", "-vf",
                          f"fps={FPS},scale={SW}:{SH}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (SW * SH)
    return np.frombuffer(raw[:n * SW * SH], np.uint8).reshape(n, SH, SW).astype(np.float32)

def _refine(arr, i):
    n = len(arr)
    l, c, r = arr[(i - 1) % n], arr[i], arr[(i + 1) % n]
    d = l - 2 * c + r
    return 0.0 if abs(d) < 1e-9 else 0.5 * (l - r) / d

def shift(a, b):
    """a থেকে b: ছবির বিষয়বস্তু কত পিক্সেল সরল (dx: ডানে +, dy: নিচে +) ও আত্মবিশ্বাস"""
    A = np.fft.rfft2((a - a.mean()) * WIN)
    B = np.fft.rfft2((b - b.mean()) * WIN)
    R = B * np.conj(A)
    R /= np.abs(R) + 1e-6
    r = np.fft.irfft2(R, s=a.shape)
    iy, ix = np.unravel_index(np.argmax(r), r.shape)
    dy, dx = iy + _refine(r[:, ix], iy), ix + _refine(r[iy, :], ix)
    if dy > SH / 2: dy -= SH
    if dx > SW / 2: dx -= SW
    return float(dx), float(dy), float(r[iy, ix])

def _zoom(img, s):
    """কেন্দ্র ধরে s গুণ বড় করা"""
    w, h = SW / s, SH / s
    x0, y0 = (SW - w) / 2, (SH - h) / 2
    return np.asarray(Image.fromarray(img).resize((SW, SH), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h)), np.float32)

def _est_forward(a, b, grid):
    """শূন্য-জুমই ডিফল্ট; জুম তখনই ধরা হয় যখন তার সাদৃশ্য স্পষ্টভাবে (৪%+) বেশি"""
    best = None
    for z in grid:
        dx, dy, conf = shift(_zoom(a, 1 + z) if z else a, b)
        if best is None or conf > best[3] * 1.01:
            best = (z, dx, dy, conf)
    return best

def estimate(a, b):
    """a→b: (zoom_ratio, dx_px, dy_px, confidence); zoom>0 = ক্যামেরা কাছে গেল"""
    grid = [0.0] + list(np.arange(0.00125, 0.0301, 0.00125))
    f = _est_forward(a, b, grid)
    g = _est_forward(b, a, grid)          # উল্টো দিক: b→a জুম-ইন মানে a→b জুম-আউট
    if g[3] > f[3] * 1.01 and g[0] > 0:
        return -g[0], -g[1], -g[2], g[3]
    return f[0], f[1], f[2], f[3]

def _scene_motion(F, i0, i1):
    start, end = i0 + 3, i1 - 1                       # দৃশ্য শুরু/শেষের ট্রানজিশন বাদ
    base = max(min(8, (end - start) // 2), 3)
    wins = []
    t = start
    while t + base <= end:
        z, dx, dy, conf = estimate(F[t], F[t + base])
        sec = base / FPS
        wins.append({"t": round((t + base / 2) / FPS, 2), "zoom_pct_s": 100 * z / sec, "dx_px_s": dx * KX / sec,
                     "dy_px_s": dy * KY / sec, "conf": conf})
        t += base
    return wins, base / FPS

def _direction(zoom_pct, dx, dy):
    parts = []
    if abs(zoom_pct) >= MIN_MOVE_PCT: parts.append("zoom_in" if zoom_pct > 0 else "zoom_out")
    if abs(dx) / W0 * 100 >= MIN_MOVE_PCT: parts.append("pan_left" if dx > 0 else "pan_right")   # বিষয়বস্তু ডানে গেলে ক্যামেরা বাঁয়ে
    if abs(dy) / H0 * 100 >= MIN_MOVE_PCT: parts.append("tilt_up" if dy > 0 else "tilt_down")     # বিষয়বস্তু নিচে গেলে ক্যামেরা ওপরে
    return "+".join(parts) or "static"

def _profile(speeds):
    if len(speeds) < 3: return "too_short_to_tell"
    k = max(len(speeds) // 3, 1)
    a, m, z = np.mean(speeds[:k]), np.mean(speeds[k:-k] or speeds[k:k + 1]), np.mean(speeds[-k:])
    peak = max(a, m, z) or 1e-9
    if peak < 1e-6: return "none"
    if m > 1.25 * max(a, z) and min(a, z) < 0.8 * m: return "ease_in_out"
    if z < 0.5 * peak and a >= 0.8 * peak: return "decelerating_or_stopping"
    if a < 0.5 * peak and z >= 0.8 * peak: return "accelerating"
    if np.std(speeds) / (np.mean(speeds) + 1e-9) > 0.6: return "irregular"
    return "constant"

def _transition(F, idx):
    """সীমারেখার আশপাশের উজ্জ্বলতা, ধারালোভাব ও ফ্রেম-পার্থক্য থেকে ট্রানজিশনের ধরন"""
    lo, hi = max(idx - 2, 1), min(idx + 9, len(F) - 1)
    lum = [float(F[k].mean()) for k in range(lo, hi + 1)]
    sharp = [float(np.abs(np.diff(F[k], 2, axis=0)).mean()) for k in range(lo, hi + 1)]
    diff = [float(np.abs(F[k] - F[k - 1]).mean()) for k in range(lo, hi + 1)]
    o = idx - lo
    early = slice(max(o - 1, 0), o + 3)
    settled = lum[-1]
    flash = max(lum[early]) - settled
    dip = settled - min(lum[early])
    blur = sharp[-1] / (min(sharp[early]) + 1e-6)
    cut = max(diff[max(o - 1, 0):o + 2])
    kind = "flash" if flash > 35 else "fade" if dip > 35 else "blur" if blur > 1.6 else "cut"
    settle = next((round((k - o) / FPS, 2) for k in range(o, len(lum)) if abs(lum[k] - settled) < 6 and sharp[k] > 0.8 * sharp[-1]), None)
    return {"measured": kind, "cut_size": round(cut, 1), "settles_after_s": settle,
            "brightness_swing": round(max(flash, dip), 1), "blur_ratio": round(blur, 2)}

def analyze(video, spans, plan_scenes):
    """spans: [(শুরু, শেষ)] সেকেন্ডে। রিটার্ন: (প্রতি দৃশ্যের রিপোর্ট, নিয়ম-ভাঙার তালিকা)"""
    F = read_frames(video)
    report, issues = [], []
    energy = np.array([0.0] + [float(np.abs(F[k] - F[k - 1]).mean()) for k in range(1, len(F))])
    for i, (a, b) in enumerate(spans):
        i0, i1 = int(round(a * FPS)), min(int(round(b * FPS)), len(F) - 1)
        plan = plan_scenes[i] if i < len(plan_scenes) else {}
        if i1 - i0 < 8:
            report.append({"scene": i, "note": "খুব ছোট দৃশ্য, মাপা যায়নি"})
            continue
        wins, sec = _scene_motion(F, i0, i1)
        good = [w for w in wins if w["conf"] > 0.08]
        cover = (b - a) / (len(good) * sec) if good else 1.0           # মাপা অংশ থেকে পুরো দৃশ্যে বাড়িয়ে ধরা
        zoom_total = sum(w["zoom_pct_s"] for w in good) * sec * cover   # মোট % (জুম-ইন +)
        dx = sum(w["dx_px_s"] for w in good) * sec * cover
        dy = sum(w["dy_px_s"] for w in good) * sec * cover
        measured = _direction(zoom_total, dx, dy)
        series = {"zoom": [abs(w["zoom_pct_s"]) for w in good], "pan": [abs(w["dx_px_s"]) / W0 * 100 for w in good],
                  "tilt": [abs(w["dy_px_s"]) / H0 * 100 for w in good]}
        main = "zoom" if "zoom" in measured else "pan" if "pan" in measured else "tilt" if "tilt" in measured else "zoom"
        speeds = series[main]
        peak = max(speeds) if speeds else 0
        rates = {k: round(float(np.mean(v)), 1) if v else 0.0 for k, v in series.items()}
        frozen = 0.0
        for s in reversed(speeds):
            if s < 0.15 * peak and peak > 0.4: frozen += sec
            else: break
        e = energy[i0 + 1:i1 + 1]
        per_s = [float(e[k:k + FPS].mean()) for k in range(0, len(e), FPS) if len(e[k:k + FPS]) >= FPS // 2]
        dead = longest = 0
        for v in per_s:
            dead = dead + 1 if v < 0.35 else 0
            longest = max(longest, dead)
        sc = {"scene": i, "from_s": round(a, 2), "to_s": round(b, 2), "duration_s": round(b - a, 2),
              "camera_measured": measured,
              "zoom_total_pct": round(zoom_total, 1),
              "content_shift_px": [round(dx), round(dy)],
              "camera_travel_pct_of_frame": {"horizontal": round(abs(dx) / W0 * 100, 1), "vertical": round(abs(dy) / H0 * 100, 1)},
              "zoom_rate_pct_per_s": rates["zoom"], "pan_speed_pct_of_width_per_s": rates["pan"],
              "tilt_speed_pct_of_height_per_s": rates["tilt"], "peak_speed_of_main_move_pct_per_s": round(peak, 1),
              "speed_profile": _profile(speeds), "frozen_tail_s": round(frozen, 1),
              "motion_energy_per_s": [round(v, 2) for v in per_s], "longest_dead_stretch_s": longest,
              "motion_confidence": round(float(np.mean([w["conf"] for w in wins])), 2)}
        if i > 0:
            sc["transition_in"] = dict(_transition(F, i0), intended=plan.get("transition"))
        report.append(sc)
        # ---- নিয়ম-ভাঙা: যন্ত্রে ধরা, কারণসহ ----
        want = plan.get("camera")
        if want and want != "static" and measured == "static":
            issues.append({"stage": "visual", "scene": i, "problem": f"পরিকল্পনায় {want} কিন্তু মাপা গেল প্রায় স্থির (মোট সরণ ১.৫%-এর নিচে, চোখে পড়ে না)",
                           "fix": "বড় নড়াচড়ার ক্যামেরা বা অন্য ধরন বাছো"})
        elif want and want != "static" and measured != "static" and not all(p in measured for p in want.split("+")):
            issues.append({"stage": "render", "scene": i, "problem": f"পরিকল্পনা {want}, মাপা গেল {measured}: দিক মেলেনি", "fix": "ক্যামেরা বদলাও"})
        if frozen >= 1.0:
            issues.append({"stage": "visual", "scene": i, "problem": f"নড়াচড়া শেষের {frozen:.1f}s আগেই থেমে গেছে (হঠাৎ থামা বাগের মতো লাগে)",
                           "fix": "দৃশ্য ছোট করো বা এমন ক্যামেরা নাও যা পুরো সময় চলে"})
        if longest >= 3 and measured == "static":
            issues.append({"stage": "visual", "scene": i, "problem": f"{longest}s ধরে ছবিতে কোনো পরিবর্তন নেই (মরা অংশ, দর্শক সরে যায়)",
                           "fix": "ক্যামেরা চালাও, ছবি আগে/পরে করো বা দৃশ্য ভাঙো"})
        if peak > (8 if main == "zoom" else 12):
            issues.append({"stage": "visual", "scene": i, "problem": f"{main} গতি খুব বেশি ({peak:.0f}% প্রতি সেকেন্ড), ঝাঁকুনির মতো", "fix": "গতি কমাও বা ছোট করো"})
        if i > 0:
            t = sc["transition_in"]
            if plan.get("transition") and t["measured"] != plan["transition"]:
                issues.append({"stage": "render", "scene": i, "problem": f"ট্রানজিশন পরিকল্পনা {plan['transition']}, মাপা {t['measured']}", "fix": "ট্রানজিশন মিলিয়ে নাও"})
    # প্রথম ২ সেকেন্ডের হুক-গতি
    first2 = float(energy[1:2 * FPS + 1].mean()) if len(energy) > 2 * FPS else 0.0
    report.insert(0, {"hook_motion_energy_first_2s": round(first2, 2)})
    if first2 < 0.35:
        issues.append({"stage": "visual", "scene": 0, "problem": "প্রথম ২ সেকেন্ডে প্রায় কিছুই নড়ছে না, হুক দুর্বল", "fix": "প্রথম দৃশ্যে শক্তিশালী ক্যামেরা বা ট্রানজিশন"})
    return report, issues

BASE = os.path.dirname(os.path.abspath(__file__))

def guide():
    """মালিকের human/motion_guide.md থাকলে সেটা, নইলে সাথের ডিফল্ট"""
    try:
        from tools import hf_tools as store
        if store.enabled():
            return store.get_text("human/motion_guide.md")
    except Exception:
        pass
    with open(os.path.join(BASE, "motion_guide.md"), encoding="utf-8") as f:
        return f.read()

def compact(report):
    """LLM-কে পাঠানোর জন্য ছোট করা: প্রতি-সেকেন্ডের শক্তির তালিকা বাদ"""
    return [{k: v for k, v in r.items() if k != "motion_energy_per_s"} for r in report]
