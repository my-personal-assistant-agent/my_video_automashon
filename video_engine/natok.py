"""নাটক: HF dataset-এর natok/ ফোল্ডারে .md বা .json ফাইলে লেখা নাটক হুবহু (একটা শব্দও না বদলে) ভিডিও হয়।
- প্রতিটি ফাইল একবারই ব্যবহার হয় (natok/used.json-এ নাম+ছাপ লেখা থাকে; একই নামে নতুন লেখা বসালে সেটা নতুন নাটক)।
- সবচেয়ে পুরোনো অব্যবহৃত ফাইল আগে। কিছু না থাকলে এজেন্ট নিজেই গল্প বানায় (আগের মতো)।
- সংলাপ ও বর্ণনা মানুষ-লেখা অবস্থায় থাকে; এজেন্ট শুধু মেটাডাটা বসায়: চরিত্রের চেহারা/কণ্ঠ, আবেগ, জায়গা, ক্যামেরা।
লেখার ধরন (.md): `নাম: সংলাপ` প্রতি লাইনে; নামহীন লাইন = বর্ণনাকারী; (বন্ধনীর ভেতর) = মঞ্চ-নির্দেশ (বলা হয় না, শুধু আবেগ/জায়গার ইঙ্গিত); `# শিরোনাম`; `## দৃশ্য: জায়গা` ইঙ্গিত।
.json: {"title","characters":[{name,look,voice}],"scenes":[{"speaker","text"}]} বা পুরো পরিকল্পনার ধাঁচ (scenes[].narration_bn)।
নতুন সমর্থিত: scenes[].lines[] (প্রতিটি দৃশ্যের ভেতরে লাইনের তালিকা, speaker/narration_bn/emotion/pause_after সহ)।
কীগুলো নমনীয়।"""
import os, re, json, hashlib, datetime
import providers, store, uploaders

E = os.environ.get
DIR, USED = "natok/", "natok/used.json"

def _sha(t):
    return hashlib.md5(t.encode()).hexdigest()

def take():
    """সবচেয়ে পুরোনো অব্যবহৃত নাটক {name, sha, text}; না থাকলে None"""
    if not store.enabled():
        return None
    rows = [p for p, _ in store.list_dir("natok") if p.endswith((".md", ".json")) and p != USED]
    used = store.safe_get(USED, {})
    used = used if isinstance(used, dict) else {}
    for path in reversed(rows):                          # list_dir নতুন-আগে, তাই উল্টে পুরোনো-আগে
        try:
            text = store.get_text(path)
        except Exception:
            continue
        if text.strip() and (used.get(path) or {}).get("sha") != _sha(text):
            return {"name": path, "sha": _sha(text), "text": text}
    return None

def mark_used(info, outcome):
    if not info or not store.enabled():
        return
    used = store.safe_get(USED, {})
    used = used if isinstance(used, dict) else {}
    used[info["name"]] = {"sha": info["sha"], "at": datetime.date.today().isoformat(), "outcome": outcome}
    store.put(USED, used)
    print(f"নাটক ব্যবহৃত চিহ্নিত: {info['name']} ({outcome})")

# ---------------- পড়া (পাঠ্য হুবহু) ----------------
DIRS = re.compile(r"[\(\[（【]([^\)\]）】]{1,160})[\)\]）】]")
SPK = re.compile(r"^[\*_\s>\-•]*([^\s:：\-–—()\[\]（）*#।?!]{1,24}(?: [^\s:：\-–—()\[\]（）*#।?!]{1,16}){0,2})\s*[\*_]*\s*[:：]\s*(.+)$")
SENT = re.compile(r"(?<=[।?!…])\s+|(?<=\.)\s+(?=[^\d])")

