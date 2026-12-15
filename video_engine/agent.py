"""পরিচালক এজেন্ট: পরিকল্পনা লেখা, নিজের রেন্ডার দেখে সমালোচনা করা, আর সংশোধন"""
import os, json, subprocess
import providers, store

BASE = os.path.dirname(os.path.abspath(__file__))
FORMATS = ("explainer", "poem")
MOODS = ("romantic", "sad", "motivational", "devotional", "story")
CAMERAS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "static")
TRANSITIONS = ("cut", "flash", "blur", "fade")
ENERGIES = ("calm", "normal", "lively")

SPEC = """Return JSON with this exact shape:
{"title": Bangla curiosity-inducing title,
 "description": 2-3 Bangla sentences ending with a question for comments,
 "hashtags": [8 words, no #],
 "format": "explainer" or "poem",
 "mood": one of %s,
 "energy": one of %s (how the narrator sounds),
 "style_bible": English. The recurring character(s) described in detail (age, clothes, hair, colours) and the
   colour palette and art style. It is prepended to EVERY image prompt so the look stays consistent,
 "scenes": [6 to 12 objects, 25 to 40 seconds in total, each:
   {"narration_bn": ONE natural spoken Bangla sentence of 4 to 9 words,
    "image_prompt_en": what is visible in this scene only, vertical 9:16, no text in the image,
    "image_prompt_end_en": optional; the same scene after a change (broken -> fixed) shown as a crossfade,
    "image_ref": optional integer; reuse the picture of that earlier scene index instead of a new one,
    "emphasis": [1-2 exact words copied from narration_bn to highlight],
    "camera": one of %s, "transition": one of %s}]}""" % (MOODS, ENERGIES, CAMERAS, TRANSITIONS)

def playbook():
    try:
        if store.enabled():
            return store.get("knowledge/playbook.json")
    except Exception as e:
        print("playbook পড়া যায়নি:", type(e).__name__)
    with open(os.path.join(BASE, "seed_playbook.json"), encoding="utf-8") as f:
        return json.load(f)

def validate(plan):
    """এজেন্টের লেখা পরিকল্পনা যাচাই; ভুল হলে ঠিক করে বা বাতিল করে"""
    assert plan.get("title") and isinstance(plan.get("scenes"), list)
    plan["format"] = plan.get("format") if plan.get("format") in FORMATS else "explainer"
    plan["mood"] = plan.get("mood") if plan.get("mood") in MOODS else "story"
    plan["energy"] = plan.get("energy") if plan.get("energy") in ENERGIES else "normal"
    plan["style_bible"] = str(plan.get("style_bible", ""))[:700]
    scenes = [s for s in plan["scenes"] if s.get("narration_bn") and s.get("image_prompt_en")][:12]
    assert len(scenes) >= 4, "খুব কম দৃশ্য"
    for i, s in enumerate(scenes):
        s["camera"] = s.get("camera") if s.get("camera") in CAMERAS else "zoom_in"
        s["transition"] = s.get("transition") if s.get("transition") in TRANSITIONS else "cut"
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
    advice = {k: report.get(k) for k in ("suggestions", "preferred_moods", "topic_ideas")}
    brief = ("You are the director of a Bangla vertical short-video channel. You study what works on "
             "Shorts, Reels and TikTok and then plan one new video. Your playbook (distilled from videos "
             "that performed well and from our own results):\n" + json.dumps(playbook(), ensure_ascii=False) +
             "\nAdvice from our latest performance report:\n" + json.dumps(advice, ensure_ascii=False) +
             f"\nAvoid repeating these past titles: {titles[-40:]}\n"
             "Choose the format that suits a fresh topic, keep it original, concrete and emotionally true. "
             "Never quote or imitate an existing script, song or poem.\n" + SPEC)
    draft = providers.gemini_json(brief)
    try:   # দ্বিতীয় ধাপ: নিজের খসড়াকে কঠোর দর্শকের চোখে বিচার করে আবার লেখে
        plan = providers.gemini_json(
            "Judge this draft as a viewer scrolling Shorts. Is the hook strong in 2 seconds, is there a "
            "pattern and a real twist, any cliches, any line over 9 words, does the last line hit, do the "
            "image prompts match the narration and stay consistent? Fix every weakness and return the "
            f"improved plan.\nDraft: {json.dumps(draft, ensure_ascii=False)}\n{SPEC}")
        return validate(plan)
    except Exception as e:
        print("সংশোধিত খসড়া চলেনি, প্রথমটা ব্যবহার হবে:", type(e).__name__)
        return validate(draft)

def frames(clips, folder):
    """প্রতিটা দৃশ্যের মাঝখান থেকে একটা ছোট ফ্রেম"""
    out = []
    for i, clip in enumerate(clips):
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                             "-of", "csv=p=0", clip], text=True))
        path = os.path.join(folder, f"review_{i}.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{dur * 0.6:.2f}", "-i", clip,
                        "-frames:v", "1", "-vf", "scale=320:-1", "-q:v", "5", path], check=True)
        out.append(path)
    return out

def review(plan, clips, folder):
    """এজেন্ট নিজের রেন্ডার করা ফ্রেম দেখে মান যাচাই করে"""
    parts = []
    for i, path in enumerate(frames(clips, folder)):
        parts += [{"text": f"Scene {i}: \"{plan['scenes'][i]['narration_bn']}\""}, providers.image_part(path)]
    return providers.gemini_json(
        "You are the quality reviewer of a Bangla vertical short video. Above are frames from each scene "
        "with its narration. Check: do the pictures match the narration, is the character and style "
        "consistent, is the caption area clear, is each frame visually interesting, is there anything "
        "broken or distorted (hands, faces, garbled text), does the sequence build to the twist? "
        "Be strict but fair. Return JSON: {score: 1-10, approved: true only if score >= 7, "
        "issues: [{scene: integer, problem: string, fix: string}]}. Only list real, fixable problems.",
        parts=parts, model=providers.vision_model())

def revise(plan, issues):
    new = providers.gemini_json(
        "You are the director. The reviewer found these problems in your video plan:\n"
        f"{json.dumps(issues, ensure_ascii=False)}\nCurrent plan:\n{json.dumps({k: plan[k] for k in plan if k != 'lines'}, ensure_ascii=False)}\n"
        "Change ONLY the affected scenes (new image prompts, narration, camera) and keep everything "
        f"else identical so unchanged scenes need no re-rendering.\n{SPEC}")
    return validate(new)
