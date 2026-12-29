# বাংলা শর্টস ভিডিও ইঞ্জিন (v24)

একটাই ভিডিও ব্যবস্থা: ছবির চরিত্র/ব্যাকগ্রাউন্ড → PixiJS অ্যানিমেশন → mp4। সব এজেন্ট LangGraph `StateGraph` (ReAct নয়)।

```
video_engine/
  director_graph.py     পরিচালক গ্রাফ (প্রবেশপথ)
  asset_processing.py   গ্রাফ: source → cut_background → crop_resize → pose → segment → rig → sprite_sheet → export
  video_shuter.py       গ্রাফ: direct → timeline → shoot → verify
  data_manager.py       learning workflow-এর data storage helper
  researcher.py         learning workflow: own_videos → public_viral → study → profile
  analyst.py             learning workflow: load → sort_own → sort_public → brief
  writer.py             গ্রাফ: outline → dialogue → check (Groq gpt-oss-120b)
  stage.js              PixiJS মঞ্চ (video_shuter চালায়)
  video_render.py       গ্রাফ: voice_track → join_video → mix_master → finalize
  llm.py                _llm(): Gemini + Grok/Groq, গতিসীমা
  agent.py natok.py design.py judge.py compliance.py    পরিকল্পনা ও যাচাই
  assets.py motion.py sfx.py job.py
  tools/                আপলোড, রিপোর্ট, মিউজিক, কণ্ঠ, ছবি, HF
learning_pipeline/      আলাদা learning producer: retention + versioned publish
.github/workflows/
  learning.yml          research/analysis/cleanup/knowledge publish
  trigger_render.yml    শুধু video production/consumer
```

## চালানো
`.env.example` থেকে `.env` বানিয়ে `bash run.sh`। GitHub Actions-এ পুরো `.env` থাকে `APP_ENV` secret-এ।
লাগে: ffmpeg, Noto Bengali ফন্ট, Playwright Chromium। PixiJS প্রথমবার jsDelivr থেকে `vendor/`-এ নামে (বা `PIXI_JS=/path/pixi.min.js`)।

## কাজের ভাগ
- বিকেল ৪টা: `learning_pipeline.run` HF data pull → researcher → analyst → duplicate/low-value cleanup → `knowledge/manifest.json`, `knowledge/brief.json`, `knowledge/knowledge.json` এবং skills publish।
- রাত ৮টা: `video_engine` সর্বশেষ valid knowledge/skills read-only ভাবে নেয় → writer → asset_processing → PixiJS → video_render → judge → upload। Production learning data pull/push বা skill mutation করে না।
- Learning ব্যর্থ হলে আগের `last-known-good` snapshot এবং repo-র seed playbook/skills ব্যবহার করা হয়।
- হাতে learning চালানো: `PYTHONPATH=video_engine python -m learning_pipeline.run`

## LLM
- কণ্ঠ (TTS), অডিও/ভিডিও শোনা-দেখা: শুধু Gemini (কণ্ঠে edge-tts বিকল্প আছে)।
- Grok/Groq: লেখা ও ছবি; rpm ২০, প্রতি অনুরোধে ইনপুট ≤ ৮০০০ টোকেন (আন্দাজে গোনা)। বড় অনুরোধ Gemini-তে যায়।
- Groq key-এ প্রতি মিনিটে টোকেন-সীমাও ধরা হয় (`GROK_TPM`), তাই এক অনুরোধের ইনপুট তখন ৫৫০০-এর মতো।

## অন্যান্য
- নিজের ছবি: `video_engine/assets/characters|backgrounds|props/`
- নাটক: `natok/`, স্কিল: `skill/` (HF dataset)
- পুরনো embedded learning modules compatibility-এর জন্য রাখা আছে; schedule চালু হয় শুধু `learning_pipeline/` থেকে।

## দৃশ্যের ভেতরে কাজ (world ও interaction)
- scene_planner (একবার LLM) → timeline/timeline_validator.py (যাচাই, continuity) → stage.js (deterministic)
- ফোল্ডার: animation/, world/, interaction/, camera/, timeline/, qa/, tests/
- বস্তু: দরজা, চেয়ার, টেবিল, কাপ, বই, ফোন (কোডে আঁকা)। বন্ধ করতে `.env`-এ `SCENE_ACTIONS=0`
- স্কিল: HF dataset-এর `skills/` (প্রথম রানে skill_seeds/ থেকে তৈরি; আপনার বদল চাপা পড়ে না)
- ছবির উৎস/লাইসেন্স: HF `data/assets/`; ভিডিও যাচাই: job/qa_report.json
- পরীক্ষা: `cd video_engine && python -m unittest discover -s tests -t .`

