"""Milestone দৃশ্য: বাইরে হেঁটে এসে দরজা খোলা, কথা, ভেতরে ঢোকা → ঘরে দরজা বন্ধ, কাপ তোলা, চেয়ারে বসা।
python -m tests.demo_scene <ফোল্ডার>  → ছবি (নিজে আঁকা চরিত্র), mp4 ও QA ফল"""
import os, sys, json, math, wave, struct
from PIL import Image, ImageDraw
import asset_processing as ap, video_shuter, video_render, data_manager
from qa import animation_checks

J = {"head_top": (250, 20), "neck": (250, 250), "shoulder_l": (180, 300), "elbow_l": (135, 420), "wrist_l": (105, 530), "hand_l": (95, 590),
     "shoulder_r": (320, 300), "elbow_r": (365, 420), "wrist_r": (395, 530), "hand_r": (405, 590),
     "hip_l": (215, 560), "knee_l": (208, 750), "ankle_l": (202, 930), "toe_l": (180, 975),
     "hip_r": (285, 560), "knee_r": (292, 750), "ankle_r": (298, 930), "toe_r": (320, 975)}

def character(path, shirt):
    im = Image.new("RGBA", (500, 1000))
    d = ImageDraw.Draw(im)
    def limb(a, b, w, c):
        d.line([J[a], J[b]], fill=c, width=w)
        for p in (J[a], J[b]):
            d.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=c)
    skin = (224, 172, 125, 255)
    for s in "lr":
        limb("hip_" + s, "knee_" + s, 56, (50, 60, 110, 255)); limb("knee_" + s, "ankle_" + s, 46, (60, 75, 130, 255))
        limb("ankle_" + s, "toe_" + s, 36, (40, 30, 30, 255))
    d.polygon([(175, 285), (325, 285), (305, 575), (195, 575)], fill=shirt)
    for s in "lr":
        limb("shoulder_" + s, "elbow_" + s, 42, shirt); limb("elbow_" + s, "wrist_" + s, 34, skin); limb("wrist_" + s, "hand_" + s, 34, skin)
    d.rectangle([228, 230, 272, 295], fill=skin); d.ellipse([160, 25, 340, 250], fill=skin); d.chord([160, 20, 340, 190], 180, 360, fill=(30, 20, 20, 255))
    for x in (215, 285):
        d.ellipse([x - 12, 125, x + 12, 149], fill=(20, 20, 20, 255))
    box = im.getbbox()
    im.crop(box).save(path)
    w, h = box[2] - box[0], box[3] - box[1]
    n = lambda p: [(p[0] - box[0]) / w, (p[1] - box[1]) / h]
    return {"joints": {k: n(v) for k, v in J.items()}, "skirt": False, "eyes": [n((215, 137)), n((285, 137))], "eye_size": 26 / w,
            "mouth": n((250, 195)), "source": "vision"}

def run(folder, video=False):
    os.makedirs(folder, exist_ok=True)
    char = os.path.join(folder, "c.png")
    pose = character(char, (30, 140, 110, 255))
    for name, wall, floor in (("out", (176, 214, 235), (170, 140, 100)), ("in", (232, 205, 160), (140, 100, 80))):
        im = Image.new("RGB", (768, 1344), wall)
        ImageDraw.Draw(im).rectangle([0, int(1344 * .72), 768, 1344], fill=floor)
        im.save(os.path.join(folder, name + ".png"))
    data_manager.CACHE = os.path.join(folder, "cache")
    item = {"kind": "character", "id": "a", "variant": "main", "path": char, "pose": pose,
            "meta": {"style": "cartoon", "mouth_overlay": True, "facing": "front"}}
    bgs = [{"kind": "background", "id": k, "variant": "main", "path": os.path.join(folder, k + ".png"),
            "meta": {}, "ground_y": .84, "person_height": .36} for k in ("out", "in")]
    state = {"folder": folder, "plan": {}, "items": [item] + bgs}
    for fn in (ap.segment, ap.rig, ap.sprite_sheet, ap.export):
        state.update(fn(state) or {})
    aud = os.path.join(folder, "say.wav")
    with wave.open(aud, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i * .06) * abs(math.sin(i / 2500)))) for i in range(33000)))
    act = lambda t, target=None: {k: v for k, v in (("actor", "a"), ("type", t), ("target", target)) if v}
    scene = lambda key, text, acts: {"speaker": "a", "shot": ["a"], "bg_key": key, "narration_bn": text, "emotion": "neutral",
                                     "background": {"prompt": key}, "positions": {"a": "right"}, "actions": acts, "angle": "medium"}
    plan = {"title": "demo", "characters": [{"id": "a", "voice": "male"}],
            "scenes": [scene("out", "বাড়িতে কেউ আছেন?", [act("open_door", "door1"), act("speak"), act("enter_room", "door1")]),
                       scene("in", "আহ, গরম চা!", [act("close_door", "door2"), act("pick_up", "cup"), act("speak"),
                                                  act("put_down", "table"), act("sit_down", "chair")])],
            "objects": [{"id": "door1", "type": "door", "location": "out", "place": "left"},
                        {"id": "door2", "type": "door", "location": "in", "place": "left", "state": "open"},
                        {"id": "table", "type": "table", "location": "in", "place": "right"},
                        {"id": "cup", "type": "cup", "location": "in", "on": "table"},
                        {"id": "chair", "type": "chair", "location": "in", "place": "center"}]}
    man = state["manifest"]
    graph_state = {"plan": plan, "manifest": man, "auds": [aud, aud], "job": folder, "seed": 1,
                   "notes": [{"gesture": "none", "effect": "none"}] * 2}
    graph_state.update(video_shuter.timeline(graph_state))
    graph_state.update(video_shuter.shoot(graph_state))
    video_shuter.verify(graph_state)
    clips = graph_state["clips"]
    results = [(os.path.basename(c), video_render.clip_info(c).get("qa") or {"issues": ["timeline তৈরি হয়নি"]}) for c in clips]
    if video:
        video_render.voice_track({"clips": clips, "auds": [aud, aud], "job": folder})
        v = video_render.join_video({"clips": clips, "job": folder, "voice": os.path.join(folder, "voice_all.wav")})["video"]
        os.replace(v, os.path.join(folder, "demo.mp4"))
    return results

if __name__ == "__main__":
    for name, qa in run(sys.argv[1] if len(sys.argv) > 1 else "demo_out", video=True):
        print(name, json.dumps(qa, ensure_ascii=False))
