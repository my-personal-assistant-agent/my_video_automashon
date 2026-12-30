"""Asset Processing এজেন্ট (LangGraph StateGraph, ReAct নয়; ধাপের ক্রম স্থির)।

source → cut_background (rembg) → crop_resize (Pillow) → pose → segment (OpenCV) → rig → sprite_sheet → export → END
                                                          ↑________│ (কাটা খারাপ হলে রিগ এজেন্ট একবার শুধরে নেয়)

ফল: manifest (dict, job/processed/manifest.json) যা video_shuter.py মঞ্চে (Remotion) চালায়।
- রিগ এজেন্ট (pose → segment): ছবি-মডেল জোড়ার বিন্দু খোঁজে, তারপর মাথা, ধড়, দুই হাত (বাহু, কনুই-নিচ, তালু), দুই পা (উরু, হাঁটু-নিচ, পাতা) আলাদা
- শাড়ি/লুঙ্গিতে পা ঢাকা থাকলে নিচের অংশ এক টুকরো (skirt)। চোখ (পলক) ও মুখ (ঠোঁট) রিগে থাকে
- sprite sheet: TexturePacker-এর JSON Hash গড়ন, scene_graph.js সরাসরি পড়ে
"""
import os, json, hashlib
from typing import TypedDict
import numpy as np, cv2
from PIL import Image

E = os.environ.get
import frame
BG_W, BG_H = (round(v * 1.15) for v in frame.size())     # ফ্রেমের ১.১৫ গুণ: ক্যামেরা সরার জায়গা
MAX_H = {"character": 1000, "prop": 700}
SHEET_W = 4096
_session = None

# ---------------- টুল: ব্যাকগ্রাউন্ড মোছা, ছাঁটা ----------------
def _rembg(path_in, path_out):
    global _session
    from rembg import remove, new_session
    _session = _session or new_session(E("CUTOUT_MODEL") or "u2net")
    with Image.open(path_in) as im:
        remove(im.convert("RGB"), session=_session).save(path_out, "PNG")

def _grabcut(path_in, path_out):
    img = cv2.imread(path_in)
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    bg, fg = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(img, mask, (int(w * .04), int(h * .02), int(w * .92), int(h * .96)), bg, fg, 4, cv2.GC_INIT_WITH_RECT)
    a = np.where((mask == 1) | (mask == 3), 255, 0).astype(np.uint8)
    a = cv2.GaussianBlur(cv2.morphologyEx(a, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)), (0, 0), 1.2)
    Image.fromarray(np.dstack([img[..., ::-1], a])).save(path_out, "PNG")

def cut(path_in, path_out):
    """ব্যাকগ্রাউন্ড মুছে স্বচ্ছ PNG (rembg; না চললে OpenCV GrabCut)"""
    try:
        _rembg(path_in, path_out)
    except Exception as e:
        print("rembg চলেনি, GrabCut:", type(e).__name__)
        _grabcut(path_in, path_out)

def has_alpha(path):
    with Image.open(path) as im:
        if im.mode != "RGBA":
            return False
        a = np.asarray(im.getchannel("A"))
    return (a < 245).mean() > .04

def trim(path):
    with Image.open(path) as im:
        im = im.convert("RGBA")
        box = im.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
        if box:
            im.crop(box).save(path, "PNG")

def _name(*parts):
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:10]

def _stamp(path):
    """ফাইলের ভেতরের ছাপ: একই ছবি হলে একই নাম, তাই আবার চালালে ক্যাশ কাজে লাগে"""
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()

# ---------------- গ্রাফের নোড ----------------
class S(TypedDict, total=False):
    plan: dict; folder: str; items: list; manifest: dict

