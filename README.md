# সেটআপ
1. সবকিছু private GitHub রিপোতে রাখুন।
2. `video_engine/.env.example` পূরণ করে পুরো লেখা `APP_ENV` Secret-এ দিন।
3. Actions → Run workflow।

# সময়সূচি (বাংলাদেশ)
- বিকেল ৫টা: বাকি কাজ শেষ করা, ফল দেখা, রিপোর্ট ও পরামর্শ HF Dataset-এ লেখা।
- রাত ৮টা: রিপোর্ট পড়ে নতুন ভিডিও, আপলোড, HF-এ সংরক্ষণ।

# অনুমতি
- HF: Write token; dataset নিজে থেকেই private তৈরি হয়।
- YouTube: Data API ও Analytics API চালু করে `get_youtube_token.py` দিয়ে নতুন token নিন।
- Meta: আগের অনুমতির সাথে `read_insights`, `instagram_manage_insights`।
- TikTok-এর ফল সংগ্রহ হয় না।

# এজেন্ট ব্যবস্থা
- `agent.py`: পরিচালক। প্লেবুক পড়ে ভিডিওর পরিকল্পনা (গল্প, দৃশ্য, ছবি, ক্যামেরা) লেখে, নিজের রেন্ডার করা ফ্রেম দেখে ভুল ধরে, শুধু ভুল দৃশ্য শুধরে আবার রেন্ডার করে (সর্বোচ্চ ২ বার)।
- `knowledge.py`: প্রতিদিন বিকেল ৫টায় YouTube-এ চলতি জনপ্রিয় বাংলা শর্ট খুঁজে Gemini দিয়ে "দেখে" কৌশল শেখে, প্লেবুক হালনাগাদ করে HF-এ রাখে।
- `seed_playbook.json`: শুরুর প্লেবুক। HF-এ নিজের প্লেবুক জমলে সেটাই চলে।
- ঐচ্ছিক: `references.txt`-এ পছন্দের YouTube লিংক দিলে সেগুলোও শেখা হয়।

# শেখা ও সৃষ্টির নতুন ব্যবস্থা (v10)
**বিকেল ৫টা:** `knowledge.py` চলতি জনপ্রিয় শর্ট খোঁজে। প্রতিটার প্রকাশের সময়, ভিউ/লাইক/কমেন্টের হার, শীর্ষ মন্তব্য আর Gemini-র "দেখে" লেখা বিশ্লেষণ (শুরু, মাঝ, শেষ, গল্প, মিউজিক, কণ্ঠের আবেগ-পরিবর্তন, ফুটেজ, চিরস্থায়ী না সময়-নির্ভর) HF-এ `knowledge/lessons/` ফোল্ডারে জমে। ছোট সূচি `index.json` আর পরিশোধিত `playbook.json` তৈরি হয়।
**রাত ৮টা:** এজেন্ট প্রথমে আজকের তারিখ, আসন্ন উপলক্ষ, ট্রেন্ড ও রিপোর্ট দেখে বিষয় ঠিক করে। তারপর শুধু মেলে এমন ৫টা পাঠ আর প্লেবুকের প্রাসঙ্গিক অংশ নিয়ে পরিকল্পনা লেখে (পুরো ভাণ্ডার নয়)। ৩০% দিন ইচ্ছে করে নতুন পরীক্ষা করে, আর ফল রিপোর্টে আলাদা করে মাপা হয়।
**কণ্ঠ:** দৃশ্যভিত্তিক আবেগ ও তীব্রতা (ভয়, আতঙ্ক, হাসি, দুঃখ...), ধীরে বাড়ানো বা হঠাৎ লাফ, দৃশ্যের পর বিরতি। প্রথমে Gemini TTS, ব্যর্থ হলে edge-tts।
**মিউজিক:** আগের চেয়ে অনেক নরম ও কণ্ঠের নিচে চাপা।