## v24
- puppet.py: নতুন চরিত্র কোডে আঁকা হয় (সামনে, পাশে, পেছনে)। ভাণ্ডারে নিজের ছবি থাকলে সেটাই ব্যবহার হয় (শুধু সামনের দিক)।
- কড়া QA: action বাদ পড়া, অসম্পূর্ণ অবস্থা, পা পিছলানো, পথ না পাওয়া, আসবাব ভেদ → পরিকল্পক শুধরে আবার; তারপরও ব্যর্থ হলে ভিডিও বাতিল।

## v26: এক্সপ্লেইন ভিডিও
- ডিফল্ট `VIDEO_STYLE=explainer`: `explainer/writer.py` (বিষয় → সার্চ → স্ক্রিপ্ট → যাচাই) → `explainer/stage.js` (১২টা লেআউট × ঢোকার ধরন × নড়াচড়া × ইমোজি)।
- শেখা মূলত অন্যদের ভাইরাল ভিডিও থেকে (`VIRAL_MIN_VIEWS`); নিজের ২০টা ভিডিওর ফল জমলে সেটাও যোগ হয়।
- `natok/` ফোল্ডারে নাটক দিলে আগের মতো সেটাই বানানো হয়।

## v27: এজেন্টের নিজের অ্যানিমেশন
`explainer/animator.py`: বর্ণনা → কোড (`explainer/kit.js`-এর সরঞ্জাম দিয়ে) → চালিয়ে যাচাই → ছবি দেখে নম্বর → শুধরানো। পাস না করলে সাধারণ লেআউট। পাস করা কোড `animation_library/`-তে জমে (GitHub cache)।

## v29: SVG চরিত্র ও রেসিপি
- `.env`-এ `VIDEO_STYLE=natok` না দিলে চরিত্রের ইঞ্জিন চলে না।
- চরিত্র: `video_engine/assets/characters/<নাম>/front.svg, side.svg, back.svg` (গঠন `svg_puppet.py`-তে লেখা)। নমুনা: `rahim`, `goat`।
- কাজ: `animation/recipes/*.json` (eat, goat_pull, fishing, welding)। রেসিপি শুধু ডেটা।
- নতুন রেসিপি: `python recipe_lab.py "কাজের বর্ণনা"` → HF `assets/pending/actions/` → দেখে `assets/actions/`-এ সরান।
- যে কাজের রেসিপি নেই তার তালিকা: `animation/missing.json`।
- রেন্ডার পরীক্ষা (LLM ছাড়া): `python -m tests.demo_scene /tmp/demo`

## SVG (সব HF dataset-এ) ও লম্বা ভিডিও
- কোডের সাথে কোনো SVG নেই। HF dataset: `assets/characters/`, `assets/animal/`, `assets/props/`, `assets/scenes/`।
- মিল না থাকলে LLM নতুন পরিবেশ এঁকে `assets/pending/scenes/`-এ রাখে, সেই ভিডিওতেই ব্যবহার করে, পরেও করে। `assets/scenes/`-এ সরালে স্থায়ী।
- `VIDEO_SECONDS=240`, `LONG_VIDEO_AFTER=360`, `VIDEO_RATIO=9:16`, `SCENERY=svg` (`image` দিলে আগের ছবি)।

## চ্যানেল অ্যানালিটিক্স (learning)
- `data/own/analytics.json`-এ জমা হয়, সারাংশ Telegram-এ আসে। সেখান থেকে সার্চ-প্রশ্ন বানিয়ে অন্যদের ভালো রিল দেখা হয়।
- Google Cloud-এ YouTube Data API, YouTube Analytics API ও YouTube Reporting API চালু থাকতে হবে।

## v40: Unified Behavior System
- সব এসেট HF dataset-এর `assets/` থেকে; নতুন ফাইল দিলে পরের রানেই ব্যবহার হয়। ফাইল বানানোর নিয়ম: `ASSET_RULES.md`।
- `behaviors/`: registry (স্ক্যান), library (যাচাই), scheduler (অংশ-লক, sequence), export (এজেন্টের চরিত্র → pending)।
- HF ছাড়া পরীক্ষা: `ASSET_ROOT=/path/assets` (HF-এর `assets/` ফোল্ডারের মতো সাজানো)।

## v41: আগে প্ল্যান, পরে আঁকা
- সব দৃশ্যের ধাপ ([1] → [2] → [3]) আঁকার আগেই চূড়ান্ত ও যাচাই হয়; লগে ও `job/scene_plan.txt`-এ লেখা থাকে।
- যে কাজটা চলে না শুধু সেটা কারণসহ বাদ যায়, রান থামে না। আঁকার ধাপ শুধু প্ল্যান চালায়।
