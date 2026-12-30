"""পরিচালক এজেন্ট: বিষয় ঠিক করা, প্রয়োজনীয় শিক্ষা তুলে আনা, পরিকল্পনা, সংশোধন"""
import os, json, random, datetime
import calendar_info, assets
from tools import hf_tools as store
from learning import knowledge, strategy
from tools import audio_tools as voice
from llm import _llm

FORMATS = ("cutout",)     # একটাই ভিডিও ব্যবস্থা: ছবির চরিত্র + Remotion
TOONS = FORMATS
MODES = ("jokes_compilation", "explainer", "story", "poem", "skit", "motivation", "info")
MOODS = ("romantic", "sad", "motivational", "devotional", "story", "thriller", "funny")
CAMERAS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "static")
TRANSITIONS = ("cut", "flash", "blur", "fade")
EMOTIONS = tuple(voice.EMOTIONS)

SPEC_CUTOUT = """Return JSON with this exact shape (format "cutout": real pictures. Characters, places and props are IMAGES (PNG/JPG) that are cut out and
animated (breathing, talking, nodding, jumping, walking in), placed on a DIFFERENT background picture in each scene, with camera moves and time-of-day colour.
This is the best-looking format. Use the image assets listed under "asset_catalog" in the knowledge below whenever they fit (use their names exactly); when
nothing fits give "asset": null and write an English description so the engine generates a new picture):
{"title": Bangla curiosity-inducing title,
 "description": 2-3 Bangla sentences ending with a question for comments,
 "hashtags": [8 words, no #],
 "format": "cutout",
 "mood": one of %s,
 "narrator": "female" or "male",
 "music_intensity": "soft" or "medium",
 "target_seconds": number between 18 and 45,
 "audience_feeling": the one feeling the viewer should have,
 "share_trigger": why a viewer would share or tag a friend,
 "experiment": empty string, or one sentence naming what is deliberately new,
 "style_bible": English, one line: the art style every generated picture must share (e.g. "flat colourful 2D storybook illustration"),
 "characters": [2 or 3 objects: {"id": short lowercase ascii id, "name": Bangla name, "asset": catalog character name or null,
     "look": English: age, clothes with colours, hair, glasses or beard (needed when asset is null), "voice": "male" | "female" | "child" | "elder"}],
 "scenes": [8 to 14 objects, each one spoken line:
   {"speaker": a character id or "narrator",
    "narration_bn": ONE natural spoken Bangla sentence of 3 to 9 words (shown as caption),
    "speech_bn": same line written for text-to-speech (numbers spelled out, commas and "..." for pauses),
    "emotion": one of %s,
    "intensity": 0.1 to 1.0,
    "pause_after": 0 to 1.2 seconds,
    "shot": [ids of the characters visible in this scene, at most 3],
    "visual": English words: the place and what is happening,
    "background": {"asset": catalog background name or null, "prompt": English description of the empty place (used only when asset is null)},
    "props": [0 to 2 of {"asset": catalog prop name or null, "prompt": English object description, "u": 0-1 horizontal position, "scale": 0.1-1.5 height relative to a person}],
    "positions": optional {"<character id>": "left"|"center"|"right"},
    "angle": "wide" (shows the whole place) | "medium" | "close" (the FIRST scene is "wide"),
    "time": optional "day"|"dusk"|"night",
    "camera": one of %s,
    "emphasis": [1-2 exact words copied from narration_bn],
    "transition": one of %s}]}
The story must MOVE through at least 3 different places (different "background" in different scenes) unless it truly happens in one room; vary the angle almost every scene.
Make the dialogue feel human: short reactions, interruptions, a misunderstanding or running gag, and a last line that lands the twist.""" % (MOODS, EMOTIONS, CAMERAS, TRANSITIONS)

