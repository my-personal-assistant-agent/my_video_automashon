"""প্রতিটি ভিডিওর ওপরে ডান কোণে লোগো। উৎস: HF dataset-এর logo/logo.png, না পেলে রেপোর logo/logo.png"""
import os, subprocess

BASE = os.path.dirname(os.path.abspath(__file__))
E = os.environ.get

def logo(folder):
    try:
        from tools import hf_tools as store
        if store.enabled():
            return store.get_file("logo/logo.png", os.path.join(folder, "logo.png"))
    except Exception as e:
        print("HF থেকে লোগো আনা যায়নি:", type(e).__name__)
    for p in (os.path.join(BASE, "logo", "logo.png"), os.path.join(BASE, "..", "logo", "logo.png")):
        if os.path.exists(p):
            return p

def stamp(video, folder):
    mark = logo(folder)
    if not mark:
        print("সতর্কতা: logo/logo.png পাওয়া যায়নি, লোগো ছাড়া ভিডিও")
        return
    info = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                    "-of", "csv=p=0", video], text=True)
    width = min(int(x) for x in info.strip().split(",")[:2])      # ছোট বাহু ধরে লোগোর মাপ
    size, gap = int(width * float(E("LOGO_SCALE") or .15)) // 2 * 2, int(width * .03)
    out = video + ".logo.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", mark, "-filter_complex",
                    f"[1:v]scale={size}:-1[l];[0:v][l]overlay=W-w-{gap}:{gap},format=yuv420p[v]", "-map", "[v]", "-map", "0:a?",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", "-movflags", "+faststart", out], check=True)
    os.replace(out, video)
