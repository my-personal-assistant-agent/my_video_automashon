"""পরিচালক এজেন্ট: বিষয় ঠিক করা, প্রয়োজনীয় শিক্ষা তুলে আনা, পরিকল্পনা, নিজের রেন্ডার যাচাই, সংশোধন"""
import os, json, random, datetime, subprocess
import providers, store, knowledge, calendar_info, voice

FORMATS = ("explainer", "poem")
MODES = ("jokes_compilation", "explainer", "story", "poem", "skit", "motivation", "info")
MOODS = ("romantic", "sad", "motivational", "devotional", "story", "thriller", "funny")
CAMERAS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "static")
TRANSITIONS = ("cut", "flash", "blur", "fade")
EMOTIONS = tuple(voice.EMOTIONS)

SPEC = """Return JSON with this exact shape:
{"title": Bangla curiosity-inducing title,
 "description": 2-3 Bangla sentences ending with a question for comments,
 "hashtags": [8 words, no #],
 "format": "explainer" or "poem" (poem = one mood piece with word-by-word text; everything else = explainer),
 "mood": one of %s,
 "narrator": "female" or "male",
 "music_intensity": "soft" or "medium" (soft by default; music must never fight the voice),
 "target_seconds": number between 18 and 45,
 "audience_feeling": the one feeling the viewer should have,
 "share_trigger": why a viewer would share, comment or tag a friend,
 "experiment": empty string, or one sentence naming what is deliberately new in this video,
 "style_bible": English. The recurring character(s) in detail (age, clothes, hair, colours), palette and art style. Prepended to EVERY image prompt,
 "scenes": [6 to 12 objects, each:
   {"narration_bn": ONE natural spoken Bangla sentence of 4 to 9 words (shown as caption),
    "speech_bn": same sentence written for a text-to-speech voice: numbers spelled out in words, commas and
      "..." where the speaker should pause, correct spelling, no emoji,
    "emotion": one of %s,
    "intensity": 0.1 to 1.0 (rise gradually across neighbouring scenes for a slow build; jump for a sudden shock),
    "pause_after": 0 to 1.2 seconds of silence after the line (use longer pauses before a twist),
    "image_prompt_en": what is visible in this scene only, vertical 9:16, no text in the image,
    "image_prompt_end_en": optional; the same scene after a change (broken -> fixed), shown as a crossfade,
    "image_ref": optional integer; reuse the picture of that earlier scene index,
    "emphasis": [1-2 exact words copied from narration_bn],
    "camera": one of %s, "transition": one of %s}]}""" % (MOODS, EMOTIONS, CAMERAS, TRANSITIONS)

BRIEF = """You are the director of a Bangla vertical short-video channel. Decide what to make today.
Today is %s (Bangladesh). Upcoming occasions: %s. Currently trending video titles in Bangladesh: %s.
Our latest performance advice: %s. Past titles to avoid repeating: %s.
Think from the VIEWER's side: who scrolls past at night, what do they feel, what would they send to a friend?
Use an occasion only if it fits naturally within its window; otherwise pick an evergreen topic.
%s
Return JSON: {topic, angle (what makes it fresh), content_mode: one of %s, format: "explainer" or "poem",
target_seconds (18-45; shorter for jokes and sharp twists, longer for stories that need build-up),
occasion (string or ""), keywords [up to 5 short words], why_now}"""

def validate(plan):
    assert plan.get("title") and isinstance(plan.get("scenes"), list)
    plan["format"] = plan.get("format") if plan.get("format") in FORMATS else "explainer"
    plan["mood"] = plan.get("mood") if plan.get("mood") in MOODS else "story"
    plan["narrator"] = plan.get("narrator") if plan.get("narrator") in ("female", "male") else "female"
    plan["music_intensity"] = plan.get("music_intensity") if plan.get("music_intensity") in ("soft", "medium") else "soft"
    plan["style_bible"] = str(plan.get("style_bible", ""))[:700]
    scenes = [s for s in plan["scenes"] if s.get("narration_bn") and s.get("image_prompt_en")][:12]
    assert len(scenes) >= 4, "খুব কম দৃশ্য"
    for i, s in enumerate(scenes):
        s["camera"] = s.get("camera") if s.get("camera") in CAMERAS else "zoom_in"
        s["transition"] = s.get("transition") if s.get("transition") in TRANSITIONS else "cut"
        s["emotion"] = s.get("emotion") if s.get("emotion") in EMOTIONS else "neutral"
        try:
            s["intensity"] = min(max(float(s.get("intensity", 0.5)), 0.1), 1.0)
            s["pause_after"] = min(max(float(s.get("pause_after", 0.35)), 0.0), 1.2)
        except (TypeError, ValueError):
            s["intensity"], s["pause_after"] = 0.5, 0.35
        s["emphasis"] = [w for w in s.get("emphasis", []) if w in s["narration_bn"]][:2]
        ref = s.get("image_ref")
        s["image_ref"] = ref if isinstance(ref, int) and 0 <= ref < i else None
        if s["image_ref"] is not None:
            s.pop("image_prompt_end_en", None)
    plan["scenes"] = scenes
    plan["hashtags"] = [str(t) for t in plan.get("hashtags", [])][:10]
    plan["lines"] = [s["narration_bn"] for s in scenes]
    return plan

