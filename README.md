# বাংলা শর্টস ভিডিও ইঞ্জিন (v21)

একটাই ভিডিও ব্যবস্থা: ছবির চরিত্র/ব্যাকগ্রাউন্ড → PixiJS অ্যানিমেশন → mp4। সব এজেন্ট LangGraph `StateGraph` (ReAct নয়)।

```
video_engine/
  director_graph.py     পরিচালক গ্রাফ (প্রবেশপথ)
  asset_processing.py   গ্রাফ: source → cut_background → crop_resize → pose → segment → rig → sprite_sheet → export
  video_shuter.py       গ্রাফ: direct → timeline → shoot → verify
  data_manager.py       গ্রাফ: HF থেকে সব ডেটা আনা (শুরুতে), দরকারি ডেটা সেভ (শেষে)
  researcher.py         গ্রাফ: own_videos → public_viral → study → profile (শুধু বিকেল ৪টা)
  analyst.py            গ্রাফ: load → sort_own → sort_public → brief
  writer.py             গ্রাফ: outline → dialogue → check (Groq gpt-oss-120b)
  stage.js              PixiJS মঞ্চ (video_shuter চালায়)
  video_render.py       গ্রাফ: voice_track → join_video → mix_master → finalize
  llm.py                _llm(): Gemini + Grok/Groq, গতিসীমা
  agent.py natok.py design.py judge.py compliance.py    পরিকল্পনা ও যাচাই
  assets.py motion.py sfx.py job.py
  tools/                আপলোড, রিপোর্ট, মিউজিক, কণ্ঠ, ছবি, HF
  learning/             লার্নিং লুপ
```

## চালানো
`.env.example` থেকে `.env` বানিয়ে `bash run.sh`। GitHub Actions-এ পুরো `.env` থাকে `APP_ENV` secret-এ।
লাগে: ffmpeg, Noto Bengali ফন্ট, Playwright Chromium। PixiJS প্রথমবার jsDelivr থেকে `vendor/`-এ নামে (বা `PIXI_JS=/path/pixi.min.js`)।

## কাজের ভাগ
- বিকেল ৪টা: data_manager (আনা) → researcher → ফল যাচাই → analyst → data_manager (সেভ)
- রাত ৮টা: data_manager → writer (natok/ এ নিজের নাটক থাকলে সেটাই) → asset_processing (রিগ) → video_shuter → video_render → judge → আপলোড → data_manager
- হাতে চালানো: `MODE=research FORCE_RESEARCH=1 bash run.sh`

## LLM
- কণ্ঠ (TTS), অডিও/ভিডিও শোনা-দেখা: শুধু Gemini (কণ্ঠে edge-tts বিকল্প আছে)।
- Grok/Groq: লেখা ও ছবি; rpm ২০, প্রতি অনুরোধে ইনপুট ≤ ৮০০০ টোকেন (আন্দাজে গোনা)। বড় অনুরোধ Gemini-তে যায়।
- Groq key-এ প্রতি মিনিটে টোকেন-সীমাও ধরা হয় (`GROK_TPM`), তাই এক অনুরোধের ইনপুট তখন ৫৫০০-এর মতো।

## অন্যান্য
- নিজের ছবি: `video_engine/assets/characters|backgrounds|props/`
- নাটক: `natok/`, স্কিল: `skill/` (HF dataset)
- শুধু লার্নিং লুপ: `cd video_engine && python -m learning.loop`

## দৃশ্যের ভেতরে কাজ (world ও interaction)
- scene_planner (একবার LLM) → timeline/timeline_validator.py (যাচাই, continuity) → stage.js (deterministic)
- ফোল্ডার: animation/, world/, interaction/, camera/, timeline/, qa/, tests/
- বস্তু: দরজা, চেয়ার, টেবিল, কাপ, বই, ফোন (কোডে আঁকা)। বন্ধ করতে `.env`-এ `SCENE_ACTIONS=0`
- স্কিল: HF dataset-এর `skills/` (প্রথম রানে skill_seeds/ থেকে তৈরি; আপনার বদল চাপা পড়ে না)
- ছবির উৎস/লাইসেন্স: HF `data/assets/`; ভিডিও যাচাই: job/qa_report.json
- পরীক্ষা: `cd video_engine && python -m unittest discover -s tests -t .`
- ডেমো দৃশ্য: `python -m tests.demo_scene demo_out`

## v24
- puppet.py: নতুন চরিত্র কোডে আঁকা হয় (সামনে, পাশে, পেছনে)। ভাণ্ডারে নিজের ছবি থাকলে সেটাই ব্যবহার হয় (শুধু সামনের দিক)।
- কড়া QA: action বাদ পড়া, অসম্পূর্ণ অবস্থা, পা পিছলানো, পথ না পাওয়া, আসবাব ভেদ → পরিকল্পক শুধরে আবার; তারপরও ব্যর্থ হলে ভিডিও বাতিল।
