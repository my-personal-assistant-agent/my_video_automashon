"""LLM ও ইন্টারনেট ছাড়া (PIXI_JS দিলে) রেসিপির আসল রেন্ডার: asset পাইপলাইনের নোড + video_shuter-এর timeline ও shoot।
চালাতে: python -m tests.demo_scene <ফোল্ডার> [রেসিপি ...]"""
import os, sys, json, subprocess, tempfile
from PIL import Image, ImageDraw
import asset_processing as ap, video_shuter as vs, puppet

CASES = {   # রেসিপি: (চরিত্র, action, objects)
    "eat": (["rahim"], {"actor": "rahim", "type": "eat", "target": "plate", "times": 2}, []),
    "goat_pull": (["rahim", "goat"], {"actor": "goat", "type": "goat_pull", "target": "rahim.lungi", "times": 3}, []),
    "fishing": (["rahim"], {"actor": "rahim", "type": "fishing", "tool": "rod", "target": "water"}, []),
    "welding": (["rahim"], {"actor": "rahim", "type": "welding", "tool": "torch", "target": "joint"}, []),
}
ROOM = "village yard"

def svg_folder(cid):
    """পরীক্ষার চরিত্রের ফোল্ডার: SVG থাকে HF dataset-এ (নামিয়ে .hf_assets/-এ)"""
    import svg_puppet
    hit = svg_puppet.find(cid)
    if hit:
        return hit
    for base in (os.path.join(svg_puppet.CACHE, "characters"), os.path.join(svg_puppet.CACHE, "animal"), svg_puppet.ROOT):
        folder = os.path.join(base, cid)
        if os.path.exists(os.path.join(folder, "side.svg")):
            return folder

def assets(folder, ids):
    os.makedirs(folder, exist_ok=True)
    items = []
    for cid in ids:
        meta = {"svg": svg_folder(cid),
                "path": os.path.join(folder, "x.png"), "facing": "front", "style": "cartoon"}
        items += ap.puppets({"items": [{"kind": "character", "id": cid, "variant": "main", "meta": meta}]})["items"]
    ap.rig({"items": items})
    ap.sprite_sheet({"items": items, "folder": folder})
    bg = os.path.join(folder, "bg.png")
    im = Image.new("RGB", (ap.BG_W, ap.BG_H), (168, 208, 230))
    ImageDraw.Draw(im).rectangle([0, int(ap.BG_H * .66), ap.BG_W, ap.BG_H], fill=(196, 170, 120))
    im.save(bg)
    items.append({"kind": "background", "id": "bg", "variant": "main", "path": bg, "meta": {}, "ground_y": .84, "person_height": .38})
    return ap.export({"items": items, "folder": folder})["manifest"]

def case(recipe):
    """যেকোনো রেসিপির পরীক্ষার দৃশ্য (চরিত্র, action, objects)"""
    roles, name = recipe["roles"], recipe["name"]
    actor = "goat" if roles["actor"] == "quadruped" else "rahim"
    action = {"actor": actor, "type": name}
    ids = [actor]
    if roles.get("target") == "cloth":
        ids, action["target"] = ["rahim", "goat"], ("rahim.lungi" if actor == "goat" else "goat.lungi")
    elif roles.get("target"):
        action["target"] = roles["target"]
    if roles.get("tool"):
        action["tool"] = roles["tool"]
    return ids, action, []

def run(folder, names=None, render=False, cases=CASES):
    """ফল: [(রেসিপি, qa)]; render=True হলে mp4-ও (job ফোল্ডারে)"""
    out = []
    for name in names or cases:
        ids, action, objects = cases[name]
        job = os.path.join(folder, name)
        os.makedirs(job, exist_ok=True)
        aud = os.path.join(job, "a.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=22050", "-t", "3", aud], check=True)
        man = assets(os.path.join(job, "processed"), ids)
        plan = {"characters": [{"id": i, "voice": "male"} for i in ids], "objects": [{**o, "location": ROOM} for o in objects],
                "scenes": [{"narration_bn": "পরীক্ষা", "speaker": "narrator", "shot": ids, "background": {"prompt": ROOM}, "bg_key": "bg",
                            "angle": "wide", "camera": "none", "actions": [action]}]}
        state = {"plan": plan, "manifest": man, "auds": [aud], "job": job, "seed": 7, "notes": [{"gesture": "none", "effect": "none"}]}
        state.update(vs.timeline(state))
        if render:
            state.update(vs.shoot(state))
        else:
            state["clips"] = []
        out.append((name, state))
    return out

if __name__ == "__main__":
    for name, st in run(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(), sys.argv[2:] or None, render=True):
        clip = st["clips"][0]
        if os.path.exists(clip):
            with open(clip + ".json", encoding="utf-8") as f:
                print(name, clip, json.load(f)["qa"]["issues"])
        else:
            print(name, "রেন্ডার ব্যর্থ")