def source(s):
    """চরিত্র/ব্যাকগ্রাউন্ড/প্রপ জোগাড় (ভাণ্ডার → অনলাইন PNG → ছবি-মডেল)"""
    import assets
    plan = assets.prepare(s["plan"], os.path.join(os.path.dirname(s["folder"]), "assets"))
    items = []
    for cid, e in plan["cutout"]["chars"].items():
        for variant, p in {"main": e["path"], **e.get("variants", {})}.items():
            items.append({"kind": "character", "id": cid, "variant": variant, "path": p, "meta": e})
    for key, e in plan["cutout"]["props"].items():
        items.append({"kind": "prop", "id": key, "variant": "main", "path": e["path"], "meta": e})
    for key, e in plan["cutout"]["bgs"].items():
        items.append({"kind": "background", "id": key, "variant": "main", "path": e["path"], "meta": e})
    os.makedirs(s["folder"], exist_ok=True)
    return {"plan": plan, "items": items}

def puppets(s):
    """puppet চরিত্রের তিন দিক (main/side/back) সরাসরি রিগের আকারে যোগ; কাটা বা জোড়া খোঁজা লাগে না"""
    import puppet, svg_puppet
    items = []
    for it in s["items"]:
        m = it["meta"]
        if it["kind"] != "character" or not (m.get("puppet") or m.get("svg")):
            items.append(it)
            continue
        folder = os.path.dirname(m["path"])
        views = svg_puppet.build(m["svg"], folder) if m.get("svg") else puppet.build(m["look"], m["voice"], m["puppet"], folder)
        for view, art in views.items():
            items.append({"kind": "character", "id": it["id"], "variant": view, "path": art["preview"], "parts": art["parts"],
                          "joints_of": art["joints_of"], "size": art["size"], "skin": art["skin"], "ok": True, "puppet": True,
                          "rig_extra": {k: art[k] for k in ("kind", "points", "height_frac", "facing", "hidden", "anchors", "behaviors") if k in art},
                          "meta": {**m, "mouth": art["mouth"]},
                          "pose": {"eyes": art["eyes"], "eye_size": art["eye_size"], "mouth": art["mouth"], "skirt": art["skirt"], "source": "vision"}})
    return {"items": items}

def needs_cut(s):
    return "cut_background" if any(i["kind"] != "background" and not has_alpha(i["path"]) for i in s["items"]) else "crop_resize"

def cut_background(s):
    for it in s["items"]:
        if it["kind"] != "background" and not has_alpha(it["path"]):
            out = os.path.join(s["folder"], f"cut_{_name(_stamp(it['path']))}.png")
            if not os.path.exists(out):
                cut(it["path"], out)
            it["path"] = out
    return {"items": s["items"]}

def crop_resize(s):
    for it in s["items"]:
        out = os.path.join(s["folder"], f"fit_{_name(_stamp(it['path']), it['kind'])}.png")
        with Image.open(it["path"]) as src:
            if it["kind"] == "background":          # পুরো পর্দা ভরে কাটা; মাটির রেখাও একই হিসাবে সরানো
                w, h = src.size
                k = max(BG_W / w, BG_H / h)
                nw, nh = max(BG_W, round(w * k)), max(BG_H, round(h * k))
                x, y = (nw - BG_W) // 2, (nh - BG_H) // 2
                src.convert("RGB").resize((nw, nh), Image.LANCZOS).crop((x, y, x + BG_W, y + BG_H)).save(out)
                m = it["meta"]
                it["ground_y"] = min(max((m.get("ground_y", .84) * nh - y) / BG_H, .45), .97)
                it["person_height"] = m.get("person_height", .4) * nh / BG_H
                if m.get("scenery") is not None:    # SVG পরিবেশ ঠিক এই মাপেই আঁকা: মাটির রেখা বদলায় না
                    it["ground_y"], it["person_height"] = m["ground_y"], m["person_height"]
                elif frame.wide():                    # চওড়া ফ্রেমে উচ্চতা কম: মাটি ও চরিত্রের মাপ নির্দিষ্ট
                    it["ground_y"], it["person_height"] = min(max(it["ground_y"], .74), .84), .52
                it["person_height"] *= frame.character_scale()
            else:
                im = src.convert("RGBA")
                box = im.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
                im = im.crop(box) if box else im
                if im.height > MAX_H[it["kind"]] or im.width > 1000:
                    im.thumbnail((1000, MAX_H[it["kind"]]), Image.LANCZOS)
                im.save(out)
        it["path"] = out
    return {"items": s["items"]}