# টুন (কার্টুন চরিত্রের হাত-পা নড়া) ভিডিও (v11)
- `toon_art.py`: আপনার mm.zip-এর প্রসিডিউরাল কাট-আউট ইঞ্জিন (৯:১৬ পোর্ট্রেটে মানিয়ে নেওয়া)। `toon.py`: দৃশ্য রেন্ডার, মুখ কণ্ঠের জোরের সাথে নড়ে, আবেগ অনুযায়ী হাত-পা-ভুরু।
- এজেন্ট `format: "toon"` বেছে নিলে চরিত্র (২-৩ জন, প্রত্যেকের নিজস্ব কণ্ঠ), সংলাপ, আবেগ, মঞ্চ লেখে। এতে ছবি-মডেল (Cloudflare) লাগে না।
- পাবলিক রিপো: Settings → Actions → General → "Fork pull request workflows" → "Require approval for all outside collaborators" চালু রাখুন। কোড/ফাইলে কোনো key রাখবেন না; সব Secrets-এ।

# LangGraph পরিচালক (v12)
`director_graph.py` এখন প্রধান প্রবেশপথ (`run.sh` এটাই চালায়)।
ধাপ: ingest → decide → render → judge → (≥ PASS_SCORE ⇒ upload) / (কম ⇒ advise → render, সর্বোচ্চ REMAKE_LIMIT বার) / (শেষে ≥ সীমা না হলে hold) → post_check → remember
- `human.py`: HF `human/notes.md` পড়ে, লিংক দেখে শেখে, `human/agent_reply.md`-এ উত্তর লেখে।
- `design.py`: আর্ট স্টাইল ও মিউজিক (library / synth / none) এজেন্ট বাছে; Openverse (CC0/PDM) থেকে ট্র্যাক আনে ও Gemini দিয়ে শুনে বাছে। `MUSIC_ALLOW_BY=1` দিলে CC-BY-ও নেয় ও ক্রেডিট ক্যাপশনে বসায়।
- `judge.py`: নতুন এজেন্ট পুরো ভিডিও (শব্দসহ) দেখে ১০০-তে নম্বর দেয়; যন্ত্রে মাপা শর্ত ভাঙলে ৬০-এর ওপরে উঠে না।
- `compliance.py`: আপলোডের পর YouTube/Instagram/Facebook যাচাই; বিকেলের রানে গত ৩ দিনের ভিডিও আবার দেখে।
- AI লেবেল: YouTube `containsSyntheticMedia`, Instagram `is_ai_generated` স্বয়ংক্রিয়; সব ক্যাপশনে লিখিত ঘোষণা; TikTok (ইনবক্স) অ্যাপে হাতে অন করতে হবে।
- ঐচ্ছিক env: `PASS_SCORE` (ডিফল্ট ৮০), `REMAKE_LIMIT` (ডিফল্ট ৩)।

# LLM গতিসীমা
সব Gemini কল (পরিকল্পনা, বিচারক, কণ্ঠ, শেখা, মিউজিক শোনা) `providers.gemini_call` দিয়ে যায়: একটা লক, একসাথে একটাই কল, আর যেকোনো ৬১ সেকেন্ডে সর্বোচ্চ `LLM_RPM` (ডিফল্ট ১০, উর্ধ্বসীমা ১১) কল। YouTube ডিফল্ট `public`।