BRIEF = """You are the director of a Bangla vertical short-video channel. Decide what to make today.
Today is %s (Bangladesh). Upcoming occasions: %s. Currently trending video titles in Bangladesh: %s.
Our latest performance advice: %s. Past titles to avoid repeating: %s.
Think from the VIEWER's side: who scrolls past at night, what do they feel, what would they send to a friend?
Use an occasion only if it fits naturally within its window; otherwise pick an evergreen topic.
%s
Return JSON: {topic, angle (what makes it fresh), content_mode: one of %s, format: "cutout" (characters, places and props are pictures, cut out and animated, a different picture-background per scene; write every topic, poems and explainers too, as a short scene with characters),
target_seconds (18-45; shorter for jokes and sharp twists, longer for stories that need build-up),
occasion (string or ""), keywords [up to 5 short words], why_now}"""

def obj_json(prompt, parts=None, model=None, tries=3):
    """Gemini কখনো {..}-এর বদলে [{..}] ফেরত দেয়; তখন ভেতরের অবজেক্টটা নেওয়া, না মিললে আবার চেষ্টা"""
    last = None
    for _ in range(tries):
        r = _llm(prompt, parts=parts, model=model) if (parts or model) else _llm(prompt)
        if isinstance(r, list):
            ds = [x for x in r if isinstance(x, dict)]
            r = next((x for x in ds if "scenes" in x), ds[0] if ds else None)
        if isinstance(r, dict) and r:
            return r
        last = r
        print("Gemini JSON অবজেক্ট নয়, আবার চেষ্টা:", type(last).__name__)
    raise RuntimeError("Gemini বৈধ JSON অবজেক্ট দেয়নি")

def validate_toon(plan):
    chars, seen = [], set()
    for c in plan.get("characters", []):
        cid = "".join(ch for ch in str(c.get("id", "")).lower() if ch.isalnum())[:12]
        if cid and cid not in seen and cid != "narrator" and len(chars) < (6 if plan.get("natok") else 3):
            seen.add(cid)
            chars.append({"id": cid, "name": str(c.get("name", cid))[:30], "look": str(c.get("look", ""))[:300],
                          "voice": c.get("voice") if c.get("voice") in ("male", "female", "child", "elder") else "male",
                          "asset": (str(c.get("asset"))[:60] if c.get("asset") else None)})
    assert chars, "কোনো চরিত্র নেই"
    plan["characters"] = chars
    ids = [c["id"] for c in chars]
    nat = bool(plan.get("natok"))                      # নাটক: দৃশ্য ছাঁটা চলবে না, সংখ্যাও ছোট হতে পারে
    scenes = [s for s in plan["scenes"] if s.get("narration_bn")][:(90 if nat or strategy.long_target() else 14)]
    assert len(scenes) >= (2 if nat else 5), "খুব কম দৃশ্য"
    narrator_only = os.environ.get("VOICE_MODE", "narrator").lower() == "narrator"
    for s in scenes:
        original_speaker = s.get("speaker")
        s["speaker"] = "narrator" if narrator_only else (original_speaker if original_speaker in ids else "narrator")
        shot = [c for c in s.get("shot", []) if c in ids][:3]
        s["shot"] = shot or ([s["speaker"]] if s["speaker"] in ids else ids[:1])
        s["visual"] = str(s.get("visual", ""))[:80]
    return scenes

