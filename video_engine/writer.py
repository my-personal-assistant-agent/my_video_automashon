"""নাট্যকার এজেন্ট (LangGraph): Groq ফ্রি API-র ChatGPT ওপেন মডেল (openai/gpt-oss-120b) দিয়ে নাটক লেখে।

outline (গল্প + চরিত্র) → dialogue (দৃশ্য ও সংলাপ) → check ─(ত্রুটি, একবার)→ dialogue
ফ্রি সীমা ছোট (মিনিটে ~৮০০০ টোকেন), তাই দুই ভাগে ছোট অনুরোধ।
"""
import json, time, datetime
from typing import TypedDict
import agent, assets, calendar_info, data_manager as dm
from learning import skills, strategy, knowledge
from llm import _llm, _grok, grok_keys, estimate_tokens
from tools.net import safe

def available():
    return bool(grok_keys()) and all(k.startswith("gsk_") for k in grok_keys())

PART = 12                       # এক অনুরোধে সর্বোচ্চ দৃশ্য (ফ্রি সীমার ভেতরে থাকতে)

def scene_count():
    return round(strategy.target_seconds() / 5)        # প্রতি দৃশ্য ~৫ সেকেন্ড (~১১ শব্দ + বিরতি)

def ask(prompt):
    if not available():                                # Groq key নেই: Gemini
        return _llm(prompt)
    for attempt in range(3):
        try:
            return json.loads(_grok(prompt, None, True))
        except (RuntimeError, ValueError) as e:
            if attempt == 2:
                print("নাট্যকার: Groq ব্যর্থ, Gemini দিয়ে:", safe(e)[:100])
                return _llm(prompt)
            print("নাট্যকার: আবার চেষ্টা,", safe(e)[:100])
            time.sleep(61)                                  # প্রতি-মিনিটের সীমা পার হওয়া

def trim(data, limit):
    text = json.dumps(data, ensure_ascii=False)
    while estimate_tokens(text) > limit and len(text) > 200:
        text = text[:int(len(text) * .85)]
    return text

class S(TypedDict, total=False):
    titles: list; extra: dict; outline: dict; plan: dict; problem: str; tries: int

def outline(s):
    today = datetime.date.today()
    names = [{k: a.get(k) for k in ("name", "kind", "look")} for a in assets.brief() if a["kind"] == "character"]
    import svg_puppet
    cast = svg_puppet.cast_brief()
    only = ("THE ONLY ACTORS AVAILABLE (use no other people or animals; use each id and name exactly; write the story to fit them; "
            "you may add \"outfit\" to a character, only if its outfits list is not empty: a name from that list, or \"top+bottom\" "
            "with top shirt|tshirt|panjabi and bottom pant|pajama|lungi|sari, colour optional like panjabi:#2f8a62+lungi): "
            f"{json.dumps(cast, ensure_ascii=False)}\n" if cast else "")
    out = ask(only +
        f"You are a Bangla natok (drama) writer for vertical videos of about {strategy.target_seconds()} seconds. Invent ONE original story; never copy an existing "
        "script, song or poem. Use the analysis of our audience. "
        + (f"Also return beats: a list of exactly {-(-scene_count() // PART)} short English summaries, one for each consecutive part of the story, "
           "each with its own new event so that the story keeps moving. " if strategy.long_target() else "")
        + "Return JSON: {title (Bangla, curiosity), topic, "
        "story (5 sentences: hook in first 2 seconds, conflict, escalation, twist, payoff), mood (one of " + ", ".join(agent.MOODS) + "), "
        "description (2 Bangla sentences ending with a question), hashtags [8, no #], style_bible (English, one line art style), "
        "characters: [2 or 3 of {id (short lowercase ascii), name (Bangla), personality, speaking_style, voice: male|female|child|elder, "
        "asset (existing character name or null), look (English: age, clothes, colours, hair)}]}.\n"
        f"Date: {today}. Occasions: {trim(calendar_info.upcoming(today), 300)}\n"
        f"Existing character pictures: {trim(names, 500)}\n"
        f"Owner notes (follow them): {trim(s['extra'].get('owner_directives'), 600)}\n"
        f"Audience analysis: {trim(s['extra'].get('analyst_brief') or dm.read('data/analysis/brief.json', {}), 1200)}\n"
        f"{strategy.guide(s['extra'].get('creative_strategy'))}\n"
        f"Proven patterns: {trim(knowledge.playbook_for(s['extra'].get('creative_strategy') or {}), 600)}\n"
        f"Do not repeat these titles: {trim(s['titles'][-25:], 500)}")
    return {"outline": out, "tries": 0}

