"""শুধু কণ্ঠ পরীক্ষা: দুই ইঞ্জিনে একটা ছোট বাক্য, আর ব্যর্থ হলে আসল কারণ।  চালানো: python3 tts_check.py"""
import os, sys, tempfile
from tools import audio_tools as a
from tools.net import numbered, safe

def main():
    scene = {"narration_bn": "এটা কণ্ঠ পরীক্ষার একটা ছোট বাক্য।", "emotion": "neutral", "intensity": 0.7}
    keys = len(numbered("GEMINI_API_KEY"))
    print("Gemini key:", keys, "| মডেল:", os.environ.get("GEMINI_TTS_MODEL") or "gemini-3.8-flash-lite-tts",
          "| TTS_ENGINE:", os.environ.get("TTS_ENGINE") or "(auto)")
    good = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, fn in (("gemini", a._gemini), ("edge", a._edge)):
            if name == "gemini" and not keys:
                print("gemini: বাদ (key নেই)")
                continue
            path = os.path.join(tmp, name + ".mp3")
            try:
                fn(scene, {"narrator": "female"}, path)
                print(f"✅ {name}: চলছে, {a._audio_duration(path):.1f} সেকেন্ড")
                good += 1
            except Exception as e:
                print(f"❌ {name}: {type(e).__name__}: {safe(e)[:600]}")
    sys.exit(0 if good else 1)

if __name__ == "__main__":
    main()