def validate(plan):
    assert plan.get("title") and isinstance(plan.get("scenes"), list)
    plan["format"] = "cutout"
    plan["voice_mode"] = "narrator" if os.environ.get("VOICE_MODE", "narrator").lower() == "narrator" else "dialogue"
    plan["mood"] = plan.get("mood") if plan.get("mood") in MOODS else "story"
    plan["narrator"] = plan.get("narrator") if plan.get("narrator") in ("female", "male") else "female"
    plan["music_intensity"] = plan.get("music_intensity") if plan.get("music_intensity") in ("soft", "medium") else "soft"
    plan["style_bible"] = str(plan.get("style_bible", ""))[:700]
    scenes = validate_toon(plan)
    ids = [c["id"] for c in plan["characters"]]
    for s in scenes:
        b = s.get("background")
        b = {"prompt": b} if isinstance(b, str) else (b if isinstance(b, dict) else {})
        s["background"] = {"asset": (str(b["asset"])[:60] if b.get("asset") else None), "prompt": (str(b.get("prompt") or s.get("visual") or "")[:240] or None)}
        props = []
        for pr in (s.get("props") or [])[:3]:
            if isinstance(pr, dict) and (pr.get("asset") or pr.get("prompt")):
                try:
                    props.append({"asset": (str(pr["asset"])[:60] if pr.get("asset") else None), "prompt": (str(pr["prompt"])[:160] if pr.get("prompt") else None),
                                  "u": min(max(float(pr.get("u", .8)), 0), 1), "scale": (min(max(float(pr["scale"]), .1), 3) if pr.get("scale") else None)})
                except (TypeError, ValueError):
                    pass
        s["props"] = props
        pos = s.get("positions")
        s["positions"] = {k: v for k, v in pos.items() if k in ids and v in ("left", "center", "right")} if isinstance(pos, dict) else {}
        s["time"] = s.get("time") if s.get("time") in ("day", "dusk", "night") else None
        s["angle"] = s.get("angle") if s.get("angle") in ("wide", "medium", "close") else None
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
        bubble = s.get("bubble") if isinstance(s.get("bubble"), dict) else None
        if bubble:
            actor = bubble.get("actor")
            text = " ".join(str(bubble.get("text") or "").split())
            s["bubble"] = {"actor": actor if actor in ids else (s["shot"][0] if s["shot"] else ids[0]), "text": text[:90]} if text else None
        else:
            s["bubble"] = None
    plan["scenes"] = scenes
    plan["hashtags"] = [str(t) for t in plan.get("hashtags", [])][:10]
    plan["lines"] = [s["narration_bn"] for s in scenes]
    return plan

def make_plan(titles, report, extra=None):
    today = datetime.date.today()
    explore = random.random() < 0.3      # ৩০% সময় ইচ্ছে করে নতুন কিছু পরীক্ষা
    advice = {k: report.get(k) for k in ("suggestions", "preferred_moods", "topic_ideas")}
    advice.update(extra or {})
    import svg_puppet
    if svg_puppet.cast_brief():                       # শুধু নিজের SVG চরিত্র
        advice["only_available_actors_use_no_others"] = svg_puppet.cast_brief()
    mode = ("EXPERIMENT DAY: do not just follow the playbook. Deliberately try something new (a different hook "
            "type, structure, emotion arc or angle) that a viewer would still enjoy." if explore else
            "Follow what is proven, but add one fresh twist of your own.")
    brief = obj_json(BRIEF % (
        today.isoformat() + " " + today.strftime("%A"),
        json.dumps(calendar_info.upcoming(today), ensure_ascii=False),
        json.dumps(knowledge.trending(), ensure_ascii=False), json.dumps(advice, ensure_ascii=False),
        json.dumps(titles[-40:], ensure_ascii=False), mode, MODES))
    brief["format"] = "cutout"
    spec = SPEC_CUTOUT
    lessons = knowledge.retrieve(brief)
    context = {"playbook_part": knowledge.playbook_for(brief), "similar_successful_videos_patterns": lessons,
               "owner_directives_and_variety_rules": extra or {}}
    draft = obj_json(
        "Write the full video plan for this brief, using the knowledge below as inspiration, not as a template. "
        + strategy.guide((extra or {}).get("creative_strategy")) + " "
        "Hook within the first 2 seconds, say only what is needed, make the middle build, end where the feeling "
        "is strongest, and plan the voice emotion scene by scene. Original only; never copy any script, song or "
        f"poem.\nBrief: {json.dumps(brief, ensure_ascii=False)}\nKnowledge: {json.dumps(context, ensure_ascii=False)}\n"
        + spec)
    try:   # দ্বিতীয় ধাপ: দর্শকের চোখে কঠোর বিচার ও পুনর্লিখন
        plan = obj_json(
            "Judge this draft as a viewer scrolling Shorts: is the hook strong in 2 seconds, is the length right "
            f"for the target ({brief.get('target_seconds')} s), is there a real twist, any cliche, any caption "
            "over 9 words, does the last line hit, is the emotion arc believable (gradual or sudden on purpose), "
            "do image prompts match the narration and stay consistent? Fix every weakness and return the improved "
            f"plan.\nDraft: {json.dumps(draft, ensure_ascii=False)}\n" + spec)
        plan = validate(plan)
    except Exception as e:
        print("সংশোধিত খসড়া চলেনি, প্রথমটা ব্যবহার হবে:", type(e).__name__)
        plan = validate(draft)
    if explore and not plan.get("experiment"):
        plan["experiment"] = "নতুন ধরনের পরীক্ষা"
    plan["brief"] = {k: brief.get(k) for k in ("topic", "content_mode", "occasion", "target_seconds", "why_now")}
    return plan

