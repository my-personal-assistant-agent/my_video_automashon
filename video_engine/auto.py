"""ফন্ট, মিউজিক আর ইফেক্ট লেয়ার, সব নিজে থেকেই তৈরি হয়"""
import os, wave, random
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE = os.path.dirname(os.path.abspath(__file__))
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {"romantic": "galada/Galada-Regular.ttf", "sad": "galada/Galada-Regular.ttf",
         "motivational": "atma/Atma-Bold.ttf", "devotional": "tirobangla/TiroBangla-Regular.ttf",
         "story": "atma/Atma-SemiBold.ttf"}

def font_path(mood, fallback):
    path = os.path.join(BASE, "fonts", os.path.basename(FONTS.get(mood, FONTS["story"])))
    if not os.path.exists(path):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            r = requests.get(GF + FONTS.get(mood, FONTS["story"]), timeout=60)
            r.raise_for_status()
            with open(path + ".part", "wb") as f:
                f.write(r.content)
            ImageFont.truetype(path + ".part", 40)
            os.replace(path + ".part", path)
        except Exception as e:
            print("ফন্ট নামেনি, সিস্টেম ফন্ট ব্যবহার হবে:", e)
            return fallback
    return path

# mood -> (মূল নোটের MIDI, কর্ড ক্রম, প্রতি কর্ডের সেকেন্ড, প্লাকের ঘনত্ব)
MUSIC = {"romantic": (57, [(0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14)], 3.2, 4),
         "sad": (57, [(0, 3, 7), (8, 12, 15), (3, 7, 10), (10, 14, 17)], 4.0, 3),
         "motivational": (60, [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)], 2.0, 6),
         "devotional": (50, [(0, 7, 12), (5, 12, 17), (0, 7, 12), (7, 14, 19)], 5.0, 1),
         "story": (60, [(0, 4, 7), (5, 9, 12), (9, 12, 16), (7, 11, 14)], 2.8, 3),
         "thriller": (52, [(0, 3, 6), (1, 4, 8), (0, 3, 6), (-2, 1, 5)], 4.0, 1),
         "funny": (62, [(0, 4, 7), (5, 9, 12), (7, 11, 14), (0, 4, 7)], 1.6, 4)}

def make_music(mood, seconds, out, seed):
    """নিজস্ব সিন্থ মিউজিক, তাই অন্যের গান ব্যবহার করতে হয় না"""
    rng = random.Random(seed)
    sr = 44100
    root, chords, step, density = MUSIC[mood]
    root += rng.choice([-2, 0, 2, 3])
    n = int(sr * (seconds + 1))
    mix = np.zeros(n)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    def add(start, note, length, amp, attack, decay):
        a = int(start * sr)
        t = np.arange(min(int(length * sr), n - a)) / sr
        if len(t) == 0:
            return
        env = np.minimum(t / attack, 1) * np.exp(-t / decay) * np.minimum((t[-1] - t) / 0.2, 1)
        f = hz(note)
        mix[a:a + len(t)] += amp * env * (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t))
    for i in range(int(seconds / step) + 1):
        chord = chords[i % len(chords)]
        for iv in chord:
            add(i * step, root + iv, step + 0.6, 0.10, 1.2, 8)
        for k in range(density):
            add(i * step + k * step / density, root + 12 + rng.choice(chord), 1.6, 0.05, 0.03, 0.4)
    mix = np.convolve(mix, np.ones(10) / 10, mode="same")   # তীক্ষ্ণ উচ্চ স্বর কমানো
    mix = mix / (np.abs(mix).max() or 1) * 0.6
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())

def overlays(folder, seed):
    """ভাসমান আলোর কণা আর কমলা লাইট-লিক"""
    rng = random.Random(seed)
    dust = Image.new("RGBA", (1080, 1920))
    d = ImageDraw.Draw(dust)
    for _ in range(70):
        x, y, r = rng.randrange(1080), rng.randrange(1920), rng.randint(2, 6)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 240, 210, rng.randint(50, 150)))
    dust.filter(ImageFilter.GaussianBlur(2)).save(os.path.join(folder, "dust.png"))
    leak = Image.new("RGBA", (1080, 1920))
    ImageDraw.Draw(leak).ellipse((-500, -350, 750, 800), fill=(255, 140, 40, 170))
    leak.filter(ImageFilter.GaussianBlur(180)).save(os.path.join(folder, "leak.png"))
