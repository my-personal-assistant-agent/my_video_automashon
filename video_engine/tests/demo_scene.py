"""Milestone দৃশ্য: বাইরে হেঁটে এসে দরজা খোলা, কথা, ভেতরে ঢোকা → ঘরে দরজা বন্ধ, কাপ তোলা, চেয়ারে বসা।
python -m tests.demo_scene <ফোল্ডার>  → ছবি (puppet চরিত্র), mp4 ও QA ফল"""
import os, sys, json, math, wave, struct
from PIL import Image, ImageDraw
import asset_processing as ap, video_shuter, video_render, data_manager
from qa import animation_checks

def run(folder, video=False):
    os.makedirs(folder, exist_ok=True)
    for name, wall, floor in (("out", (176, 214, 235), (170, 140, 100)), ("in", (232, 205, 160), (140, 100, 80))):
        im = Image.new("RGB", (768, 1344), wall)
        ImageDraw.Draw(im).rectangle([0, int(1344 * .72), 768, 1344], fill=floor)
        im.save(os.path.join(folder, name + ".png"))
    data_manager.CACHE = os.path.join(folder, "cache")
    data_manager.CACHE = os.path.join(folder, "cache")
    item = {"kind": "character", "id": "a", "meta": {"puppet": "a", "look": "young man, green shirt, blue pants", "voice": "male",
            "path": os.path.join(folder, "x.png"), "style": "cartoon", "facing": "front", "mouth_overlay": True}}
    bgs = [{"kind": "background", "id": k, "variant": "main", "path": os.path.join(folder, k + ".png"),
            "meta": {}, "ground_y": .84, "person_height": .36} for k in ("out", "in")]
    state = {"folder": folder, "plan": {}, "items": [item] + bgs}
    state.update(ap.puppets(state))
    for fn in (ap.rig, ap.sprite_sheet, ap.export):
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
                        {"id": "chair", "type": "chair", "location": "in", "place": "center"},
                        {"id": "plant", "type": "plant", "location": "out", "place": "right"}]}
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
