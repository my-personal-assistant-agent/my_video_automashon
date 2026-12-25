"""দৃশ্য বদলের নরম 'হুশ' শব্দ + ঘরের হালকা পরিবেশ-শব্দ (room tone)।
কোড দিয়ে বানানো, তাই কপিরাইটের প্রশ্ন নেই। কাজ: ছবি বদলের মুহূর্তে হঠাৎ নীরবতা বা ক্লিক ঠেকানো।"""
import wave
import numpy as np

SR = 48000

def _lowpass_sweep(x, f0, f1):
    n = len(x)
    fc = np.linspace(f0, f1, n)
    a = 1 - np.exp(-2 * np.pi * fc / SR)
    y = np.empty(n)
    s = 0.0
    for i in range(n):
        s += a[i] * (x[i] - s)
        y[i] = s
    return y

def whoosh(rng, length=0.42):
    n = int(SR * length)
    noise = rng.normal(0, 1, n)
    y = _lowpass_sweep(noise, 500, 5500)
    y = y - _lowpass_sweep(noise, 80, 120)               # নিচের গুমগুম বাদ
    t = np.linspace(0, 1, n)
    env = np.sin(np.pi * t ** 0.8) ** 2                  # নরম উঠে নরম নামে
    y *= env
    return y / (np.abs(y).max() + 1e-9)

def make(dur, cuts, out, seed=1, whoosh_peak=0.11, room_amp=0.0022):
    """cuts = ছবি বদলের সময় (সেকেন্ড)। ফল: mono 48kHz wav"""
    rng = np.random.default_rng(seed)
    n = int(SR * (dur + 0.5))
    pink = _lowpass_sweep(rng.normal(0, 1, n), 1800, 1800)     # গোলাপি-ধাঁচের হালকা হিস
    y = pink / (np.abs(pink).max() + 1e-9) * room_amp * 3
    for t in cuts:
        w = whoosh(rng)
        a = max(int((t - 0.2) * SR), 0)
        seg = w[: max(min(len(w), n - a), 0)]
        y[a:a + len(seg)] += seg * whoosh_peak
    y = np.clip(y, -1, 1)
    with wave.open(out, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR)
        f.writeframes((y * 32767).astype(np.int16).tobytes())
