# Action, Effect ও বর্ণনা লেখার নিয়ম (studio)

ফাইল কোথায় ও SVG কেমন: `ASSET_RULES.md`। এখানে শুধু প্যারামিটার আর বর্ণনা।
"বাধা" = যাচাই ফাইল/শট ফিরিয়ে দেয়। "রীতি" = কোড আটকায় না, তবু মানতে হবে।

## ১. বর্ণনা (এজেন্ট এটা দিয়েই খোঁজে) — রীতি
| কোথায় | ঘর |
|---|---|
| `actions/*.json`, `effects/*.json` | `"about"`, `"tags": []` |
| চরিত্র, প্রাণী, প্রপ SVG | `<svg data-about="..." data-tags="...">` |
| পরিবেশ SVG | `data-tags` |

- `about` এক বাক্য, ২০ শব্দের মধ্যে: কে, কী করে, দেখতে কেমন, কখন ব্যবহার। যেমন: "দুই হাত তুলে নীল আভা ছড়ায়; শক্তি পাওয়ার মুহূর্তে (power up, energy)"।
- action-এ লিখুন দরকারি জিনিস ও স্বাভাবিক সময়: "ছিপ দিয়ে পানিতে মাছ ধরা; water দরকার; ~6s"।
- `tags` ইংরেজি ও বাংলা দুটোই, ৩-৮টি। search শব্দ মিলিয়ে খোঁজে, অর্থ বোঝে না।
- লিখবেন না: "সুন্দর", "দারুণ" জাতীয় শব্দ; আসল কাজে নেই এমন দাবি।
- নাম: `a-z 0-9 _`, ৪০ অক্ষর পর্যন্ত, ক্রিয়া দিয়ে (`throw_ball`)। ইঞ্জিনের কাজের নাম আবার নেওয়া যাবে না।

## ২. Action-এ কী রাখা যায় (বাধা)
উপরে: `name`, `about`, `tags`, `roles{actor, tool?, target?}`, `params{times}`, `steps` (অথবা `sequence`)।

| ধাপ `do` | দরকার | সীমা |
|---|---|---|
| move | part, time, `to` বা `by` | by প্রতিটি -0.5..0.5 |
| attach / detach | part (+to) | |
| pose | angles | শুধু torso head neck tail uarm farm thigh shin; -2.5..2.5 |
| face | face | eyes_open/closed/angry/shock, mouth_closed/a/o/e |
| rotate | part, angle | ±13 রেডিয়ান |
| scale | part, size | 0..4 |
| shift | part, by | -1..1 |
| view | view | front side back top bottom |
| effect | name, at | effect আগে থাকতে হবে |
| particles | type, at | spark water crumb dust |
| light smoke color_shift trail / link | at / from,to | |
| together / repeat | তালিকা / steps | ৩ স্তর, repeat ৫ বার |

প্রতি ধাপে `time` 0 < t ≤ 6। `sequence` ১-১০ ধাপ।

**রাখা যাবে না:** কোড, URL, পিক্সেল স্থানাঙ্ক (সব অংশ/anchor/উচ্চতার ভাগে); action-এর ভেতরে নতুন জায়গায় হেঁটে যাওয়া (হাঁটা এজেন্টের শটে `walk`); সংলাপ বা অডিও; ক্যামেরা; নির্দিষ্ট চরিত্রের নাম (universal ফাইলে); যে অংশ রিগে নেই।

## ৩. Effect (বাধা)
`name`, `about`, `tags`, `duration` (0-6), `anchor`, `layers` (১-৬)। প্রতি স্তর: `kind` glow|aura|emit|smoke|light, `color` #rrggbb, `size` 0.005-1.5, `speed` 0-3, `gravity` -3..3, `count` 1-60, `life` 0.1-4, `alpha` 0.02-1।
**রাখা যাবে না:** চরিত্র নড়ানো (সেটা action), ছবি বা কোড, অন্য kind।

## ৪. শট JSON-এর প্যারামিটার (বাধা)
অজানা ঘর লিখলে ভুল।

| অংশ | চলে |
|---|---|
| শট | id, duration (1-30), environment, actors (1-3), dialogue, effects, camera, allow, transition (cut/fade/flash/blur) |
| environment | scene, time (day/dusk/night), weather (none/rain/sparkle/hearts/vignette/speed_lines), scale (wide/medium/close), objects |
| object | id, type, at, depth, on, state |
| actor | id, at (-0.3..1.3), depth, facing, view, emotion, sitting, hidden, holding, tracks |
| track | t, do, to, depth, dir, view, face, angles, height (.02-.5), hand, target, tool, times |
| dialogue | line, at (শেষ সময় অডিও থেকে আসে; লেখা যায় না) |
| effects | effect, on, anchor, t |
| camera | t, shot (wide/medium/close/follow/over_shoulder), target; t=0 বাধ্যতামূলক |

- রেসিপি action-এর সময় তার স্বাভাবিক দৈর্ঘ্যের ০.৫×–২× হতে হবে।
- `emotion` শুধু চোখ বদলায়; শরীরের অভিনয় চাইলে track লিখতে হবে।
- ঠোঁট, পলক, শ্বাস, হাঁটার পা JSON-এ লেখা যায় না; স্বয়ংক্রিয়।
