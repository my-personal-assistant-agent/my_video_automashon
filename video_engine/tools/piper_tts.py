"""শেষ ভরসার কণ্ঠ: Piper bn_BD (রানারের CPU-তেই চলে; কোনো key, কোটা বা বাইরের সার্ভিস লাগে না)।
মডেল: rhasspy/piper-voices bn_BD-google-medium, লাইসেন্স CC BY-SA 4.0 (OpenSLR 37): ব্যবহার করলে কৃতিত্ব দিতে হয়।
১৬টা কণ্ঠের কোনটা নারী/পুরুষ তা প্রথমবার স্বরের কম্পাঙ্ক মেপে বের করা হয়। PIPER_SPEAKER=সংখ্যা দিলে সেটাই।"""
import os, sys, json, subprocess, wave

E = os.environ.get
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(BASE, "vendor", "piper")          # GitHub cache-এ থাকে, বারবার নামাতে হয় না
MODEL = "bn_BD-google-medium"
SPEAKERS = 16
CREDIT = "কণ্ঠ: Piper bn_BD-google-medium (Rhasspy, OpenSLR 37), CC BY-SA 4.0"

def _run(args, **kw):
    r = subprocess.run([sys.executable, "-m", *args], capture_output=True, text=True, timeout=600, **kw)
    if r.returncode:
        raise RuntimeError(f"Piper: {(r.stderr or r.stdout)[-300:]}")

def ensure():
    model = os.path.join(FOLDER, MODEL + ".onnx")
    try:
        import piper  # noqa: F401
    except ImportError:
        _run(["pip", "install", "-q", "piper-tts"])
    if not (os.path.exists(model) and os.path.exists(model + ".json")):
        os.makedirs(FOLDER, exist_ok=True)
        _run(["piper.download_voices", MODEL, "--data-dir", FOLDER])
    return model

def say(text, speaker, out):
    _run(["piper", "-m", ensure(), "--speaker", str(speaker), "-f", out], input=text)

def pitch(path):
    """গলার মূল কম্পাঙ্ক (Hz), autocorrelation-এ; মাপা না গেলে ০"""
    import numpy as np
    with wave.open(path) as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float)
    size, found = int(rate * .04), []
    low, high = int(rate / 350), int(rate / 75)
    for i in range(0, len(x) - size, size):
        frame = x[i:i + size] - x[i:i + size].mean()
        if np.abs(frame).mean() < 500:
            continue
        ac = np.correlate(frame, frame, "full")[size - 1:]
        lag = low + int(np.argmax(ac[low:high]))
        if ac[lag] > .3 * ac[0]:
            found.append(rate / lag)
    return float(np.median(found)) if found else 0.0

def pick(pitches, kind):
    """pitches = {speaker: Hz}। নারী/শিশু: উঁচু স্বর, পুরুষ/বয়স্ক: নিচু স্বরের দলের মাঝেরটা"""
    voiced = sorted((hz, s) for s, hz in pitches.items() if hz)
    if not voiced:
        return 0
    group = [v for v in voiced if (v[0] >= 165) == (kind in ("female", "child"))] or voiced
    return group[len(group) // 2][1]

def speaker(kind):
    if E("PIPER_SPEAKER"):
        return int(E("PIPER_SPEAKER"))
    ensure()
    memo = os.path.join(FOLDER, "pitches.json")
    if os.path.exists(memo):
        with open(memo) as f:
            table = {int(k): v for k, v in json.load(f).items()}
    else:
        table, sample = {}, os.path.join(FOLDER, "sample.wav")
        for s in range(SPEAKERS):
            say("আমি আজ আপনাদের একটা মজার কথা বলব।", s, sample)
            table[s] = pitch(sample)
        with open(memo, "w") as f:
            json.dump(table, f)
    return pick(table, kind)

def synth(text, kind, path):
    """mp3 বানায় (path), সঙ্গে খালি শব্দ-সময়ের ফাইল"""
    wav = path + ".wav"
    say(text, speaker(kind), wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-ar", "48000", "-ac", "1", "-b:a", "192k", "-f", "mp3", path + ".part"], check=True)
    os.replace(path + ".part", path)
    os.remove(wav)
    with open(path + ".json", "w") as f:
        json.dump([], f)
