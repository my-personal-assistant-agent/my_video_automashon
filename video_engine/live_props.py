"""নড়াচড়া করা SVG প্রপ। HF-এর assets/props/<নাম>.svg (না পেলে রেপোর assets/props/)।
উপরের স্তরের <g data-anim="sway grow" data-pivot="x,y" data-amp data-speed data-phase data-delay data-dur> আলাদা স্তর হয়ে নড়ে।
data-anim: sway (দোলা), bob (ওঠানামা), pulse (ফোলা-চুপসানো), spin (ঘোরা), grow (বড় হওয়া), fall (ঝরে পড়া), blink (জ্বলা-নেভা)"""
import os, copy
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.abspath(__file__))
NS = "http://www.w3.org/2000/svg"
ANIMS = ("sway", "bob", "pulse", "spin", "grow", "fall", "blink")

def find(name):
    name = os.path.basename(str(name or "").strip().lower())
    if not name:
        return None
    cached = os.path.join(BASE, ".hf_assets", "props", name + ".svg")
    try:
        from tools import hf_tools as store
        if store.enabled():
            if not os.path.exists(cached):
                os.makedirs(os.path.dirname(cached), exist_ok=True)
                store.get_file(f"assets/props/{name}.svg", cached)
            return cached
    except Exception:
        pass                                             # HF-এ SVG নেই: রেপো বা স্থির PNG
    local = os.path.join(BASE, "assets", "props", name + ".svg")
    return local if os.path.exists(local) else None

def layers(path):
    """→ {w, h, layers: [{svg, anim, px, py, amp, speed, phase, delay, dur}]} আঁকার ক্রমে"""
    ET.register_namespace("", NS)
    root = ET.parse(path).getroot()
    w, h = [float(v) for v in root.get("viewBox").split()][2:]
    shared = [c for c in root if c.tag in (f"{{{NS}}}defs", f"{{{NS}}}style")]
    out, still = [], []

    def add(nodes, meta):
        svg = ET.Element(f"{{{NS}}}svg", {"width": str(w), "height": str(h), "viewBox": root.get("viewBox")})
        svg.extend([copy.deepcopy(n) for n in shared + nodes])
        out.append({"svg": ET.tostring(svg, encoding="unicode"), **meta})

    def flush():
        if still:
            add(list(still), {"anim": [], "px": w / 2, "py": h})
            still.clear()

    for node in root:
        if node in shared:
            continue
        anim = [a for a in str(node.get("data-anim", "")).split() if a in ANIMS]
        if not anim:
            still.append(node)
            continue
        flush()
        px, py = [float(v) for v in str(node.get("data-pivot") or f"{w / 2},{h}").replace(",", " ").split()]
        meta = {"anim": anim, "px": px, "py": py}
        for key in ("amp", "speed", "phase", "delay", "dur"):
            if node.get("data-" + key) is not None:
                meta[key] = float(node.get("data-" + key))
        add([node], meta)
    flush()
    return {"w": w, "h": h, "layers": out}