# ৩ডি টুন (v13): সব কিছু কোড দিয়ে তৈরি ৩ডি দুনিয়া
- `video_engine/toon3d.py`: কোনো মডেল/ছবি/ডাউনলোড ছাড়াই (শুধু numpy + opencv) ৩ডি দুনিয়া আর ৩ডি চরিত্র আঁকে। টুডি (`toon.py`)-র মতোই `Studio3D(plan, seed).render(...)`।
- দুনিয়ার ধরন (`set`): street, market, village, river, room, classroom, park, forest, desert; সময় (`time`): day, dusk, night।
- জিনিসপত্র কোড থেকে বানানো: দোকান (চা, মুদি, ওষুধ, মিষ্টি, ফল...), বহুতল বাড়ি, কুঁড়েঘর, গাছ, তালগাছ, বাতিস্তম্ভ, রিকশা (চালকসহ), গাড়ি, বাস, নৌকা, মসজিদ, বাজারের ছাউনি, বিছানা, টেবিল, বোর্ড ইত্যাদি। রিকশা, গাড়ি, নৌকা নিজে চলে।
- এজেন্ট `format: "toon3d"` বেছে নিলে `world` (জায়গা, সময়, বাড়তি জিনিস x/z স্থানাঙ্কসহ) আর দৃশ্যভিত্তিক `set/time/objects/camera` লেখে। ক্যামেরা zoom_in, zoom_out, pan_left, pan_right, tilt_up, tilt_down অনুযায়ী ঘোরে।
- চরিত্রের হাত-পা-মুখ-ভুরু ২ডি-র মতোই কণ্ঠের জোর ও আবেগ মেনে নড়ে।
- নতুন জিনিসের ধরন যোগ করতে `toon3d.py`-তে `o_নাম(m, r, o, night)` ফাংশন লিখে `OBJ` তালিকায় নাম দিন।
- সবসময় ৩ডি চাইলে `.env`-এ `FORCE_FORMAT=toon3d`।

# YouTube টোকেন (৪০৩ insufficient scopes ঠিক করা)
`get_youtube_token.py` এখন `upload` + `force-ssl` + `yt-analytics.readonly` অনুমতি চায়। নিজের কম্পিউটারে আবার চালিয়ে নতুন `YOUTUBE_REFRESH_TOKEN` নিয়ে `APP_ENV` Secret-এ বদলান।

# রিপোর্ট Telegram + Facebook Messenger-এ
- `APP_ENV`-এ `MESSENGER_PSID=...` দিলে সব রিপোর্ট Telegram-এর পাশাপাশি Messenger-এও যায় (ভিডিও ফাইল শুধু Telegram-এ)। একাধিক হলে কমা দিয়ে। `FB_PAGE_TOKEN` (pages_messaging অনুমতিসহ) আর `FB_PAGE_ID` আগেরটাই।
- PSID পেতে: আগে নিজের Page-কে ফেসবুকে একটা মেসেজ দিন, তারপর Actions → **Find Messenger PSID** চালান (ফল Telegram-এ আসবে)।
- **২৪ ঘণ্টার নিয়ম (Meta):** আপনি Page-কে শেষ ২৪ ঘণ্টায় মেসেজ না দিলে Messenger বার্তা নেয় না। তখন রিপোর্ট HF-এর `messenger/pending.json`-এ জমে থাকে (সর্বোচ্চ ১৫টা); আপনি Page-কে কিছু লিখলে পরের রানে "দেরিতে পৌঁছানো" চিহ্ন দিয়ে সব পৌঁছে যায়। Telegram এই নিয়মের বাইরে, সেটাই নির্ভরযোগ্য মূল চ্যানেল।

# v15: কণ্ঠ/শব্দ/বিচারকের ধরা সমস্যা
- **ক্লিপিং ঠেকানো:** `loudness_pass` এখন TP −২.০ ও `alimiter=limit=0.8:level=disabled` (alimiter-এর অটো-লেভেল আওয়াজ আবার ০ dB-এর কাছে তুলে দিত; পরীক্ষায় −১.৩ dB, এখন −৫.০ dB)।
- **ফাইলের আকার:** ক্লিপ এনকোডে `crf 20 + maxrate 8M`; চূড়ান্ত ফাইল ৪৫MB ছাড়ালে `shrink()` নিজে ছোট করে (বিচারকের সীমা ৬০MB)।
- **দৃশ্য বদলের শব্দ:** `sfx.py` প্রতি কাটে নরম "হুশ" বানায় (কোড-নির্মিত, কপিরাইট-মুক্ত) + ঘরের হালকা পরিবেশ-শব্দ, যাতে কথার ফাঁকে ডিজিটাল শূন্যতা না থাকে। বন্ধ করতে `TRANSITION_SFX=0`।
- **বাংলা প্রুফরিড:** পরিকল্পনার পরেই `agent.proofread` প্রতিটা লাইনের বানান/ভুল শব্দ ঠিক করে (ভুল শব্দ TTS-ও ভুল পড়ে)।