# ---------------- রিগ এজেন্ট: জোড়ার বিন্দু → টুকরো → রিগ ----------------
JOINTS = ("head_top", "neck", "shoulder_l", "elbow_l", "wrist_l", "hand_l", "shoulder_r", "elbow_r", "wrist_r", "hand_r",
          "hip_l", "knee_l", "ankle_l", "toe_l", "hip_r", "knee_r", "ankle_r", "toe_r")
POSE_PROMPT = """You are rigging a 2D cut-out character for animation. The image shows ONE standing character on a grey background.
Give joint positions as fractions of the image width (x) and height (y), each from 0 to 1.
"_l" means the limb on the LEFT SIDE OF THE IMAGE, "_r" the right side of the image.
Return JSON: {"joints": {%s: [x, y] for each},
 "skirt": true if a sari, lungi, long dress or robe hides the legs so the legs cannot move separately,
 "eyes": [[x, y], [x, y]] centres of visible eyes (or []), "eye_size": eye width as fraction of image width,
 "mouth": [x, y] or null}
head_top = top of the head/hair, neck = base of the chin, hand_* = fingertips, toe_* = tip of the foot. Estimate hidden joints.%s"""

def _default_joints(head_y):
    """ছবি-মডেল না চললে: দাঁড়ানো মানুষের অনুপাত (head_y = চিবুকের উচ্চতা)"""
    body = 1 - head_y
    y = lambda f: head_y + f * body
    j = {"head_top": [.5, 0], "neck": [.5, head_y]}
    for side, x, d in (("l", .5, -1), ("r", .5, 1)):
        j.update({f"shoulder_{side}": [x + d * .2, y(.08)], f"elbow_{side}": [x + d * .29, y(.27)], f"wrist_{side}": [x + d * .36, y(.43)],
                  f"hand_{side}": [x + d * .40, y(.51)], f"hip_{side}": [x + d * .1, y(.48)], f"knee_{side}": [x + d * .11, y(.72)],
                  f"ankle_{side}": [x + d * .12, y(.93)], f"toe_{side}": [x + d * .15, y(.99)]})
    return j

def _clean_pose(raw):
    """মডেলের উত্তর যাচাই: সব জোড়া আছে, ছবির ভেতরে, ওপর-নিচ ও বাঁ-ডান ঠিক। না হলে ValueError"""
    j = raw.get("joints") or {}
    pts = {k: [float(j[k][0]), float(j[k][1])] for k in JOINTS if isinstance(j.get(k), (list, tuple)) and len(j[k]) == 2}
    missing = [k for k in JOINTS if k not in pts]
    if missing:
        raise ValueError(f"missing joints {missing[:4]}")
    div = 1000.0 if max(max(p) for p in pts.values()) > 1.5 else 1.0         # কিছু মডেল 0-1000 দেয়
    pts = {k: [min(max(v / div, 0), 1) for v in p] for k, p in pts.items()}
    hip_y = (pts["hip_l"][1] + pts["hip_r"][1]) / 2
    knee_y = (pts["knee_l"][1] + pts["knee_r"][1]) / 2
    ankle_y = (pts["ankle_l"][1] + pts["ankle_r"][1]) / 2
    if not pts["head_top"][1] < pts["neck"][1] < hip_y < knee_y < ankle_y:
        raise ValueError("joints are not ordered top to bottom (head, neck, hips, knees, ankles)")
    for k in ("shoulder", "hip"):
        if pts[k + "_l"][0] >= pts[k + "_r"][0]:
            raise ValueError(f"{k}_l must be left of {k}_r in the image")
    def xy(p):
        return [min(max(float(v) / div, 0), 1) for v in p[:2]]
    eyes = [xy(e) for e in (raw.get("eyes") or [])[:2] if isinstance(e, (list, tuple)) and len(e) >= 2]
    size = float(raw.get("eye_size") or .04)
    mouth = raw.get("mouth")
    return {"joints": pts, "skirt": bool(raw.get("skirt")), "eyes": eyes, "eye_size": min(max(size / div, .01), .12),
            "mouth": xy(mouth) if isinstance(mouth, (list, tuple)) and len(mouth) >= 2 else None, "source": "vision"}

