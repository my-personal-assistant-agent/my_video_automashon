# HF dataset-এ ফাইল বানানোর নিয়ম

ইঞ্জিন প্রতি রানে `assets/` স্ক্যান করে। ঠিক জায়গায় ফাইল রাখলেই হয়, কোড বদলাতে হয় না।

## ১. ফোল্ডার

```
assets/
  characters/   মানুষ ও রোবট চরিত্র   <নাম>.svg
  animal/       পশু ও পাখি            <নাম>.svg
  props/        গাছ ও অন্য জিনিস       <নাম>.svg
  scenes/       পরিবেশ                <নাম>.svg
  actions/      সবার জন্য কাজ         <নাম>.json
  effects/      সবার জন্য ইফেক্ট       <নাম>.json
  pending/      এজেন্টের তৈরি: উপরের একই নামের উপ-ফোল্ডার + images/
```

- `pending/`-এর ফাইল **সাথে সাথেই ব্যবহার হয়**। পছন্দ হলে উপরের ফোল্ডারে সরান, তাহলে স্থায়ী। অপছন্দ হলে মুছে দিন।
- একই নাম দুই জায়গায় থাকলে স্থায়ীটা জেতে।
- চরিত্রের built-in action/effect, একই নামের universal-এর আগে।

## ২. সব ফাইলের সাধারণ নিয়ম

- ফাইলের নাম: ছোট হাতের ইংরেজি অক্ষর, সংখ্যা, `_`। যেমন `rahim.svg`, `blue_aura.json`।
- একই জিনিস একাধিক হলে সংখ্যা: `goat.svg`, `goat_2.svg`, `goat_3.svg`।
- JSON-এ `"name"` ফাইলের নামের সমান রাখুন।
- SVG হবে বৈধ XML, `xmlns="http://www.w3.org/2000/svg"` ও `viewBox` সহ। `<script>` বা বাইরের লিংক নয়।

## ৩. চরিত্র: `characters/<নাম>.svg` (সব দিক, action, effect এক ফাইলে)

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 1000" width="600" height="1000"
     data-name="রহিম" data-voice="male">
  <metadata id="behaviors">{ "actions": {}, "effects": {} }</metadata>
  <g id="view_front"> ... </g>    <!-- সামনে: বাধ্যতামূলক -->
  <g id="view_side">  ... </g>    <!-- পাশ: ডানদিকে মুখ -->
  <g id="view_back">  ... </g>    <!-- পেছন -->
  <g id="view_top">   ... </g>    <!-- ওপর থেকে -->
  <g id="view_bottom">... </g>    <!-- নিচ থেকে -->