# v16: স্কিল, একাধিক নোট, নাটক, ৩ডি-তে বৈচিত্র্য
HF dataset-এ তিনটা ফোল্ডার (ফাইলের নমুনা: `video_engine/skill_template.*`, `natok_template.md`, `human_notes_template.md`)।

**১) `skill/`**: `skill/skill.md` আর `skill/skill.json` (এবং চাইলে আরও .md/.json) এজেন্টের স্কিল। পরিকল্পনার প্রম্পটে বসে।
- আপনার লেখা: `skill.md`-এর মুক্ত লেখা, আর `skill.json`-এর যেসব আইটেমে `"source"` নেই বা `"human"`। এজেন্ট এগুলো কখনো বদলায় না।
- এজেন্টের শেখা: প্রতিবার `knowledge.run` (বা `human/`-এর লিংক) নতুন ভিডিও দেখলে স্কিল হালনাগাদ হয়; `skill.json`-এ `"source": "agent"` আইটেম, আর `skill.md`-এর `<!-- AGENT:START -->`..`<!-- AGENT:END -->` অংশ।

**২) `human/`**: এখন যত খুশি `.md/.txt` নোট (যেকোনো নামে)। নতুন বা বদলানো ফাইল সবার আগে ধরা হয়; পুরোনো ফাইল থাকলে তার নির্দেশনাও (প্রতি তালিকায় সর্বোচ্চ ১৪টা) বহাল থাকে। উত্তর: `human/agent_reply.md`।

**৩) `natok/`**: `.md` বা `.json` ফাইলে নাটক। হুবহু (একটা শব্দও না বদলে) ভিডিও হয়; প্রতিটি ফাইল একবারই ব্যবহার হয় (`natok/used.json`), পুরোনো আগে। ফোল্ডার খালি বা সব ব্যবহৃত হলে এজেন্ট নিজেই গল্প বানায়। লেখার নিয়ম `natok.py`-এর শুরুতে। ফরম্যাট ডিফল্ট `toon3d` (বদলাতে `NATOK_FORMAT=toon`)। নাটকে সংশোধন-ধাপ লেখা ছোঁয় না, শুধু ছবি/ক্যামেরা/আবেগ বদলাতে পারে।

**৪) ৩ডি-তে একটা ব্যাকগ্রাউন্ড নয়**: প্রতি দৃশ্যের শট-ধরন আলাদা (`angle`: wide, medium, close, street, high, profile, low; প্রথমটা সবসময় wide যেখানে রাস্তা, দোকান, গাড়ি, মানুষ সব দেখা যায়)। চরিত্ররা সবসময় ক্যামেরার দিকে ফেরে; জায়গা/সময় বদলালে বা কয়েক দৃশ্য পরপর মঞ্চ রাস্তার অন্য অংশে সরে অন্য দোকান/গাছ দেখায়; রাস্তায় রিকশা, গাড়ি, বাস, পথচারী চলে, দুই পাশে দোকান, পার্ক করা গাড়ি; ক্যামেরার সামনে বাতি/গাছ পড়লে ক্যামেরা নিজে সরে যায়।


# v17: ছবি-ভিত্তিক ফরম্যাট `cutout` (আপনার PNG/JPG থেকে চরিত্র, জায়গা, প্রপ)
**কীভাবে কাজ করে:** LLM (Gemini) ছবি দেখে ঠিক করে কোনটা চরিত্র/ব্যাকগ্রাউন্ড/প্রপ; পরিকল্পনায় প্রতি দৃশ্যে আলাদা ব্যাকগ্রাউন্ড ছবি, কে কোথায় দাঁড়াবে, কোন প্রপ, কোন কোণ। কোড ছবিগুলো কেটে নড়ায় (শ্বাস, কথার সাথে মাথা-দোলা ও মুখ খোলা, আবেগে লাফ/কাঁপুনি, হেঁটে ঢোকা, ছায়া, ক্যামেরা জুম/প্যান, দিন/সন্ধ্যা/রাতের রং)।