def _lines_from_text(text):
    title, hint, out = None, "", []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or set(s) <= set("-=*_ >"):
            continue
        if s.startswith("#"):
            h = s.lstrip("#").strip()
            if title is None:
                title = h
            else:
                hint = h
            continue
        m = SPK.match(s)
        name, body = (m.group(1).strip(" *_"), m.group(2)) if m else (None, s)
        dirs = [d.strip() for d in DIRS.findall(body)]
        body = re.sub(r"\s+", " ", DIRS.sub(" ", body)).strip(" *_")
        if not body:
            if dirs:
                hint = " ".join(dirs)                   # শুধু মঞ্চ-নির্দেশ: পরের লাইনের ইঙ্গিত
            continue
        for k, sent in enumerate([x for x in SENT.split(body) if x.strip()]):
            out.append({"speaker": name, "text": sent.strip(), "dirs": (dirs if k == 0 else []) + ([hint] if hint else [])})
    return title, out

CAMS = ("zoom_in", "static", "pan_right", "zoom_out", "pan_left", "tilt_up")
TEXT_KEYS = ("narration_bn", "text", "line", "dialogue", "speech_bn", "সংলাপ", "বলে")
SPK_KEYS = ("speaker", "character", "name", "চরিত্র")
VOICES = ("male", "female", "child", "elder", "old_male", "old_female")

def _norm_voice(v):
    if v in ("male", "female", "child", "elder"):
        return v
    if v in ("old_male", "old_female"):
        return "elder"
    return "male"

def _keep_keys(d):
    return {k: d[k] for k in ("emotion", "intensity", "pause_after", "visual", "set", "time",
                              "camera", "angle", "emphasis", "transition", "objects", "speech_bn",
                              "location", "sound") if k in d}

def _from_json(obj):
    """JSON → (title, lines[], meta)। scenes[]-এর ভেতরে lines[] থাকলে সেগুলোও পড়ে।"""
    meta, rows = {}, None
    if isinstance(obj, list):
        rows = obj
    elif isinstance(obj, dict):
        meta = {k: obj[k] for k in ("title", "description", "hashtags", "mood", "narrator", "format",
                                     "world", "characters", "logline", "global_direction", "locations",
                                     "recurring_props", "language", "aspect_ratio") if k in obj}
        rows = next((obj[k] for k in ("scenes", "lines", "dialogue", "script")
                     if isinstance(obj.get(k), list)), None)
    if not rows:
        raise ValueError("JSON-এ scenes/lines/dialogue কিছু পাওয়া যায়নি")
    out = []
    for r in rows:
        if isinstance(r, str):
            _, ls = _lines_from_text(r)
            out += ls
            continue
        if not isinstance(r, dict):
            continue
        # ---- নতুন: দৃশ্যের ভেতরে lines[] তালিকা ----
        if isinstance(r.get("lines"), list):
            scene_meta = {}
            for mk in ("location", "time", "camera", "visual", "sound", "scene", "act"):
                if mk in r:
                    scene_meta[mk] = r[mk]
            for ln in r["lines"]:
                if not isinstance(ln, dict):
                    continue
                t = next((str(ln[k]).strip() for k in TEXT_KEYS if ln.get(k)), "")
                if not t:
                    continue
                sp = next((str(ln[k]).strip() for k in SPK_KEYS if ln.get(k)), None)
                if sp in ("narrator", "বর্ণনা", "বর্ণনাকারী"):
                    sp = None
                keep = _keep_keys(ln)
                # দৃশ্যের মেটাডাটা লাইনে বসাও (লাইনে না থাকলে)
                if scene_meta.get("location") and "set" not in keep:
                    keep["set"] = scene_meta["location"]
                if scene_meta.get("time") and "time" not in keep:
                    keep["time"] = scene_meta["time"]
                if scene_meta.get("camera") and "camera" not in keep:
                    keep["camera"] = scene_meta["camera"]
                if scene_meta.get("visual") and "visual" not in keep:
                    keep["visual"] = scene_meta["visual"]
                if scene_meta.get("sound") and "sound" not in keep:
                    keep["sound"] = scene_meta["sound"]
                out.append({"speaker": sp, "text": t, "dirs": [], "keep": keep})
            continue
        # ---- পুরোনো: দৃশ্যে সরাসরি লাইন ----
        t = next((str(r[k]).strip() for k in TEXT_KEYS if r.get(k)), "")
        if not t:
            continue
        sp = next((str(r[k]).strip() for k in SPK_KEYS if r.get(k)), None)
        if sp in ("narrator", "বর্ণনা", "বর্ণনাকারী"):
            sp = None
        keep = _keep_keys(r)
        out.append({"speaker": sp, "text": t, "dirs": [], "keep": keep})
    return meta.get("title"), out, meta