def _part(s, task, extra_story):
    o = s["outline"]
    fix = f"\nYour previous answer was rejected: {s['problem']}. Fix it." if s.get("problem") else ""
    out = ask(
        f"Write the screenplay for this Bangla natok as {task}, one spoken line each. "
        + strategy.guide(s["extra"].get("creative_strategy")) + " The hook (first line) is at most 10 words and no line repeats. The default voice mode is a "
        "single narrator: every scene MUST use speaker=\"narrator\" and the narration must connect the whole story naturally; "
        "characters should act silently through the visual field. Use short, vivid Bangla narration with a hook, rising action, "
        "clear cause-and-effect, a twist or emotional turn, and a satisfying final line. Return JSON: {scenes: [{speaker (always \"narrator\"), "
        "narration_bn (ONE spoken Bangla sentence, 5-16 words), emotion (one of " + ", ".join(agent.EMOTIONS) + "), "
        "pause_after (0-1.2), shot [visible character ids], background: {prompt (English, the empty place)}, visual (English), "
        "angle: wide|medium|close (first is wide), camera: " + "|".join(agent.CAMERAS) + ", transition: " + "|".join(agent.TRANSITIONS) + ", "
        "bubble (optional: {actor: character id, text: a short 2-7 word Bangla quote shown in a white comic speech bubble; "
        "use only for important direct-speech moments, maximum 4 scenes; never put the full narration here}), "
        "emphasis [1 word copied from narration_bn]}]}. Use at least 3 places unless the story needs one room; keep the background "
        "prompt identical while the place does not change. Every scene must name visible characters and a concrete visual action; "
        "do not make all scenes static talking heads.\nSKILLS:\n" + skills.read(("bengali_voice_direction", "character_acting", "scene_continuity"), 1200) + fix + "\nStory: " + trim({k: v for k, v in o.items() if k != "beats"}, 2200) + extra_story)
    return [x for x in out.get("scenes") or [] if isinstance(x, dict)]

def dialogue(s):
    o = s["outline"]
    if not strategy.long_target():
        scenes = _part(s, "8 to 12 visual scenes", "")
    else:                                              # লম্বা নাটক: ভাগে ভাগে, আগের শেষ লাইন দেখে
        total, scenes, seen = scene_count(), [], set()
        parts = -(-total // PART)
        beats = o.get("beats") if isinstance(o.get("beats"), list) else []
        for k in range(parts):
            note = (f"\nThis is part {k + 1} of {parts}. " + (f"Cover only this: {str(beats[k])[:300]}. " if k < len(beats) else "")
                    + ("Open with the hook. " if k == 0 else "Continue directly; no new hook, no recap. ")
                    + ("Finish the story here. " if k == parts - 1 else "Do not end the story yet. ")
                    + f"Previous lines: {trim([x.get('narration_bn') for x in scenes[-3:]], 300)}")
            for x in _part(s, f"exactly {min(PART, total - k * PART)} visual scenes", note):
                line = " ".join(str(x.get("narration_bn", "")).split()[:14])
                if line and line not in seen:          # একই লাইন দুবার নয়
                    seen.add(line)
                    scenes.append({**x, "narration_bn": line})
    for scene in scenes:
        scene["speaker"] = "narrator"
    return {"plan": {**{k: o.get(k) for k in ("title", "description", "hashtags", "mood", "style_bible", "characters")},
                 "narrator": o.get("narrator") if o.get("narrator") in ("female", "male") else "female", "voice_mode": "narrator", "scenes": scenes}, "tries": s["tries"] + 1}

def check(s):
    plan = {k: v for k, v in json.loads(json.dumps(s["plan"])).items() if v is not None}    # খালি ঘর বাদ
    try:
        plan["scenes"] = [{k: v for k, v in x.items() if v is not None} for x in plan["scenes"]]
        ids = {str(c.get("id")) for c in plan.get("characters") or []}
        assert plan.get("title"), "title missing"
        need = int(scene_count() * .8) if strategy.long_target() else 8
        assert len(plan["scenes"]) >= need, f"fewer than {need} scenes"
        unknown = {x.get("speaker") for x in plan["scenes"]} - ids - {"narrator"}
        assert not unknown, f"unknown speaker ids {sorted(map(str, unknown))}"
        assert all(1 <= len(str(x.get("narration_bn", "")).split()) <= 14 for x in plan["scenes"]), "every line needs 1-14 words"
        for x in plan["scenes"]:
            x["speech_bn"] = x.get("speech_bn") or x["narration_bn"]
        plan = agent.validate(plan)
        if s["tries"] < 2:                       # মানের যাচাই একবারই পুনর্লিখন চায়, ভিডিও আটকায় না
            weak = strategy.script_problem([x["narration_bn"] for x in plan["scenes"]])
            assert not weak, weak
    except (AssertionError, AttributeError, TypeError, KeyError) as e:
        return {"problem": str(e) or type(e).__name__}
    words = sum(len(x["narration_bn"].split()) for x in plan["scenes"])
    plan["brief"] = {"topic": s["outline"].get("topic"), "content_mode": (s["extra"].get("creative_strategy") or {}).get("content_mode") or "skit", "occasion": "",
                     "target_seconds": int(words / 2.4) + 4, "why_now": "বিশ্লেষকের নির্দেশনা থেকে"}
    plan["experiment"], plan["writer"] = "", "groq:gpt-oss-120b"
    return {"plan": plan, "problem": ""}

def next_step(s):
    if not s["problem"]:
        return "done"
    if s["tries"] >= 2:
        raise RuntimeError("নাট্যকার বৈধ নাটক দিতে পারেনি: " + s["problem"])
    return "dialogue"

def build_graph():
    from langgraph.graph import StateGraph, START, END
    g = StateGraph(S)
    for fn in (outline, dialogue, check):
        g.add_node("write_" + fn.__name__, fn)
    g.add_edge(START, "write_outline")
    g.add_edge("write_outline", "write_dialogue")
    g.add_edge("write_dialogue", "write_check")
    g.add_conditional_edges("write_check", next_step, {"dialogue": "write_dialogue", "done": END})
    return g.compile()

def write(titles, extra):
    plan = build_graph().invoke({"titles": [t for t in titles if t], "extra": extra})["plan"]
    dm.write(f"data/scripts/{datetime.datetime.utcnow():%Y%m%d_%H%M%S}.json", plan)
    return plan