def make_plan(titles, report):
    today = datetime.date.today()
    explore = random.random() < 0.3      # ৩০% সময় ইচ্ছে করে নতুন কিছু পরীক্ষা
    advice = {k: report.get(k) for k in ("suggestions", "preferred_moods", "topic_ideas")}
    mode = ("EXPERIMENT DAY: do not just follow the playbook. Deliberately try something new (a different hook "
            "type, structure, emotion arc or angle) that a viewer would still enjoy." if explore else
            "Follow what is proven, but add one fresh twist of your own.")
    brief = providers.gemini_json(BRIEF % (
        today.isoformat() + " " + today.strftime("%A"),
        json.dumps(calendar_info.upcoming(today), ensure_ascii=False),
        json.dumps(knowledge.trending(), ensure_ascii=False), json.dumps(advice, ensure_ascii=False),
        json.dumps(titles[-40:], ensure_ascii=False), mode, MODES))
    lessons = knowledge.retrieve(brief)
    context = {"playbook_part": knowledge.playbook_for(brief), "similar_successful_videos_patterns": lessons}
    draft = providers.gemini_json(
        "Write the full video plan for this brief, using the knowledge below as inspiration, not as a template. "
        "Hook within the first 2 seconds, say only what is needed, make the middle build, end where the feeling "
        "is strongest, and plan the voice emotion scene by scene. Original only; never copy any script, song or "
        f"poem.\nBrief: {json.dumps(brief, ensure_ascii=False)}\nKnowledge: {json.dumps(context, ensure_ascii=False)}\n"
        + SPEC)
    try:   # দ্বিতীয় ধাপ: দর্শকের চোখে কঠোর বিচার ও পুনর্লিখন
        plan = providers.gemini_json(
            "Judge this draft as a viewer scrolling Shorts: is the hook strong in 2 seconds, is the length right "
            f"for the target ({brief.get('target_seconds')} s), is there a real twist, any cliche, any caption "
            "over 9 words, does the last line hit, is the emotion arc believable (gradual or sudden on purpose), "
            "do image prompts match the narration and stay consistent? Fix every weakness and return the improved "
            f"plan.\nDraft: {json.dumps(draft, ensure_ascii=False)}\n" + SPEC)
        plan = validate(plan)
    except Exception as e:
        print("সংশোধিত খসড়া চলেনি, প্রথমটা ব্যবহার হবে:", type(e).__name__)
        plan = validate(draft)
    if explore and not plan.get("experiment"):
        plan["experiment"] = "নতুন ধরনের পরীক্ষা"
    plan["brief"] = {k: brief.get(k) for k in ("topic", "content_mode", "occasion", "target_seconds", "why_now")}
    return plan

def frames(clips, folder):
    out = []
    for i, clip in enumerate(clips):
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                             "-of", "csv=p=0", clip], text=True))
        path = os.path.join(folder, f"review_{i}.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{dur * 0.6:.2f}", "-i", clip,
                        "-frames:v", "1", "-vf", "scale=320:-1", "-q:v", "5", path], check=True)
        out.append(path)
    return out

def review(plan, clips, folder, total_seconds):
    parts = []
    for i, path in enumerate(frames(clips, folder)):
        sc = plan["scenes"][i]
        parts += [{"text": f"Scene {i} ({sc['emotion']} {sc['intensity']}): \"{sc['narration_bn']}\""},
                  providers.image_part(path)]
    return providers.gemini_json(
        "You are the strict quality reviewer of a Bangla vertical short video. Above are frames from each scene "
        f"with narration and planned voice emotion. Total length: {total_seconds:.0f} s, target: "
        f"{plan.get('brief', {}).get('target_seconds')} s. Check: pictures match narration; character and style "
        "consistent; caption area clear; frames interesting; nothing broken or distorted (hands, faces, garbled "
        "text); the sequence builds to the twist; pacing and length right; emotion plan believable. "
        "Return JSON: {score: 1-10, approved: true only if score >= 7, issues: [{scene: integer, problem: string, "
        "fix: string}]}. Only list real, fixable problems.", parts=parts, model=providers.vision_model())

def revise(plan, issues):
    new = providers.gemini_json(
        f"You are the director. The reviewer found these problems:\n{json.dumps(issues, ensure_ascii=False)}\n"
        f"Current plan:\n{json.dumps({k: plan[k] for k in plan if k != 'lines'}, ensure_ascii=False)}\n"
        "Change ONLY the affected scenes and keep everything else identical so unchanged scenes need no "
        f"re-rendering.\n{SPEC}")
    new = validate(new)
    new["brief"] = plan.get("brief")
    return new