ANNOT = """You are the director of a Bangla short film (natok). The script below is FIXED. You must NOT change, translate, \
reorder, add or remove any word of it; you only add production metadata. Lines (i, speaker name or null = narration, text, stage directions): %s
Return JSON {"title_bn": string (only if the script has no title), "description": 2-3 Bangla sentences ending with a question, \
"hashtags": [8 words, no #], "mood": one of %s, "narrator": "female" or "male",
 "characters": [{"name": exactly a speaker name used above, "id": short lowercase ascii, "look": English: age, clothes with colours, hair, glasses/beard, \
"voice": "male"|"female"|"child"|"elder"}],
 "world": {"set": one of %s, "time": "day"|"dusk"|"night"},
 "lines": [{"i": index, "emotion": one of %s, "intensity": 0.1-1.0, "pause_after": 0-1.2, "visual": short English place+action, \
"set": optional place change, "time": optional, "camera": one of %s, "angle": one of %s, "emphasis": [1-2 exact words copied from that line], \
"transition": one of %s}]}
Vary places (set) and camera angle when the story moves; the first line uses angle "wide" so the viewer sees the place."""

def _annotate(lines, meta):
    import agent, toon3d
    brief = [{"i": i, "speaker": l["speaker"], "text": l["text"], "dirs": l["dirs"][:2]} for i, l in enumerate(lines)]
    try:
        res = providers.gemini_json(ANNOT % (json.dumps(brief, ensure_ascii=False)[:14000], agent.MOODS, "|".join(toon3d.GROUND),
                                             agent.EMOTIONS, agent.CAMERAS, "|".join(toon3d.ANGLES), agent.TRANSITIONS))
        return res if isinstance(res, dict) else {}
    except Exception as e:
        print("নাটকের মেটাডাটা বসানো যায়নি, সাধারণ মানে চলবে:", uploaders.safe(e))
        return {}

