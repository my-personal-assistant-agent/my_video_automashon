# বাংলা শর্টস ভিডিও ইঞ্জিন (v42)

একটাই ভিডিও ব্যবস্থা: ছবির চরিত্র/ব্যাকগ্রাউন্ড → Remotion অ্যানিমেশন → mp4। সব এজেন্ট LangGraph `StateGraph` (ReAct নয়)।

```
video_engine/
  director_graph.py     পরিচালক গ্রাফ (প্রবেশপথ)
  behaviors/            HF assets স্ক্যান, action/effect যাচাই, অংশ-লক, এজেন্টের চরিত্র → pending
  asset_processing.py   গ্রাফ: source → cut_background → crop_resize → pose → segment → rig → sprite_sheet → export
  video_shuter.py       গ্রাফ: direct → timeline → shoot → verify
  data_manager.py       learning workflow-এর data storage helper
  researcher.py         learning workflow: own_videos → public_viral → study → profile
  analyst.py             learning workflow: load → sort_own → sort_public → brief
  writer.py             গ্রাফ: outline → dialogue → check (Groq gpt-oss-120b)
  stage.js, scene_graph.js  মঞ্চের হিসাব (কে কোথায়)
  motion_spec.py        এজেন্টের Remotion মোশন: বিকল্প ও যাচাই
  remotion/             React কম্পোনেন্ট: দৃশ্য, ক্যাপশন, মোশন (remotion_render.py চালায়)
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
লাগে: ffmpeg, Noto Bengali ফন্ট, Playwright Chromium, Node.js 18+। Remotion প্রথমবার `npm install` ও নিজের headless ব্রাউজার নামায়।
ঐচ্ছিক সেটিং: `REMOTION_CONCURRENCY` (ডিফল্ট ১), `REMOTION_BROWSER=/path/chrome-headless-shell`।
লাইসেন্স: Remotion ব্যক্তি ও ৩ জন পর্যন্ত প্রতিষ্ঠানের জন্য ফ্রি; বড় প্রতিষ্ঠানের company license লাগে (remotion.dev/license)।

## কাজের ভাগ
- বিকেল ৪টা: `learning_pipeline.run` HF data pull → researcher → analyst → duplicate/low-value cleanup → `knowledge/manifest.json`, `knowledge/brief.json`, `knowledge/knowledge.json` এবং skills publish।
- রাত ৮টা: `video_engine` সর্বশেষ valid knowledge/skills read-only ভাবে নেয় → writer → asset_processing → Remotion → video_render → judge → upload। Production learning data pull/push বা skill mutation করে না।
- Learning ব্যর্থ হলে আগের `last-known-good` snapshot এবং repo-র seed playbook/skills ব্যবহার করা হয়।
- হাতে learning চালানো: `PYTHONPATH=video_engine python -m learning_pipeline.run`

## LLM
- কণ্ঠ (TTS), অডিও/ভিডিও শোনা-দেখা: শুধু Gemini (কণ্ঠে edge-tts বিকল্প আছে)।
- Grok/Groq: লেখা ও ছবি; rpm ২০, প্রতি অনুরোধে ইনপুট ≤ ৮০০০ টোকেন (আন্দাজে গোনা)। বড় অনুরোধ Gemini-তে যায়।
- Groq key-এ প্রতি মিনিটে টোকেন-সীমাও ধরা হয় (`GROK_TPM`), তাই এক অনুরোধের ইনপুট তখন ৫৫০০-এর মতো।

## অন্যান্য
- নিজের এসেট: HF dataset-এর `assets/` (নিচে "এসেট" অংশ)
- নাটক: `natok/`, স্কিল: `skill/` (HF dataset)
- পুরনো embedded learning modules compatibility-এর জন্য রাখা আছে; schedule চালু হয় শুধু `learning_pipeline/` থেকে।

## দৃশ্যের ভেতরে কাজ (world ও interaction)
- scene_planner (একবার LLM) → timeline/timeline_validator.py (যাচাই, continuity) → stage.js (deterministic)
- ফোল্ডার: animation/, world/, interaction/, camera/, timeline/, qa/, tests/
- বস্তু: দরজা, চেয়ার, টেবিল, কাপ, বই, ফোন (কোডে আঁকা)। বন্ধ করতে `.env`-এ `SCENE_ACTIONS=0`
- স্কিল: HF dataset-এর `skills/` (প্রথম রানে skill_seeds/ থেকে তৈরি; আপনার বদল চাপা পড়ে না)
- ছবির উৎস/লাইসেন্স: HF `data/assets/`; ভিডিও যাচাই: job/qa_report.json
- পরীক্ষা: `cd video_engine && python -m unittest discover -s tests -t .`

## চরিত্র
- নিজের SVG চরিত্র থাকলে গল্পের চরিত্রে তারাই অভিনয় করে; না থাকলে puppet.py আঁকে এবং `assets/pending/characters/`-এ রাখে।

## v26: এক্সপ্লেইন ভিডিও
- ডিফল্ট `VIDEO_STYLE=explainer`: `explainer/writer.py` (বিষয় → সার্চ → স্ক্রিপ্ট → যাচাই) → `explainer/stage.js` (১২টা লেআউট × ঢোকার ধরন × নড়াচড়া × ইমোজি)।
- শেখা মূলত অন্যদের ভাইরাল ভিডিও থেকে (`VIRAL_MIN_VIEWS`); নিজের ২০টা ভিডিওর ফল জমলে সেটাও যোগ হয়।
- `natok/` ফোল্ডারে নাটক দিলে আগের মতো সেটাই বানানো হয়।

## v27: এজেন্টের নিজের অ্যানিমেশন
`explainer/animator.py`: বর্ণনা → কোড (`explainer/kit.js`-এর সরঞ্জাম দিয়ে) → চালিয়ে যাচাই → ছবি দেখে নম্বর → শুধরানো। পাস না করলে সাধারণ লেআউট। পাস করা কোড `animation_library/`-তে জমে (GitHub cache)।

## কাজ (action) ও রেসিপি
- `.env`-এ `VIDEO_STYLE=natok` না দিলে চরিত্রের ইঞ্জিন চলে না।
- রেপোর মূল রেসিপি: `animation/recipes/*.json`; HF `assets/actions/`-এ একই নাম থাকলে সেটাই চলে।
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

## এসেট (ডেটাবেস = HF dataset)
| ফোল্ডার | কী থাকে |
|---|---|
| `assets/characters/<নাম>.svg` | মানুষ/রোবট: সব দিক + নিজস্ব action ও effect এক ফাইলে |
| `assets/animal/<নাম>.svg` | পশু ও পাখি (`goat.svg`, `goat_2.svg`) |
| `assets/props/` | গাছ ও অন্য জিনিস |
| `assets/scenes/` | পরিবেশ |
| `assets/actions/`, `assets/effects/` | সবার জন্য কাজ ও ইফেক্ট (JSON) |
| `assets/pending/...` | এজেন্টের তৈরি; উপরের ফোল্ডারে সরালে স্থায়ী |

- নতুন ফাইল দিলে পরের রানেই ব্যবহার হয়। বানানোর পুরো নিয়ম: `ASSET_RULES.md`।
- HF ছাড়া পরীক্ষা: `ASSET_ROOT=/path/assets`।

## রান যেভাবে চলে: আগে প্ল্যান, পরে আঁকা
1. প্রতিটি দৃশ্য আঁকার আগেই বানিয়ে যাচাই হয়; ভুল থাকলে LLM একবার শুধরায় (`STRICT_ACTIONS=0` দিলে এই ধাপ নেই)।
2. তাতেও না হলে শুধু ভাঙা কাজটা কারণসহ বাদ যায়।
3. ধাপগুলো ([1] → [2] → [3]) লগে ও `job/scene_plan.txt`-এ লেখা হয়, তারপর শুধু আঁকা হয়।

## লগ পড়া
| লগে লেখা | মানে | করণীয় |
|---|---|---|
| `বাদ: ... কারণ:` | ওই কাজটা ভিডিওতে নেই, রান চলছে | কারণ দেখে ফাইল/গল্প ঠিক করুন |
| `action বাদ: <নাম> [...]` | HF-এর ওই action ফাইলের গঠন ভুল | `ASSET_RULES.md` মিলিয়ে ফাইল ঠিক করুন |
| `রেসিপি নেই, বাদ` | পরিকল্পক এমন কাজ চেয়েছে যা নেই | চাইলে `recipe_lab.py` দিয়ে বানান |
| `পরিবেশের ... ভুল` | SVG-র `data-ground`/`data-person` সীমার বাইরে | ফাইলে ঠিক করুন; রান নিজে স্বাভাবিক মান নেয় |
| `⚠️ একটা কাজ ৩ বার চেষ্টার পরও শেষ হয়নি` | আগের ভিডিওর কাজটি বাতিল হয়েছে | আগের লগের ত্রুটি দেখুন |

## পরিবর্তন
- v42: পরিবেশের ভুল মাপে (`data-person="0"`) রান থামা বন্ধ; একটা দৃশ্যের হিসাব ভাঙলেও রান চলে; সবার-জন্য পশু-পাখির action-এ `neck`, `body`, `wing` নাড়ানো যায়; থামলে লগে পুরো traceback।
- v41: আগে প্ল্যান, পরে আঁকা; ইচ্ছাকৃত লাফকে ভুল ধরা বন্ধ।
- v40: Unified Behavior System, HF `assets/` থেকে সব এসেট।

## v44: Studio (এজেন্ট JSON দিয়ে পরিচালনা করে)
`video_engine/studio/`: খোঁজার টুল, শট JSON, অডিও-আগে, যাচাই, প্রিভিউ, HTML টাইমলাইন, ফাইনাল রেন্ডার। নিয়ম: `studio/AGENT.md`, `ACTION_RULES.md`।
```bash
cd video_engine
python -m studio demo search '{"query": "village", "kind": "scene"}'
python -m studio demo set_story @story.json
python -m studio demo agent "রহিম আর ছাগলের ৩০ সেকেন্ডের মজার গল্প"   # ভেতরের এজেন্ট (LLM key লাগে)
```
বাইরের এজেন্টকে (Claude Code ইত্যাদি) `studio/AGENT.md` পড়তে দিলে সে একই CLI টুল চালাবে। ফল: `video_engine/studio_projects/<নাম>/`।
দৈনিক স্বয়ংক্রিয় পাইপলাইন (`director_graph.py`) আগের মতোই; studio আলাদা।