def _ask_pose(path, feedback=""):
    from llm import _llm, image_part, vision_model
    tmp = path + ".pose.jpg"
    with Image.open(path) as im:
        im = im.convert("RGBA")
        flat = Image.new("RGBA", im.size, (128, 128, 128, 255))
        flat.alpha_composite(im)
        flat.convert("RGB").save(tmp, "JPEG", quality=88)
    try:
        note = f"\nYour previous answer was rejected: {feedback}. Look again carefully." if feedback else ""
        return _clean_pose(_llm(POSE_PROMPT % (", ".join(JOINTS), note), parts=[image_part(tmp)], model=vision_model()))
    finally:
        os.remove(tmp)

def pose(s):
    """প্রতিটি চরিত্র-ছবির জোড়া। একই ছবির উত্তর data/rigs/-এ জমে (HF-এ যায়), তাই আবার জিজ্ঞেস হয় না"""
    import data_manager
    for it in s["items"]:
        if it["kind"] != "character" or it.get("ok"):
            continue
        key = f"data/rigs/{_stamp(it['path'])}.json"
        saved = data_manager.read(key, None)
        if saved and not it.get("feedback"):
            it["pose"] = saved
            continue
        try:
            it["pose"] = _ask_pose(it["path"], it.get("feedback", ""))
        except Exception as e:
            print("রিগ এজেন্ট: জোড়া পাওয়া যায়নি, অনুপাত থেকে:", it["id"], str(e)[:120])
            head_y = float(it["meta"].get("head_bottom_y", .34))
            it["pose"] = {"joints": _default_joints(head_y), "skirt": False, "eyes": [], "eye_size": .04,
                          "mouth": it["meta"].get("mouth"), "source": "fallback", "error": str(e)[:200]}
    return {"items": s["items"]}

def _seg_dist(xx, yy, a, b):
    ax, ay = a; dx, dy = b[0] - ax, b[1] - ay
    t = np.clip(((xx - ax) * dx + (yy - ay) * dy) / (dx * dx + dy * dy + 1e-6), 0, 1)
    return np.hypot(xx - ax - t * dx, yy - ay - t * dy)

def _bones(P, skirt):
    """টুকরো: (নাম, হাড়ের শুরু, শেষ, জোড়া-বিন্দু, অভিভাবক, z, ব্যাসার্ধের সীমা (উচ্চতার অনুপাত))"""
    mid = lambda a, b: ((P[a][0] + P[b][0]) / 2, (P[a][1] + P[b][1]) / 2)
    hips, neck = mid("hip_l", "hip_r"), P["neck"]
    out = [("torso", neck, hips, hips, "root", 0, (.06, .2))]
    head_mid = ((P["head_top"][0] + neck[0]) / 2, (P["head_top"][1] + neck[1]) / 2)
    out.append(("head", head_mid, (head_mid[0], head_mid[1] + 1), neck, "torso", 2, (.06, .26)))
    for d in "lr":
        out += [(f"uarm_{d}", P[f"shoulder_{d}"], P[f"elbow_{d}"], P[f"shoulder_{d}"], "torso", 3, (.018, .06)),
                (f"farm_{d}", P[f"elbow_{d}"], P[f"wrist_{d}"], P[f"elbow_{d}"], f"uarm_{d}", 1, (.016, .055)),
                (f"hand_{d}", P[f"wrist_{d}"], P[f"hand_{d}"], P[f"wrist_{d}"], f"farm_{d}", 1, (.018, .06))]
    if skirt:
        low = mid("ankle_l", "ankle_r")
        out.append(("skirt", hips, low, hips, "root", -1, (.08, .24)))
        for d in "lr":
            out.append((f"foot_{d}", P[f"ankle_{d}"], P[f"toe_{d}"], P[f"ankle_{d}"], "root", -2, (.018, .05)))
    else:
        for d in "lr":
            out += [(f"thigh_{d}", P[f"hip_{d}"], P[f"knee_{d}"], P[f"hip_{d}"], "root", -1, (.025, .08)),
                    (f"shin_{d}", P[f"knee_{d}"], P[f"ankle_{d}"], P[f"knee_{d}"], f"thigh_{d}", 1, (.02, .07)),
                    (f"foot_{d}", P[f"ankle_{d}"], P[f"toe_{d}"], P[f"ankle_{d}"], f"shin_{d}", 1, (.018, .06))]
    return out