def build_plan(info):
    """নাটকের ফাইল → পরিকল্পনা (সংলাপ হুবহু)। তারপর agent.validate"""
    import agent, toon3d
    name = info["name"]
    meta = {}
    if name.endswith(".json"):
        try:
            title, lines, meta = _from_json(json.loads(info["text"]))
        except Exception as e:
            print("JSON পড়া যায়নি, টেক্সট হিসেবে চেষ্টা:", uploaders.safe(e))
            title, lines = _lines_from_text(info["text"])
    else:
        title, lines = _lines_from_text(info["text"])
    assert lines, "নাটকে কোনো লাইন পাওয়া যায়নি"
    ann = _annotate(lines, meta)
    chars, by_name = [], {}
    given = meta.get("characters") if isinstance(meta.get("characters"), list) else []
    # মালিকের দেওয়া চরিত্র আগে, তারপর অ্যানোটেশনের চরিত্র
    for c in list(given) + list(ann.get("characters") or []):
        if isinstance(c, dict) and c.get("name") and str(c["name"]).strip() not in by_name and len(chars) < 8:
            cid = re.sub(r"[^a-z0-9]", "", str(c.get("id", "")).lower())[:10] or f"c{len(chars) + 1}"
            while any(x["id"] == cid for x in chars):
                cid += "x"
            voice = c.get("voice")
            if voice not in VOICES:
                voice = "male"
            ch = {"id": cid, "name": str(c["name"]).strip(), "look": str(c.get("look", "")), "voice": _norm_voice(voice)}
            chars.append(ch)
            by_name[ch["name"]] = ch
    for l in lines:                                      # মেটাডাটায় না থাকা বক্তা
        n = l["speaker"]
        if n and n not in by_name and len(chars) < 8:
            ch = {"id": f"c{len(chars) + 1}", "name": n, "look": "person", "voice": ["male", "female"][len(chars) % 2]}
            chars.append(ch)
            by_name[n] = ch
    if not chars:
        chars.append({"id": "c1", "name": "কথক", "look": "person", "voice": "male"})
    per = {x.get("i"): x for x in ann.get("lines") or [] if isinstance(x, dict)}
    scenes, last = [], []
    for i, l in enumerate(lines):
        a = {**per.get(i, {}), **l.get("keep", {})}
        ch = by_name.get(l["speaker"])
        sid = ch["id"] if ch else "narrator"
        if ch:
            last = [x for x in last if x != sid] + [sid]
        shot = (last[-3:] if not ch else ([sid] + [x for x in reversed(last[:-1])][:2])) or [chars[0]["id"]]
        text = l["text"]
        # set/time: লাইনের keep-এ থাকলে সেটাই, না থাকলে অ্যানোটেশন, না থাকলে world/meta
        world = meta.get("world") if isinstance(meta.get("world"), dict) else {}
        set_val = a.get("set") or a.get("location") or ann.get("world", {}).get("set") or world.get("set")
        time_val = a.get("time") or ann.get("world", {}).get("time") or world.get("time")
        scenes.append({"speaker": sid, "narration_bn": text, "speech_bn": str(a.get("speech_bn") or text),
                       "emotion": a.get("emotion"), "intensity": a.get("intensity", 0.5),
                       "pause_after": a.get("pause_after", 0.35), "shot": shot,
                       "visual": str(a.get("visual") or (l["dirs"][0] if l["dirs"] else "")),
                       "set": set_val, "time": time_val,
                       "camera": a.get("camera") or CAMS[i % len(CAMS)], "angle": a.get("angle"),
                       "objects": a.get("objects"),
                       "emphasis": [w for w in (a.get("emphasis") or []) if isinstance(w, str) and w in text][:2],
                       "transition": a.get("transition") or "cut"})
    fmt = (meta.get("format") if meta.get("format") in agent.TOONS else None) or \
          (E("NATOK_FORMAT") if E("NATOK_FORMAT") in agent.TOONS else "toon3d")
    words = sum(len(s["narration_bn"].split()) for s in scenes)
    world = meta.get("world") if isinstance(meta.get("world"), dict) else (ann.get("world") or {})
    plan = {"title": str(meta.get("title") or title or ann.get("title_bn") or os.path.splitext(os.path.basename(name))[0])[:90],
            "description": str(meta.get("description") or ann.get("description") or ""),
            "hashtags": meta.get("hashtags") or ann.get("hashtags") or [],
            "format": fmt, "mood": meta.get("mood") or ann.get("mood"),
            "narrator": meta.get("narrator") or ann.get("narrator") or "female",
            "music_intensity": "soft", "style_bible": "",
            "world": {"set": world.get("set"), "time": world.get("time"),
                      "objects": world.get("objects") or []},
            "characters": chars, "scenes": scenes, "experiment": "",
            "natok": {"name": name, "sha": info["sha"]},
            "brief": {"topic": "নাটক: " + os.path.basename(name), "content_mode": "skit",
                      "target_seconds": int(words / 2.4) + 4, "why_now": "মালিকের দেওয়া নাটক"}}
    plan = agent.validate(plan)
    plan["natok_text"] = [s["narration_bn"] for s in plan["scenes"]]
    return plan

def lock(orig, new):
    """সংশোধনে পাঠ্য বদলাতে না দেওয়া: দৃশ্যের সংখ্যা/বক্তা/সংলাপ/চরিত্র আগেরটাই থাকে; ছবি-ক্যামেরা-আবেগ বদলাতে পারে"""
    if len(new.get("scenes", [])) != len(orig["scenes"]):
        return orig
    for a, b in zip(orig["scenes"], new["scenes"]):
        for k in ("speaker", "narration_bn", "speech_bn"):
            b[k] = a[k]
        b["emphasis"] = [w for w in b.get("emphasis", []) if w in a["narration_bn"]] or a.get("emphasis", [])
    for k in ("title", "description", "hashtags", "characters", "natok", "natok_text", "narrator"):
        new[k] = orig.get(k)
    new["lines"] = [s["narration_bn"] for s in new["scenes"]]
    return new