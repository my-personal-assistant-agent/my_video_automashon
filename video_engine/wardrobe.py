"""পোশাক বদল: চরিত্রের জোড়ার বিন্দু (data-pivot) ধরে ধড়, হাতা, পা ও লুঙ্গি/শাড়ি নতুন করে আঁকা।
outfit = তৈরি নাম (eid, school, home, casual, sari) অথবা "উপর[:#রং]+নিচ[:#রং]", যেমন "panjabi:#2f8a62+lungi"
উপর: shirt, tshirt, panjabi   নিচ: pant, pajama, lungi, sari।  NOVA/রোবটের পোশাক কখনো বদলায় না।"""
import os, re, hashlib
import xml.etree.ElementTree as ET

NS = "http://www.w3.org/2000/svg"
INK = "#2b1c18"
TOPS = {"shirt": "#4a90c2", "tshirt": "#e0665a", "panjabi": "#2f8a62"}
BOTTOMS = {"pant": "#34466e", "pajama": "#f4f1e8", "lungi": "#2f5f96", "sari": "#a8458f"}
PRESETS = {"eid": "panjabi:#2f8a62+pajama", "school": "shirt:#ffffff+pant:#2c3550",
           "home": "tshirt+lungi", "casual": "shirt+pant", "sari": "tshirt:#8e3a80+sari"}

def locked(stem, meta):
    return stem.startswith("nova") or meta.get("data-type") == "robot"

def choose(outfit):
    """→ (উপর, রং, নিচ, রং); অচেনা অংশ বাদ"""
    top = tc = low = lc = None
    text = str(outfit or "").strip().lower()
    for item in PRESETS.get(text, text).split("+"):
        name, _, color = item.strip().partition(":")
        color = color if re.fullmatch(r"#[0-9a-f]{6}", color) else None
        if name in TOPS:
            top, tc = name, color or TOPS[name]
        elif name in BOTTOMS:
            low, lc = name, color or BOTTOMS[name]
    return top, tc, low, lc

def _path(d, fill="none", stroke=INK, width=7):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'

def _limb(a, b, color, w):
    d = f"M{a[0]} {a[1]} L{b[0]} {b[1]}"
    return _path(d, stroke=INK, width=w + 14) + _path(d, stroke=color, width=w)

def _fill(node, body):
    """অংশের ভেতরের আঁকা বদলানো; id, pivot, z আগের মতো"""
    for child in list(node):
        node.remove(child)
    node.extend(ET.fromstring(f'<g xmlns="{NS}">{body}</g>'))

def _skin(parts, root):
    for n in parts.get("hand_r", []):
        if re.fullmatch(r"#[0-9a-fA-F]{6}", n.get("fill", "")):
            return n.get("fill")
    return root.get("data-skin", "#c88c64")