def cut_parts(im, pose_):
    """RGBA/BGRA ছবি → {নাম: {img, pivot, joint, parent, z}}। কোনো পিক্সেল হারায় না: প্রতিটি সবচেয়ে কাছের হাড়ের টুকরোয় যায়।
    জোড়ায় গোল অংশ দুই টুকরোতেই থাকে (ঘোরালে ফাঁক না হয়); হাতের পেছনের ধড় inpaint করে ভরা হয়"""
    h, w = im.shape[:2]
    P = {k: (v[0] * w, v[1] * h) for k, v in pose_["joints"].items()}
    alpha = im[:, :, 3]
    solid = (alpha > 12).astype(np.uint8)
    dist = cv2.distanceTransform(np.pad(solid, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
    bones = _bones(P, pose_["skirt"])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    score, radius = [], {}
    for name, a, b, joint, parent, z, (lo, hi) in bones:
        samples = [dist[min(max(int(a[1] + (b[1] - a[1]) * t), 0), h - 1), min(max(int(a[0] + (b[0] - a[0]) * t), 0), w - 1)]
                   for t in np.linspace(.2, .8, 7)]
        r = float(np.clip(np.median(samples), lo * h, hi * h))
        if name == "head":      # মাথা: চুলসহ গোলক
            r = float(np.clip(max((P["neck"][1] - P["head_top"][1]) / 2, r), lo * h, hi * h))
        radius[name] = r
        score.append(_seg_dist(xx, yy, a, b) / r)
    owner = np.argmin(np.stack(score), axis=0)
    names = [b[0] for b in bones]
    # থুতনির ওপরের অংশ ধড়ের নয় (মাথা ঘোরালে থুতনি যেন না কাটে)
    owner[(owner == names.index("torso")) & (yy < P["neck"][1] - .01 * h)] = names.index("head")
    masks = {n: (owner == i) & (solid > 0) for i, n in enumerate(names)}

    def disc(c, r):
        return ((xx - c[0]) ** 2 + (yy - c[1]) ** 2 <= r * r) & (solid > 0)
    extra = {n: np.zeros((h, w), bool) for n in names}
    for name, a, b, joint, parent, z, _ in bones:
        limb = name.startswith(("uarm", "farm", "hand", "thigh", "shin", "foot"))
        r = radius[name] * (1.0 if limb else .45)
        extra[name] |= disc(joint, r)
        if parent in extra and name != "head":
            extra[parent] |= disc(joint, r * .9)
    extra["head"] |= disc(P["neck"], radius["head"] * .35)

    # হাতের পেছনে ধড়ের যে জায়গা ঢাকা ছিল
    quad = np.array([P["shoulder_l"], P["shoulder_r"], P["hip_r"], P["hip_l"]], np.int32)
    inside = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(inside, cv2.convexHull(quad), 1)
    arms = np.zeros((h, w), bool)
    for n in names:
        if n.startswith(("uarm", "farm", "hand")):
            arms |= masks[n]
    hole = arms & (inside > 0) & ~masks["torso"]
    torso_rgb = im[:, :, :3].copy()
    if hole.any():
        src = im[:, :, :3].copy()
        src[~masks["torso"]] = 0
        torso_rgb = cv2.inpaint(src, (~masks["torso"]).astype(np.uint8), 5, cv2.INPAINT_TELEA)
        torso_rgb[~hole] = im[:, :, :3][~hole]

    parts = {}
    for name, a, b, joint, parent, z, _ in bones:
        m = masks[name] | extra[name]
        if name == "torso":
            m = m | hole
        ys, xs = np.nonzero(m)
        if not len(xs):
            continue
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        img = im[y0:y1, x0:x1].copy()
        if name == "torso":
            img[:, :, :3] = torso_rgb[y0:y1, x0:x1]
        img[:, :, 3] = np.where(m[y0:y1, x0:x1], alpha[y0:y1, x0:x1], 0)
        parts[name] = {"img": img, "pivot": [float(joint[0] - x0), float(joint[1] - y0)], "joint": [float(joint[0]), float(joint[1])],
                       "parent": parent, "z": z, "own": int(masks[name].sum())}
    return parts

def stray_joints(alpha, joints):
    """যে জোড়া চরিত্রের শরীর থেকে দূরে পড়েছে (ভুল বিন্দুর সবচেয়ে সহজ লক্ষণ)"""
    h, w = alpha.shape
    away = cv2.distanceTransform((alpha <= 12).astype(np.uint8), cv2.DIST_L2, 5)
    return [k for k, (x, y) in joints.items()
            if k != "head_top" and away[min(int(y * h), h - 1), min(int(x * w), w - 1)] > .025 * h]

def check_parts(parts, total, skirt):
    """কাটা ঠিক হলো কিনা। সমস্যা থাকলে ইংরেজি বর্ণনা (মডেলকে ফেরত দেওয়ার জন্য), নইলে খালি"""
    need = ["head", "torso"] + [f"{p}_{d}" for p in ("uarm", "farm", "hand") for d in "lr"]
    need += ["skirt"] if skirt else [f"{p}_{d}" for p in ("thigh", "shin", "foot") for d in "lr"]
    small = [n for n in need if parts.get(n, {}).get("own", 0) < total * .002]
    if small:
        return f"these parts received almost no pixels, their joints are probably wrong: {small}"
    share = parts["head"]["own"] / total
    if not .04 <= share <= .6:
        return f"head part covers {share:.0%} of the character; check neck and head_top"
    return ""

def segment(s):
    for it in s["items"]:
        if it["kind"] != "character" or it.get("ok"):
            continue
        im = cv2.imread(it["path"], cv2.IMREAD_UNCHANGED)
        h, w = im.shape[:2]
        parts = cut_parts(im, it["pose"])
        problem = check_parts(parts, max(int((im[:, :, 3] > 12).sum()), 1), it["pose"]["skirt"])
        stray = stray_joints(im[:, :, 3], it["pose"]["joints"])
        if stray:
            problem = f"these joints are outside the character's body: {stray[:6]}. {problem}"
        it["tries"] = it.get("tries", 0) + 1
        if problem and it["pose"]["source"] == "vision" and it["tries"] < 2:
            it["feedback"] = problem
            continue
        if problem:
            print("রিগ এজেন্টের সতর্কতা:", it["id"], it["variant"], problem)
        if stray and it["pose"]["source"] == "vision":      # দুবারেও ভুল: ভাঙা কাটার চেয়ে অনুপাতের রিগ নিরাপদ
            head_y = float(it["meta"].get("head_bottom_y", .34))
            it["pose"] = {**it["pose"], "joints": _default_joints(head_y), "skirt": False, "source": "fallback"}
            parts = cut_parts(im, it["pose"])
        base = os.path.splitext(it["path"])[0]
        it["parts"], it["joints_of"] = {}, {}
        for name, p in parts.items():
            path = f"{base}_{name}.png"
            cv2.imwrite(path, p["img"])
            it["parts"][name] = path
            it["joints_of"][name] = {k: p[k] for k in ("pivot", "joint", "parent", "z")}
        it["size"], it["ok"] = [w, h], True
        if it["pose"]["source"] == "vision" and not problem:
            import data_manager
            data_manager.write(f"data/rigs/{_stamp(it['path'])}.json", it["pose"])
    return {"items": s["items"]}

def needs_retry(s):
    return "pose" if any(i["kind"] == "character" and not i.get("ok") for i in s["items"]) else "rig"

def _skin(path, x, y, r):
    """চোখের ঠিক নিচের গায়ের রং (পলক আঁকার জন্য)"""
    with Image.open(path) as im:
        a = np.asarray(im.convert("RGBA"))
    patch = a[int(min(y + r, a.shape[0] - 1)):int(min(y + 2.2 * r, a.shape[0])) + 1, int(max(x - r, 0)):int(min(x + r, a.shape[1])) + 1]
    px = patch[patch[:, :, 3] > 200][:, :3]
    if not len(px):
        return None
    c = np.median(px, axis=0).astype(int)
    return int(c[0]) << 16 | int(c[1]) << 8 | int(c[2])

def rig(s):
    """রিগ: প্রতি টুকরোর ফ্রেম, ঘোরার বিন্দু, অভিভাবকের সাপেক্ষে অবস্থান (পিক্সেলে)। root = পায়ের মাঝখান"""
    for it in s["items"]:
        if it["kind"] != "character":
            continue
        (w, h), m, p = it["size"], it["meta"], it["pose"]
        pre = f"{it['id']}__{it['variant']}__"
        J = it["joints_of"]
        order, left = [], list(J)
        while left:                                         # অভিভাবক সবসময় সন্তানের আগে
            ready = [n for n in left if J[n]["parent"] not in left] or left
            order += ready
            left = [n for n in left if n not in ready]
        parts = []
        for name in order:
            d = J[name]
            base = J[d["parent"]]["joint"] if d["parent"] in J else [w / 2, h]
            parts.append({"name": name, "frame": pre + name, "parent": d["parent"] if d["parent"] in J else "root",
                          "pivot": d["pivot"], "at": [d["joint"][0] - base[0], d["joint"][1] - base[1]], "z": d["z"]})
        neck = J["head"]["joint"]
        rel = lambda q: [q[0] * w - neck[0], q[1] * h - neck[1]]
        mo = (p.get("mouth") or m.get("mouth")) if m.get("mouth_overlay") else None
        eyes, skin = [], None
        if m.get("style", "cartoon") in ("cartoon", "anime") and p.get("eyes"):
            r = p["eye_size"] * w / 2
            skin = it.get("skin") or _skin(it["path"], p["eyes"][0][0] * w, p["eyes"][0][1] * h, r * 1.3)
            eyes = [rel(e) + [r] for e in p["eyes"]] if skin is not None else []
        it["rig"] = {"height": h, "width": w, "facing": m.get("facing", "front"), "parts": parts,
                     "mouth": rel(mo) if mo else None, "eyes": eyes, "skin": skin, "skirt": p["skirt"],
                     "limbs": p["source"] == "vision", **it.get("rig_extra", {})}
    return {"items": s["items"]}

def pack(frames, out_png, out_json):
    """তাক-পদ্ধতির প্যাকার। frames: [(নাম, পথ)]। ফল TexturePacker JSON Hash"""
    ims = sorted(((n, Image.open(p).convert("RGBA")) for n, p in frames), key=lambda x: -x[1].height)
    x = y = row = width = 0
    place = []
    for n, im in ims:
        if x + im.width > SHEET_W:
            x, y, row = 0, y + row + 2, 0
        place.append((n, im, x, y))
        x += im.width + 2
        width, row = max(width, x), max(row, im.height)
    height = y + row
    if height > SHEET_W:
        raise RuntimeError("sprite sheet 4096px-এর বড় হয়ে গেছে (এই চরিত্রের ছবির ধরন কমান)")
    sheet = Image.new("RGBA", (max(width, 1), max(height, 1)))
    data = {}
    for n, im, px, py in place:
        sheet.paste(im, (px, py))
        data[n] = {"frame": {"x": px, "y": py, "w": im.width, "h": im.height}, "rotated": False, "trimmed": False,
                   "spriteSourceSize": {"x": 0, "y": 0, "w": im.width, "h": im.height},
                   "sourceSize": {"w": im.width, "h": im.height}}
    sheet.save(out_png, "PNG")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({"frames": data, "meta": {"image": os.path.basename(out_png), "scale": "1",
                                             "size": {"w": sheet.width, "h": sheet.height}}}, f)

def sprite_sheet(s):
    groups = {}
    for it in s["items"]:
        if it["kind"] == "background":
            continue
        gid = f"{it['kind']}_{it['id']}"
        frames = [(f"{it['id']}__{it['variant']}__{p}", path) for p, path in it["parts"].items()] if it["kind"] == "character" \
            else [(f"prop__{it['id']}", it["path"])]
        groups.setdefault(gid, []).extend(frames)
        it["sheet"] = gid
    for gid, frames in groups.items():
        base = os.path.join(s["folder"], "sheet_" + _name(gid, *[_stamp(p) for _, p in frames]))
        if not os.path.exists(base + ".json"):
            pack(frames, base + ".png", base + ".json")
        for it in s["items"]:
            if it.get("sheet") == gid:
                it["sheet_files"] = [base + ".png", base + ".json"]
    return {"items": s["items"]}

def export(s):
    """ফরম্যাট বদল (ব্যাকগ্রাউন্ড → JPG) ও manifest লেখা"""
    man = {"chars": {}, "props": {}, "bgs": {}}
    for it in s["items"]:
        if it["kind"] == "background":
            out = os.path.splitext(it["path"])[0] + ".jpg"
            Image.open(it["path"]).convert("RGB").save(out, "JPEG", quality=90)
            man["bgs"][it["id"]] = {"image": out, "ground_y": it["ground_y"], "person_height": it["person_height"],
                                    "time": it["meta"].get("time", "day"), "scenery": it["meta"].get("scenery") or []}
        elif it["kind"] == "prop":
            man["props"][it["id"]] = {"sheet": it["sheet_files"], "frame": f"prop__{it['id']}",
                                      "height_frac": it["meta"].get("height_frac", .4)}
        else:
            c = man["chars"].setdefault(it["id"], {"sheet": it["sheet_files"], "variants": {}})
            c["variants"][it["variant"]] = it["rig"]
    with open(os.path.join(s["folder"], "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False)
    return {"manifest": man}

def build_graph():
    from langgraph.graph import StateGraph, START, END
    g = StateGraph(S)
    for fn in (source, cut_background, crop_resize, puppets, pose, segment, rig, sprite_sheet, export):
        g.add_node(fn.__name__, fn)
    g.add_edge(START, "source")
    g.add_conditional_edges("source", needs_cut, {"cut_background": "cut_background", "crop_resize": "crop_resize"})
    g.add_conditional_edges("segment", needs_retry, {"pose": "pose", "rig": "rig"})
    for a, b in (("cut_background", "crop_resize"), ("crop_resize", "puppets"), ("puppets", "pose"), ("pose", "segment"),
                 ("rig", "sprite_sheet"), ("sprite_sheet", "export"), ("export", END)):
        g.add_edge(a, b)
    return g.compile()

def run(plan, job):
    """ফল: (plan — ছবির তথ্যসহ, manifest)"""
    out = build_graph().invoke({"plan": plan, "folder": os.path.join(job, "processed")})
    return out["plan"], out["manifest"]