**ছবি রাখার জায়গা** (দুটোই চলে): HF dataset-এর `assets/` ফোল্ডার, অথবা রেপোর `video_engine/assets/` (ডিবাগে `ASSET_DIR`)।
- ফোল্ডার: `assets/characters/`, `assets/backgrounds/`, `assets/props/` (বা ফাইলের নাম `char_*`, `bg_*`, `prop_*`)। না দিলেও Gemini ছবি দেখে ধরে নেয়।
- চরিত্র: স্বচ্ছ PNG সবচেয়ে ভালো (পুরো শরীর, সামনে/পাশ ফেরা)। JPG দিলে rembg দিয়ে নিজে কেটে নেয়।
- একই চরিত্রের আবেগ-ছবি: `ma.png`, `ma__happy.png`, `ma__sad.png`, `ma__angry.png`, `ma__surprised.png`... (আবেগ অনুযায়ী ছবি বদলায়; যেটা নেই তার সবচেয়ে কাছেরটা)।
- ব্যাকগ্রাউন্ড: যেকোনো মাপ (আড়াআড়ি/খাড়া); ফাঁকা জায়গা (মানুষ ছাড়া) ভালো। প্রতিটি দৃশ্যে এজেন্ট আলাদা ব্যাকগ্রাউন্ড বেছে নেয়।
- Gemini প্রতিটি নতুন ছবির মেটাডাটা (মুখ কোন দিকে, গলা কোথায়, মুখ কোথায়, মাটির রেখা, মানুষ কত বড় দেখাবে) `assets/catalog.json`-এ লেখে; ছবি বদলালে নতুন করে।
- ভাণ্ডারে না থাকলে: ছবি-মডেল (Cloudflare/HF FLUX) দিয়ে বানায় (চরিত্র সাদা জমিনে → কেটে নেয়; ব্যাকগ্রাউন্ড ফাঁকা দৃশ্য), তাও না পারলে ২ডি আঁকিয়ে। বানানো ছবি `assets/generated/`-এ জমে, তাই চরিত্র পরের ভিডিওতেও একই থাকে।

**চালু করতে:** `APP_ENV`-এ `FORCE_FORMAT=cutout`, অথবা এজেন্ট নিজে বেছে নেবে (সে ছবির তালিকা দেখতে পায়)। নাটকের জন্য `NATOK_FORMAT=cutout`।

**সীমা (সৎ কথা):** এটা স্থির ছবিকে নড়ানো (পুতুল-নাচের মতো), ছবি আসলে হাত-পা নাড়ায় না। ভালো ফল পেতে ভালো মানের কাটা চরিত্র আর আবেগের ছবি দিন। মুখ খোলা-বন্ধ শুধু কার্টুন-ধরনের ছবিতে চালু (Gemini `mouth_overlay` বলে দেয়)।


# v18: Channel Identity + Recurring Cast + Acting Direction
- `video_engine/channel_identity.py`: channel-wide visual/story identity lock. Normal episodes are locked to `toon3d`, with a stable Bangladesh 3D-cartoon look, palette, caption rules and camera language. `natok` keeps its owner-selected format.
- `video_engine/channel_cast.json`: automatically created recurring-cast registry. When a character name returns, the same look, voice, ID and deterministic design seed are reused. Scene speaker/shot references are remapped safely.
- `agent.py`: each 3D scene now carries a visible action and acting gesture (`point`, `shrug`, `hands_up`, `arms_open`, `crossed`, `thinking`, `listen`).
- `toon_art.py` and `toon3d.py`: gesture directions drive character arm poses; recurring characters use stable design seeds.
- `toon3d.py`: internal 3D render resolution increased from 720×1280 to 900×1600 before final 1080×1920 output for cleaner edges. This increases render time.
- Honest limitation: this remains a procedural OpenCV 3D renderer, not a full 3D animation package. It can improve consistency, framing and acting, but will not automatically match high-end Blender/Unreal character detail.
