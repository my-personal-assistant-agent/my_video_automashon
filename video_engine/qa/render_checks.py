"""চূড়ান্ত MP4-র technical যাচাই (ffprobe/ffmpeg) ও qa_report.json"""
import os, json, re, subprocess

def _ff(path, *filters):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, *filters, "-f", "null", "-"], capture_output=True, text=True)
    return r.stderr

def check(path, expected=None, max_mb=46, size=(1080, 1920), fps=30):
    tech, issues = {}, []
    def need(key, ok, text):
        tech[key] = bool(ok)
        if not ok:
            issues.append(f"{key}: {text}")
    if not (os.path.exists(path) and os.path.getsize(path)):
        return {"file": False}, ["file: ভিডিও ফাইল নেই"]
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    need("video", v, "ভিডিও stream নেই")
    need("audio", a, "অডিও stream নেই")
    dur = float(info["format"]["duration"])
    if v:
        n, d = map(int, v["r_frame_rate"].split("/"))
        need("resolution", (v["width"], v["height"]) == size, f"{v['width']}x{v['height']}")
        need("fps", abs(n / d - fps) < .5, f"{n / d:.1f}")
        black = [float(x) for x in re.findall(r"black_duration:([\d.]+)", _ff(path, "-vf", "blackdetect=d=0.7:pix_th=0.04", "-an"))]
        need("no_black", not black, f"কালো অংশ {black[:3]} সেকেন্ড")
    if a:
        log = _ff(path, "-vn", "-af", "volumedetect,silencedetect=noise=-50dB:d=5")
        peak = re.search(r"max_volume: (-?[\d.]+) dB", log)
        need("not_clipping", peak and float(peak.group(1)) < -.1, "অডিও clipping")
        need("not_silent", "silence_start" not in log, "৫ সেকেন্ডের বেশি নীরবতা")
    if expected:
        need("duration", abs(dur - expected) <= 1.0, f"{dur:.1f}s, আশা {expected:.1f}s")
    need("size", os.path.getsize(path) <= max_mb * 1_000_000, "ফাইল বেশি বড়")
    return tech, issues

def report(path, clips_qa, expected=None, out=None, **kw):
    tech, issues = check(path, expected, **kw)
    animation = {}
    for i, q in enumerate(clips_qa):
        for k, val in (q or {}).items():
            if k == "issues":
                issues += [f"scene {i}: {x}" for x in val]
            elif val == "fail" or k not in animation:
                animation[k] = val
    data = {"video": os.path.basename(path), "status": "pass" if all(tech.values()) else "fail", "technical": tech,
            "animation": animation, "issues": issues, "retry_scenes": [i for i, q in enumerate(clips_qa) if (q or {}).get("retried")]}
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return data
