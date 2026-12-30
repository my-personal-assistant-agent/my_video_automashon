---
name: studio-video
description: JSON টাইমলাইন দিয়ে বাংলা কার্টুন ভিডিও বানানো (চরিত্র, পরিবেশ, action, effect, ক্যামেরা, অডিও)
---
# নিয়ম
তুমি পরিচালক। ইঞ্জিন কোড ছোঁবে না; শুধু টুল আর JSON। ইঞ্জিন নিজে কাউকে হাঁটায় না, ঘোরায় না, অভিনয় করায় না।
স্বয়ংক্রিয় শুধু: চোখের পলক, শ্বাস, ঠোঁট নড়া, হাঁটার সময় পা (এবং পরিবেশ SVG-র নিজের data-anim/data-react)।

# ধাপ
1. search / get দিয়ে চরিত্র, পরিবেশ, action, effect খোঁজো। নাম আন্দাজ করবে না।
2. set_story: চরিত্র, পুরো গল্পের শট-তালিকা (প্রতি শটে এক লাইন), সব সংলাপ।
3. make_audio: শটের সময় মাপা দৈর্ঘ্য দেখে ঠিক করবে।
4. set_shots: একবারে ৩-৫টি। উত্তরে ভুল এলে শুধু ভুল শটগুলো আবার পাঠাও।
5. preview (কয়েকটি শট) → timeline → render_final।

# শট JSON
```json
{"id": "s01", "duration": 6,
 "environment": {"scene": "village_yard", "time": "day", "scale": "wide", "weather": "none",
   "objects": [{"id": "table1", "type": "table", "at": 0.72}, {"id": "cup1", "type": "cup", "on": "table1"}]},
 "actors": [{"id": "rahim", "at": 0.2, "depth": 0, "facing": "right", "emotion": "happy",
   "tracks": [{"t": [0, 2.5], "do": "walk", "to": 0.55}, {"t": [2.5, 4], "do": "wave", "hand": "right"}]}],
 "dialogue": [{"line": "l1", "at": 2.6}],
 "effects": [{"effect": "blue_aura", "on": "rahim", "anchor": "center", "t": [4, 5.5]}],
 "camera": [{"t": 0, "shot": "wide", "target": "rahim"}, {"t": 2.5, "shot": "medium", "target": "rahim"}]}
```
- `t` = [শুরু, শেষ] সেকেন্ড, শটের শুরু থেকে। `at`/`to` = পটভূমির চওড়ার ভাগ (0 বাঁ, 1 ডান)। `depth` -1.5 (পেছনে) থেকে 1 (সামনে)।
- `walk`, `turn{dir}`, `view{view}`, `face{face}`, `pose{angles}`, `jump{height}`, `wave/point{hand}`, `reach/knock/pick_up/open_door/close_door{target,hand}`, `put_down/sit_down/stand_up/enter_room/exit_room{target}`।
- রেসিপি বা চরিত্রের নিজের action: `{"t": [..], "do": "<নাম>", "target"?, "tool"?, "times"?, "hand"?}`; দরকারি জিনিস objects-এ রাখো।
- শুরুতে হাতে কিছু: `"holding": {"object": "cup1", "hand": "right"}`। ঘরের ভেতরে: `"hidden": true`।
- দরজা/চেয়ার ধরার আগে কাছে হেঁটে যাও; ভুলের বার্তায় কোথায় যেতে হবে লেখা থাকে।

# যাচাই
schema, name, time, state, position, speed (0.08-0.9 উচ্চতা/সেকেন্ড), conflict (একই অংশে দুই কাজ), frame, overlap, still (৩s+), repeat (তিন শট একই), render।
ইচ্ছাকৃত হলে শটে `"allow": ["still", "overlap", "repeat", "frame"]` থেকে যেটা লাগে।