def revise(plan, issues, guide=None):
    new = obj_json(
        f"You are the director. The reviewer found these problems:\n{json.dumps(issues, ensure_ascii=False)}\n"
        f"Current plan:\n{json.dumps({k: plan[k] for k in plan if k not in ('lines', 'cutout', 'natok_text')}, ensure_ascii=False)}\n"
        f"Motion guide for camera/transition choices (pick by the emotion of the line):\n{(guide or '')[:3500]}\n"
        "Change ONLY the affected scenes and keep everything else identical so unchanged scenes need no "
        f"re-rendering.\n{SPEC_CUTOUT}")
    if plan.get("natok"):
        new["natok"] = plan["natok"]
    new = validate(new)
    if plan.get("cutout"):
        new["cutout"] = plan["cutout"]
    new["brief"] = plan.get("brief")
    if plan.get("natok"):
        import natok
        new = natok.lock(plan, new)
    return new


def proofread(plan):
    """বাংলা বানান/শব্দ/অর্থ যাচাই: ভুল শব্দ হলে TTS ভুল উচ্চারণ করে ও ক্যাপশন অদ্ভুত দেখায়।
    শুধু যে লাইনে সত্যিই ভুল আছে সেটা ঠিক করা হয়; ব্যর্থ হলে পরিকল্পনা অপরিবর্তিত থাকে।"""
    try:
        items = [{"i": i, "speaker": s.get("speaker"), "narration_bn": s["narration_bn"],
                  "speech_bn": s.get("speech_bn") or s["narration_bn"]} for i, s in enumerate(plan["scenes"])]
        res = _llm(
            "You are a strict native-Bangla copy editor for short videos. For each line: fix spelling mistakes, "
            "wrong or non-existent words (typos that change the meaning), grammar, unnatural phrasing and sentences "
            "that make no sense. Keep the meaning, tone, the speaker's personality and the length (within 2 words). "
            "Do NOT touch lines that are already correct. In speech_bn spell numbers out in words. Return JSON "
            '{"fixes": [{"i": integer, "narration_bn": string, "speech_bn": string, "reason": short Bangla}]} with '
            f"only the lines that need a change. Lines: {json.dumps(items, ensure_ascii=False)}")
        notes = []
        for f in res.get("fixes", []):
            i = f.get("i")
            if not isinstance(i, int) or not 0 <= i < len(plan["scenes"]):
                continue
            sc = plan["scenes"][i]
            new, old = str(f.get("narration_bn", "")).strip(), sc["narration_bn"]
            if not new or new == old or not 0.6 * len(old.split()) <= len(new.split()) <= 1.5 * len(old.split()) + 1:
                continue
            sc["narration_bn"] = new
            sc["speech_bn"] = str(f.get("speech_bn") or new).strip()
            sc["emphasis"] = [w for w in sc.get("emphasis", []) if w in new] or ([max(new.split(), key=len)] if new.split() else [])
            notes.append(f"দৃশ্য {i + 1}: «{old}» → «{new}» ({f.get('reason', '')})")
        if notes:
            plan["lines"] = [s["narration_bn"] for s in plan["scenes"]]
            plan["proofread"] = notes
            print("বানান-সংশোধন:", *notes, sep="\n  ")
    except Exception as e:
        print("প্রুফরিড চলেনি:", type(e).__name__)
    return plan
