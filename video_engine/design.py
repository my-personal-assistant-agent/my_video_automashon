"""প্রযোজনা নকশা: আর্ট স্টাইল আর মিউজিকের ধরন এজেন্ট নিজে বাছে (ট্র্যাক আনে tools/music_tools.py)"""
import json
from llm import _llm

STYLES = {
    "flat_vector": "flat 2D vector cartoon illustration, thick clean outlines, bright simple background, expressive characters",
    "paper_cutout": "layered paper cut-out collage, soft drop shadows, handmade paper texture, warm colours",
    "watercolor": "soft watercolor storybook illustration, bleeding pigments, visible paper grain",
    "ink_wash": "ink-wash painting, mostly monochrome with one accent colour, rural Bengal atmosphere",
    "claymation": "claymation stop-motion look, plasticine characters, miniature set, studio lighting",
    "neon_noir": "neon noir night illustration, rain reflections, strong contrast, cinematic framing",
    "pop_comic": "pop-art comic panel, halftone dots, bold primary colours, dynamic angles",
    "kantha": "Bengali kantha embroidery textile art, stitched textures, earthy palette",
    "patachitra": "Bengal patachitra folk scroll painting, bold outlines, flat saturated colours",
    "cinematic_photo": "cinematic photography, 85mm, shallow depth of field, moody film colour grading, soft light",
}

DECIDE = """You are the production designer of a Bangla short-video channel. For the plan below choose:
1. art_style: one key of %s (ignored for format cutout). Pick what suits the story and DIFFERS from the recent videos.
2. music: {choice: "library" (a real royalty-free track), "synth" (our generated soft pad) or "none" (voice only),
   query: 2-4 English keywords for searching instrumental music (only if library), why}.
   Music must never fight the narration. Silence is a valid, strong choice for tense or intimate pieces.
   Avoid bright, tinkling or high-pitched sounds; the narration is the star.
3. ambience: a real-world background sound bed that makes the place feel alive (rain on a tin roof, village evening
   with crickets, morning birds, market crowd far away, river, wind, a quiet room tone). {query: 2-4 English keywords,
   why} or null if the story is better without. It can be used with music or alone.
Recent videos (vary at least two dimensions unless there is a reason): %s
Owner guidance: %s
Plan summary: %s
Return JSON {art_style, music, ambience, reason}."""

def decide(plan, fingerprints, directives):
    summary = {k: plan.get(k) for k in ("title", "format", "mood", "target_seconds", "audience_feeling")}
    out = _llm(DECIDE % (list(STYLES), json.dumps(fingerprints[-6:], ensure_ascii=False),
                                          json.dumps(directives, ensure_ascii=False), json.dumps(summary, ensure_ascii=False)))
    style = out.get("art_style") if out.get("art_style") in STYLES else "flat_vector"
    m = out.get("music") or {}
    choice = m.get("choice") if m.get("choice") in ("library", "synth", "none") else "synth"
    plan["art_style"] = style
    plan["look_en"] = STYLES[style] if plan.get("format") != "cutout" else None
    plan["music"] = {"choice": choice, "query": str(m.get("query", ""))[:80], "why": str(m.get("why", ""))[:200]}
    amb = out.get("ambience")
    plan["ambience"] = {"query": str(amb.get("query", ""))[:80], "why": str(amb.get("why", ""))[:200]} \
        if isinstance(amb, dict) and amb.get("query") else None
    return plan