</svg>
```

- মাপ 600×1000, শরীরের মাঝখান x=300, পা নিচের দিকে (y≈980)।
- `data-voice`: male | female | child | elder। ঐচ্ছিক: `data-type="robot"` (পোশাক বদলায় না), `data-dress`, `data-role`, `data-height`, `data-facing`।
- `view_` গ্রুপে `transform` দেবেন না।

### অংশ (প্রতিটি আলাদা `<g>`, `view_` গ্রুপের সরাসরি ভেতরে)

```xml
<g id="front_uarm_l" data-parent="front_torso" data-pivot="208,366" data-z="3"> ...আঁকা... </g>
```

- `id` = দিকের নাম + `_` + অংশ। `data-pivot` = যে জোড়া ঘিরে ঘোরে। `data-z` বড় হলে সামনে।
- front, side, back-এ বাধ্যতামূলক: `torso, head, uarm_l, farm_l, hand_l, uarm_r, farm_r, hand_r`।
- পা: `thigh_l/r, shin_l/r, foot_l/r` (লুঙ্গি/শাড়ি হলে `skirt`)।
- top, bottom-এ শুধু `torso, head` লাগে।
- **`_l` মানে ছবির বাঁ দিক।** সামনের ছবিতে সেটা চরিত্রের নিজের ডান হাত।
- মুখ-চোখ (ঠোঁট নড়ার জন্য): `mouth_closed, mouth_a, mouth_o, mouth_e, eyes_open, eyes_closed, eyes_angry, eyes_shock`।

### Anchor (ইফেক্ট বা জিনিস কোথায় বসবে)

```xml
<circle id="front_anchor_core" data-parent="front_torso" cx="300" cy="440" r="1" opacity="0"/>
```
`head, mouth, chest, center, hand_l, hand_r` আগে থেকেই আছে।

### নিজের বাড়তি অংশ (প্যানেল, অ্যান্টেনা, beam)

- `data-parent` ও `data-pivot` দিতে হবে। `data-hidden="1"` দিলে action না চললে লুকানো থাকে।
- নাম `torso, head, uarm, farm, hand, thigh, shin, foot, mouth_, eyes_` দিয়ে শুরু করবেন না।

### Built-in action ও effect

`<metadata id="behaviors">`-এর ভেতরে JSON (ভেতরে `<` বা `&` লিখবেন না)। পূর্ণ উদাহরণ: নমুনা `nova.svg`।

## ৪. Action-এর ধাপ (built-in ও `actions/*.json` দুটোতেই)

ধরন ক — ধাপে ধাপে:
```json
{"name": "power_up", "roles": {"actor": "human"}, "steps": [
  {"together": [
    {"do": "pose", "angles": {"uarm_l": 2.2, "uarm_r": -2.2}, "time": 1.6},
    {"do": "effect", "name": "blue_aura", "at": "actor.center", "time": 1.6}
  ]}
]}
```
`roles.actor`: human | quadruped | bird | any

`show/hide/rotate/scale/shift`-এ রিগের নিজস্ব অংশ নেওয়া যায়: quadruped (`body, neck, head, tail, leg_fl…`), bird (`body, head, tail, leg_l, leg_r, wing_l, wing_r`), human (`head, torso, uarm_l…`)। যে চরিত্রে অংশটা নেই তার জন্য কাজটা বাদ যায়।

`pose`-এর `angles` শুধু `uarm_l/r, farm_l/r, thigh_l/r, shin_l/r`, মান -2.5 থেকে 2.5। `face`-এর ধাপ: `{"do": "face", "face": "mouth_a", "time": 0.3}`। প্রতিটি ধাপে `do` থাকতে হবে (`together` ছাড়া)।

| do | কী করে |
|---|---|
| `show`, `hide` | `part` দেখানো বা লুকানো |
| `rotate` | `part` ঘোরানো, `angle` রেডিয়ানে |
| `scale` | `part` বড়-ছোট, `size` ০–৪ |
| `shift` | `part` সরানো, `by: [x, y]` (উচ্চতার ভাগ) |
| `move` | হাত বা হাতিয়ার কোনো বিন্দুতে নেওয়া (`part`, `to`, `time`) |
| `pose` | জোড়ার কোণ (`angles`) |
| `face` | মুখ বা চোখ বদল |
| `view` | front, side, back, top, bottom |
| `effect` | নাম ধরে ইফেক্ট (`name`, `at`, `time`) |
| `together`, `repeat` | একসাথে, বারবার |

`part`/`at` লেখা হয় `actor.<অংশ বা anchor>`। প্রতি ধাপের `time` ০–৬ সেকেন্ড।

ধরন খ — ছোট কাজ জুড়ে বড় কাজ:
```json
{"name": "repair_machine", "sequence": [
  {"type": "pick_up", "target": "$target", "hand": "right"},
  {"type": "activate_scanner"},
  {"type": "put_down", "target": "$item"}
]}
```
`$target`, `$item`, `$tool` বড় কাজ ডাকার সময়ের মান নেয়।

ইঞ্জিনের তৈরি কাজ (এই নাম আবার ব্যবহার করবেন না): idle, walk, walk_to, turn_left, turn_right, stop, sit_down, stand_up, wave, point, reach, pick_up, put_down, knock, open_door, close_door, enter_room, exit_room, speak।

## ৫. Effect: `effects/<নাম>.json`

```json
{"name": "blue_aura", "duration": 2, "anchor": "center",
 "layers": [{"kind": "aura", "color": "#2f9bff", "size": 0.3, "count": 16}]}
```
- `kind`: glow | aura | emit | smoke | light (১–৬টি স্তর)
- `color` #rrggbb · `size` 0.005–1.5 · `speed` 0–3 · `gravity` -3–3 · `count` 1–60 · `life` 0.1–4 · `alpha` 0.02–1 · `duration` 6 পর্যন্ত
- হালকা ব্যাকগ্রাউন্ডে `glow` সাদাটে লাগে, `alpha` 0.3–0.5 রাখুন।

## ৬. পশু-পাখি: `animal/<নাম>.svg`

শুধু পাশ থেকে, ডানদিকে মুখ। `view_` গ্রুপ নেই, অংশের `id`-তে দিকের নাম নেই।

- `<svg>`-তে: `viewBox`, `width`, `height`, `data-rig="quadruped"` বা `"bird"`, `data-facing="right"`, `data-height` (মানুষের তুলনায়), `data-name`।
- চারপেয়ে: `body, neck, head, leg_fl, leg_fr, leg_bl, leg_br`
- পাখি: `body, head, leg_l, leg_r` (ঐচ্ছিক `wing_l, wing_r`)
- প্রতিটিতে `data-parent` (`root` বা অন্য অংশের id), `data-pivot`, `data-z`।
- Anchor: `<circle id="anchor_back" data-parent="body" .../>`
- Built-in action/effect চরিত্রের মতোই।

## ৭. গাছ ও জিনিস: `props/<নাম>.svg`

- `viewBox`; `data-height` = মানুষের তুলনায় উচ্চতা (গাছ 1.6, কাপ 0.1)।
- নড়াতে ওপরের স্তরের `<g data-anim="sway" data-pivot="x,y" data-amp="2">`। মান: sway, bob, pulse, spin, grow, fall, blink।
- **হাতে তোলার জিনিস:** `data-pickable="1" data-grip="x,y" data-size="0.16"`। এটা টেবিলের ওপর থাকে, `pick_up` করা যায়।

## ৮. পরিবেশ: `scenes/<নাম>.svg`

- `viewBox="0 0 1242 2208"`, `data-ground="0.84"` (0.5–0.97), `data-person="0.38"` (0.1–0.8, কখনো ০ নয়), `data-tags="village yard tree"`
- `data-anim`: sway bob pulse spin blink fall drift · `data-react`: shake bend hop ripple glow flee
- ঐচ্ছিক: `data-front="1"`, `data-when="night"`
- শুধু আকৃতি ও gradient; text, image, link চলবে না।
