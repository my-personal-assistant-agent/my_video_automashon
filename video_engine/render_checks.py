"""রেন্ডারের পর সহজ যাচাই (ffprobe): ফাইল, ভিডিও+অডিও, মাপ, দৈর্ঘ্য"""
import json, os, subprocess

def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                          "-of", "json", path], capture_output=True, text=True, timeout=120, check=True).stdout
    return json.loads(out)

def report(final, clip_qa, expected_seconds, out_path, size):
    issues = []
    try:
        info = probe(final)
        streams = {x.get("codec_type"): x for x in info.get("streams", [])}
        if "audio" not in streams:
            issues.append("অডিও নেই")
        video = streams.get("video")
        if not video:
            issues.append("ভিডিও নেই")
        elif (video.get("width"), video.get("height")) != tuple(size):
            issues.append(f"মাপ {video.get('width')}x{video.get('height')}, দরকার {size[0]}x{size[1]}")
        seconds = float(info["format"]["duration"])
        if expected_seconds and abs(seconds - expected_seconds) > max(2, expected_seconds * .1):
            issues.append(f"দৈর্ঘ্য {seconds:.1f}s, দরকার প্রায় {expected_seconds:.1f}s")
    except Exception as exc:
        issues.append(f"ভিডিও ফাইল পড়া যায়নি: {type(exc).__name__}")
    result = {"status": "fail" if issues else "pass", "issues": issues, "clips": clip_qa}
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1, default=str)
    return result