def _view(box, view, root, top, tc, low, lc):
    parts = {str(c.get("id"))[len(view) + 1:]: c for c in box if str(c.get("id", "")).startswith(view + "_")}
    xy = lambda n: [float(v) for v in parts[n].get("data-pivot").replace(",", " ").split()]
    skin, side, back = _skin(parts, root), view == "side", view == "back"
    cx, ty = xy("torso")
    hx, hy = xy("head")
    shoulders, hips = [xy("uarm_l")[0], xy("uarm_r")[0]], [xy("thigh_l")[0], xy("thigh_r")[0]]
    sy, knee, ankle = xy("uarm_r")[1], xy("shin_r")[1], xy("foot_r")[1]
    x0, x1 = (cx - 45, cx + 45) if side else (min(shoulders) + 7, max(shoulders) - 7)
    y = sy - 35
    if top:
        end = knee - 20 if top == "panjabi" else ty + 15
        flare = 14 if top == "panjabi" else -8
        body = f'<rect x="{hx - 24}" y="{hy - 20}" width="48" height="60" rx="14" fill="{skin}" stroke="{INK}" stroke-width="7"/>'
        body += _path(f"M{x0 + 10} {y} Q{cx} {y - 27} {x1 - 10} {y} Q{x1 + 12} {y + 20} {x1} {y + 75} L{x1 + flare} {end} "
                      f"H{x0 - flare} L{x0} {y + 75} Q{x0 - 12} {y + 20} {x0 + 10} {y}Z", tc)
        if not side and not back:
            if top == "shirt":
                body += _path(f"M{cx} {y} V{end - 14}", width=5)
                body += _path(f"M{cx - 36} {y - 14} L{cx} {y + 4} L{cx - 30} {y + 30}Z", tc, width=5)
                body += _path(f"M{cx + 36} {y - 14} L{cx} {y + 4} L{cx + 30} {y + 30}Z", tc, width=5)
                body += "".join(f'<circle cx="{cx + 12}" cy="{y + k}" r="5" fill="{INK}"/>' for k in (60, 110, 160))
            elif top == "panjabi":
                body += _path(f"M{cx - 26} {y - 14} Q{cx} {y + 8} {cx + 26} {y - 14}", stroke="#f0b834", width=9)
                body += _path(f"M{cx} {y} V{y + 130}", stroke="#f0b834", width=9)
            else:
                body += _path(f"M{cx - 30} {y - 14} Q{cx} {y + 30} {cx + 30} {y - 14}", skin, width=6)
        _fill(parts["torso"], body)
        for d in ("l", "r"):
            _fill(parts["uarm_" + d], _limb(xy("uarm_" + d), xy("farm_" + d), tc, 40))
            _fill(parts["farm_" + d], _limb(xy("farm_" + d), xy("hand_" + d), skin if top == "tshirt" else tc, 30))
    if low:
        for d in ("l", "r"):
            _fill(parts["thigh_" + d], _limb(xy("thigh_" + d), xy("shin_" + d), lc, 44))
            _fill(parts["shin_" + d], _limb(xy("shin_" + d), xy("foot_" + d), lc if low in ("pant", "pajama") else skin, 36))
        old = parts.get("skirt")
        if old is not None:
            box.remove(old)
        if low in ("lungi", "sari"):
            a, b = (cx - 50, cx + 50) if side else (min(hips) - 33, max(hips) + 33)
            y0, y1 = ty - 12, ankle + 15 if low == "sari" else ankle - 20
            body = _path(f"M{a} {y0} H{b} L{b + 14} {y1} Q{cx} {y1 + 14} {a - 14} {y1}Z", lc)
            if low == "lungi":
                k = a + 22
                while k < b:
                    body += _path(f"M{k} {y0 + 12} V{y1 - 6}", stroke="#ffffff66", width=5)
                    k += 28
                for k in (y0 + 70, y0 + 135, y0 + 200):
                    body += _path(f"M{a - 4} {k} H{b + 4}", stroke="#ffffff66", width=5)
            else:
                body += _path(f"M{a - 10} {y1 - 18} Q{cx} {y1 - 4} {b + 10} {y1 - 18}", stroke="#f0b834", width=12)
            z = -1 if top == "panjabi" else 1          # পাঞ্জাবির ঝুল লুঙ্গির ওপরে থাকবে
            node = ET.SubElement(box, f"{{{NS}}}g", {"id": f"{view}_skirt", "data-parent": f"{view}_torso",
                                                     "data-pivot": parts["torso"].get("data-pivot"), "data-z": str(z)})
            _fill(node, body)
            if low == "sari":
                pts = (f"M{x0 + 10} {y} L{x0 + 55} {y - 12} L{x1} {ty - 40} L{x1 - 45} {ty}Z" if view == "front"
                       else f"M{x1 - 10} {y} L{x1 - 55} {y - 12} L{x0} {ty - 40} L{x0 + 45} {ty}Z" if back
                       else f"M{cx - 20} {y} L{cx + 5} {y} L{cx + 35} {ty}L{cx + 5} {ty}Z")
                parts["torso"].extend(ET.fromstring(f'<g xmlns="{NS}">{_path(pts, lc)}</g>'))

def dress(source, outfit, folder):
    """নতুন পোশাকের SVG-এর পথ; বদল সম্ভব না হলে আসল ফাইল"""
    if not (source and outfit and os.path.isfile(source)):
        return source
    stem = os.path.splitext(os.path.basename(source))[0].lower()
    ET.register_namespace("", NS)
    tree = ET.parse(source)
    root = tree.getroot()
    top, tc, low, lc = choose(outfit)
    if locked(stem, root.attrib):
        print(f"{stem}-এর পোশাক বদলানো হয় না")
        return source
    if not (top or low):
        print(f"পোশাক '{outfit}' চেনা নেই, আগেরটাই থাকল")
        return source
    try:
        done = 0
        for box in root:
            view = str(box.get("id", ""))[5:]
            if str(box.get("id", "")).startswith("view_") and view in ("front", "back", "side"):
                _view(box, view, root, top, tc, low, lc)
                done += 1
        if not done:
            return source
    except (KeyError, AttributeError) as e:
        print(f"{stem}: রিগে অংশ কম, পোশাক বদলানো গেল না ({e})")
        return source
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{stem}__{hashlib.md5(ET.tostring(root)).hexdigest()[:6]}.svg")
    tree.write(path, encoding="utf-8")
    return path
