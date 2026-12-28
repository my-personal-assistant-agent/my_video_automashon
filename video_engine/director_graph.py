"""LangGraph পরিচালক: শেখা → সিদ্ধান্ত → রেন্ডার → নিরপেক্ষ বিচার → (সর্বোচ্চ ৩ বার সংশোধন) → আপলোড → যাচাই → স্মৃতি

ঘুরন: judge ─(নম্বর ≥ সীমা)→ upload
            ─(কম, চেষ্টা বাকি)→ advise → render → judge ...
            ─(৩ বার শেষ)→ সেরা সংস্করণ ≥ সীমা হলে upload, নইলে hold (আপলোড নয়, জানানো)
"""
import os, sys, json, time, uuid, shutil, random
from typing import TypedDict
import design, judge, compliance, agent, natok, assets
import job as p
from tools import audio_tools as voice
import asset_processing, video_shuter, video_render
import writer, scene_planner, provenance, memory
import frame
from explainer import writer as explainer_writer, render as explainer_render, animator
from learning import skills
from qa import render_checks, animation_checks
from job import duration
from tools import hf_tools as store
from learning import knowledge
from learning import human
from learning import strategy
from tools.net import safe
from tools.notify_tools import notify
from tools import upload_tools, music_tools

BASE = os.path.dirname(os.path.abspath(__file__))
THREAD = os.path.join(BASE, "graph_thread.json")
CHECKPOINT = os.path.join(BASE, "graph_state.sqlite")
E = os.environ.get

def limits():
    return int(E("REMAKE_LIMIT") or 3), float(E("PASS_SCORE") or 80)

class S(TypedDict, total=False):
    titles: list; report: dict; fingerprints: list; directives: dict; extra: dict
    plan: dict; seed: int; attempt: int; video: str; spans: list
    verdict: dict; versions: list; best: dict; natok: dict
    upload: dict; checks: dict; outcome: str

# ---------------- নোড ----------------
def ingest(s):
    """আগের ফল, মালিকের নোট, গত ভিডিওগুলোর ছাপ: সব এক জায়গায়"""
    report, titles, fps = {}, p.past_titles(), []
    try:
        if store.enabled():
            report = store.latest_report()
            for _, r in store.records():
                titles.append(r.get("title"))
                if r.get("fingerprint"):
                    fps.append(r["fingerprint"])
    except Exception as e:
        print("HF পড়া যায়নি:", type(e).__name__)
    try:
        directives = human.load()
    except Exception as e:
        print("মালিকের নোট পড়া যায়নি:", safe(e))
        directives = {}
    import motion
    skill_text = ""
    try:
        skill_text = skills.prompt()                       # skill/ ফোল্ডার: আপনার ও এজেন্টের শেখা স্কিল
    except Exception as e:
        print("স্কিল পড়া যায়নি:", safe(e))
    catalog = []
    try:
        catalog = assets.brief()                           # ছবি-ভাণ্ডার (assets/): চরিত্র/ব্যাকগ্রাউন্ড/প্রপের তালিকা
    except Exception as e:
        print("ছবি-ভাণ্ডার পড়া যায়নি:", safe(e))
    nat = None
    try:
        if E("VIDEO_STYLE", "explainer").lower() == "natok":   # নাটকের ফাইল শুধু নাটক-মোডে নেওয়া হয়
            nat = natok.take()
        if nat:
            print("নাটক পাওয়া গেছে:", nat["name"])
    except Exception as e:
        print("natok/ পড়া যায়নি:", safe(e))
    titles += memory.past()                                 # ব্যর্থ/আটকে রাখা চেষ্টাও মনে থাকে
    extra = {"owner_directives": directives, "agent_skills": skill_text, "asset_catalog": catalog, "motion_guide": motion.guide(),
             "variety_rule": "Recent videos are listed; this one must differ from them in at least two of: format, "
                             "mood, narrator, art style, music choice, hook type, pacing.",
             "recent_videos": fps[-6:],
             "analyst_brief": store.safe_get("knowledge/brief.json", {}) if store.enabled() else {}}
    board = store.safe_get("knowledge/scoreboard.json", {}) if store.enabled() else {}
    extra["creative_strategy"] = strategy.choose(board, fps)
    print("আজকের কৌশল:", extra["creative_strategy"])
    return {"titles": titles, "report": report, "fingerprints": fps, "directives": directives,
            "extra": extra, "attempt": 0, "versions": [], "natok": nat or {}}

def decide(s):
    """কী ধরনের ভিডিও বানাব, কোন স্টাইল ও মিউজিক: এজেন্টের নিজের সিদ্ধান্ত"""
    os.makedirs(p.JOB, exist_ok=True)
    if s.get("natok"):
        plan = natok.build_plan(s["natok"])                # সংলাপ অপরিবর্তিত; প্রুফরিড/পুনর্লিখন নেই
    elif E("VIDEO_STYLE", "explainer").lower() == "explainer":
        plan = agent.proofread(explainer_writer.write(s["titles"], s["extra"]))
        plan["art_style"], plan["music"], plan["ambience"] = "motion_graphics", {"choice": "none"}, None
        if E("BG_MUSIC") == "1":
            plan["music"] = {"choice": "synth"}
    else:
        plan = None
        if writer.available() or strategy.long_target():   # লম্বা গল্প শুধু নাট্যকার ভাগে ভাগে লিখতে পারে
            try:
                plan = writer.write(s["titles"], s["extra"])
            except Exception as e:
                print("নাট্যকার ব্যর্থ:", safe(e))
        plan = agent.proofread(plan or agent.make_plan(s["titles"], s["report"], s["extra"]))
    explainer = plan.get("format") == "explainer"
    if not explainer:
        plan = design.decide(plan, s["fingerprints"], s["directives"])
    if E("VOICE_MODE", "narrator").lower() == "narrator":
        plan["voice_mode"] = "narrator"
        for scene in plan.get("scenes", []):
            scene["speaker"] = "narrator"
            scene["speech_bn"] = scene.get("speech_bn") or scene.get("narration_bn", "")
    if not explainer:
        plan = music_tools.fetch(plan, p.JOB)
        plan = music_tools.fetch_ambience(plan, p.JOB)
    memory.add(plan["title"], (plan.get("brief") or {}).get("topic"))
    with open(p.HISTORY, "w", encoding="utf-8") as f:
        json.dump(p.past_titles() + [plan["title"]], f, ensure_ascii=False)
    return {"plan": plan, "seed": random.randint(1, 10**6)}

def explain_render(s):
    """এক্সপ্লেইনার: ছবি জোগাড় বা চরিত্র লাগে না; কণ্ঠ → অ্যানিমেশন → mp4"""
    plan = s["plan"]
    if E("BG_MUSIC") != "1":                        # বিচারক মিউজিক চাইলেও মালিকের ইচ্ছা ছাড়া শুধু কণ্ঠ
        plan["music"], plan["ambience"] = {"choice": "none"}, None
    auds, _ = voice.synth_all(plan, p.JOB)
    specs = [explainer_render.build_spec(sc, i, duration(a), s["seed"]) for i, (sc, a) in enumerate(zip(plan["scenes"], auds))]
    animator.fill(specs, plan["lines"], p.JOB)                              # দরকার হলে এজেন্টের নিজের আঁকা অ্যানিমেশন
    clips = explainer_render.render(specs, p.JOB)
    return finish_render(s, plan, clips, auds)

def finish_render(s, plan, clips, auds):
    final = video_render.run(plan, clips, auds, p.JOB)                       # অডিও + ভিডিও → mp4
    qa = render_checks.report(final, [video_render.clip_info(c).get("qa") for c in clips],
                              sum(duration(c) for c in clips),
                              os.path.join(p.JOB, "qa_report.json"),
                              size=(1080, 1920) if plan.get("format") == "explainer" else frame.size())
    if qa["status"] != "pass":
        raise RuntimeError(f"ভিডিও QA ব্যর্থ: {qa['issues'][:4]}")
    cut = plan.get("cutout") or {}
    bad = provenance.unknown([e["path"] for part in ("chars", "bgs", "props") for e in cut.get(part, {}).values() if e.get("path")])
    if bad:
        raise RuntimeError(f"লাইসেন্স অজানা ছবি, প্রকাশ বন্ধ: {bad}")
    keep = os.path.join(p.JOB, f"v{s['attempt']}.mp4")
    shutil.copy(final, keep)
    return {"video": keep, "spans": judge.scene_times(clips), "plan": plan}

def render(s):
    for name in ("final.mp4", "voice.mp4"):          # সংশোধিত পরিকল্পনা: শুধু বদলানো দৃশ্য নতুন করে হবে
        path = os.path.join(p.JOB, name)
        if os.path.exists(path):
            os.remove(path)
    if s["plan"].get("format") == "explainer":
        return explain_render(s)
    if "objects" not in s["plan"]:                         # কে কী করবে: একবারই
        s["plan"] = scene_planner.plan_actions(s["plan"])
    if E("VOICE_MODE", "narrator").lower() == "narrator":
        s["plan"]["voice_mode"] = "narrator"
        for scene in s["plan"].get("scenes", []):
            scene["speaker"] = "narrator"
            scene["speech_bn"] = scene.get("speech_bn") or scene.get("narration_bn", "")
    auds, _ = voice.synth_all(s["plan"], p.JOB)
    plan, manifest = asset_processing.run(s["plan"], p.JOB)                  # ছবি জোগাড় ও প্রক্রিয়া
    tried = {}                                                # দৃশ্য → কতবার ব্যর্থ
    while True:
        try:
            clips = video_shuter.run(plan, manifest, auds, p.JOB, s["seed"])     # PixiJS দৃশ্য
            break
        except animation_checks.ActionError as e:          # মাপে ব্যর্থ দৃশ্য পরিকল্পক শুধরে আবার
            n = tried[e.scene] = tried.get(e.scene, 0) + 1
            if n <= 2 and scene_planner.repair(plan, e.scene, e.issues):
                continue
            scene = plan["scenes"][e.scene]
            old = scene.get("actions") or []
            if not old:
                raise                                       # action ছাড়াও ব্যর্থ: অন্য সমস্যা
            # প্রথমে শুধু রেসিপি-কাজ বাদ; তাতেও না হলে এই দৃশ্যের সব action বাদ (চরিত্র দাঁড়িয়ে থাকবে)
            rest = [a for a in old if a.get("type") not in scene_planner.tv.RECIPES]
            scene["actions"] = rest if len(rest) < len(old) else []
            print(f"দৃশ্য {e.scene}: ভুল action বাদ দিয়ে আবার:", e.issues[:3])
    return finish_render(s, plan, clips, auds)

def judge_node(s):
    plan = s["plan"]
    context = {"owner": s["directives"], "playbook": knowledge.playbook_for(plan.get("brief") or {}),
               "recent": s["fingerprints"],
               "spans": s.get("spans"), "lines": [sc.get("narration_bn") for sc in plan["scenes"]],
               "cameras": [sc.get("camera") for sc in plan["scenes"]], "scenes": plan["scenes"],
               "explainer": plan.get("format") == "explainer"}
    verdict = None
    for wait in (0, 90, 180):          # 503 সাধারণত সাময়িক: অপেক্ষা করে আবার, তবু না হলে থামা (পরের রানে এখান থেকেই চলবে)
        time.sleep(wait)
        try:
            verdict = judge.evaluate(s["video"], plan["title"], context, p.JOB)
            break
        except RuntimeError as e:
            print("বিচারক পাওয়া যায়নি:", safe(e))
    if verdict is None:
        raise RuntimeError("বিচারক তিনবার ব্যর্থ; রেন্ডার করা ভিডিও সংরক্ষিত, পরের রানে শুধু বিচার থেকে চলবে")
    versions = s.get("versions", []) + [{"attempt": s["attempt"], "video": s["video"], "total": verdict["total"],
                                         "verdict": verdict, "plan": plan}]
    ok = [v for v in versions if not v["verdict"]["hard_failures"]] or versions
    best = max(ok, key=lambda v: v["total"])
    print(f"বিচার: চেষ্টা {s['attempt']} → {verdict['total']}/100 {verdict['scores']}")
    return {"verdict": verdict, "versions": versions, "best": best}

def route(s):
    limit, thr = limits()
    v = s["verdict"]
    if v["total"] >= thr and not v["hard_failures"]:
        return "upload"
    if s["attempt"] < limit:
        return "advise"
    if s["plan"].get("natok") and not s["best"]["verdict"]["hard_failures"]:
        return "upload"            # মালিকের নাটক: লেখা বদলানো যায় না, কারিগরি ত্রুটি না থাকলে প্রকাশ হবেই
    return "upload" if s["best"]["total"] >= thr and not s["best"]["verdict"]["hard_failures"] else "hold"

def advise(s):
    """পরামর্শ → দরকারি জিনিস আনা (অন্য এজেন্ট) → শুধু ভুল অংশ বদল"""
    plan, v = s["plan"], s["verdict"]
    issues = v["issues"]
    context_extra = dict(s["extra"])
    for need in v.get("needs", []):
        try:
            if need.get("type") == "music":                       # সম্পদ-সংগ্রাহক: নতুন ট্র্যাক
                plan["music"] = {"choice": "library", "query": need.get("query", "")}
                plan = music_tools.fetch(plan, p.JOB, avoid=[(x["plan"].get("music") or {}).get("url") for x in s["versions"]])
            elif need.get("type") == "ambience":
                plan["ambience"] = {"query": need.get("query", "")}
                plan = music_tools.fetch_ambience(plan, p.JOB, avoid=[(x["plan"].get("ambience") or {}).get("url") for x in s["versions"]])
            elif need.get("type") == "reference":                 # সম্পদ-সংগ্রাহক: আরও মিলে এমন পাঠ
                brief = dict(plan.get("brief") or {}, keywords=str(need.get("query", "")).split()[:5])
                context_extra["extra_reference_lessons"] = knowledge.retrieve(brief, k=3)
        except Exception as e:
            print("প্রয়োজনীয় জিনিস আনা যায়নি:", safe(e))
    fixable = [i for i in issues if i.get("stage") not in ("music", "render")]
    if fixable:
        keep = {k: plan.get(k) for k in ("look_en", "art_style", "music", "ambience", "brief", "cutout")}
        try:
            if plan.get("format") == "explainer":
                new = explainer_writer.revise(plan, fixable)
            else:
                new = agent.revise(plan, [{"scene": i.get("scene"), "problem": i["problem"], "fix": i.get("fix")} for i in fixable],
                                   s["extra"].get("motion_guide"))
            new.update({k: x for k, x in keep.items() if x is not None})
            plan = new
        except Exception as e:
            print("সংশোধন চলেনি:", safe(e))
    elif any(i.get("stage") == "music" for i in issues) and (plan.get("music") or {}).get("choice") != "none":
        plan["music"] = {"choice": "synth"}                       # মিউজিক নিয়ে অভিযোগ: নরম সিন্থে ফেরা
    return {"plan": plan, "attempt": s["attempt"] + 1}

def upload(s):
    best = s["best"]
    plan, video = best["plan"], best["video"]
    status_file = os.path.join(p.JOB, "upload_status.json")
    data = {k: plan.get(k) for k in ("title", "description", "hashtags", "music", "ambience") if plan.get(k) is not None}
    res = upload_tools.publish_video.invoke({"video_path": video, "plan": data, "status_file": status_file})
    complete, report, ids = res["complete"], res["report"], res["ids"]
    notify(f"🎬 {plan['title']}\nনম্বর: {best['total']}/100 (চেষ্টা {best['attempt']})\n\n"
                     + "\n".join(report + compliance.MANUAL), video)
    return {"upload": {"complete": complete, "ids": ids}, "outcome": "uploaded" if complete else "partial"}

def post_check(s):
    checks = compliance.verify(s["upload"]["ids"])
    problems = [f"{pl}: {x}" for pl, xs in checks.items() for x in xs]
    if problems:
        notify("⚠️ আপলোডের পর যাচাই:\n" + "\n".join(problems))
    return {"checks": checks}

def hold(s):
    best = s["best"]
    stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    if store.enabled():
        store.save_held(best["video"], stamp, {"title": best["plan"]["title"], "judge": best["verdict"],
                                               "plan": best["plan"]["scenes"], "attempts": s["attempt"]})
    notify(f"⏸️ আপলোড হয়নি: {best['plan']['title']}\nসেরা নম্বর {best['total']}/100 "
                     f"(সীমা {limits()[1]:.0f}), {s['attempt']} বার সংশোধনের পরও।\n"
                     f"পরামর্শ: {best['verdict'].get('advice_bn', '')}\nভিডিওটি HF dataset-এর held/ ফোল্ডারে আছে।",
                     best["video"])
    return {"outcome": "held"}

def fingerprint(plan):
    cams = [sc.get("camera") for sc in plan["scenes"] if sc.get("camera")]
    return {"title": plan["title"], "format": plan["format"], "mood": plan["mood"], "narrator": plan["narrator"],
            "art_style": plan.get("art_style"), "music": (plan.get("music") or {}).get("choice"),
            "ambience": (plan.get("ambience") or {}).get("query"),
            "content_mode": (plan.get("brief") or {}).get("content_mode"), "topic": (plan.get("brief") or {}).get("topic"),
            "seconds": (plan.get("brief") or {}).get("target_seconds"),
            "camera": max(set(cams), key=cams.count) if cams else None}

def remember(s):
    """ফল সংরক্ষণ: ভিডিও, নম্বর, ছাপ, মিউজিক। পরে আসল ভিউয়ের সাথে নম্বর মিলিয়ে বিচারক শুধরে নেওয়া হয়"""
    best, outcome = s["best"], s.get("outcome")
    plan = best["plan"]
    if outcome in ("uploaded", "partial") and store.enabled():
        stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
        music = {k: v for k, v in (plan.get("music") or {}).items() if k != "path"}
        ambience = {k: v for k, v in (plan.get("ambience") or {}).items() if k != "path"}
        store.save_video(best["video"], stamp, {
            "title": plan["title"], "mood": plan["mood"], "format": plan["format"], "lines": plan["lines"],
            "plan": plan["scenes"], "brief": plan.get("brief"), "experiment": plan.get("experiment", ""),
            "description": plan.get("description"), "posted_at": stamp, "review": [v["total"] for v in s["versions"]],
            "judge": {"total": best["total"], "scores": best["verdict"]["scores"], "attempts": s["attempt"]},
            "fingerprint": fingerprint(plan), "music": music, "ambience": ambience, "checks": s.get("checks"),
            "ids": s.get("upload", {}).get("ids", {})})
    if plan.get("natok") and outcome in ("uploaded", "partial", "held"):
        try:
            natok.mark_used(plan["natok"], outcome)             # একটা নাটক একবারই
        except Exception as e:
            print("নাটক ব্যবহৃত চিহ্নিত করা যায়নি:", safe(e))
    shutil.copy(best["video"], os.path.join(p.JOB, "final.mp4"))   # outbox-এ শেষ কপি রেখে job মুছে ফেলা
    p.finish()
    return {}

# ---------------- গ্রাফ ----------------
def build_graph(checkpointer=None):
    from langgraph.graph import StateGraph, START, END
    g = StateGraph(S)
    for name, fn in (("ingest", ingest), ("decide", decide), ("render", render), ("judge", judge_node),
                     ("advise", advise), ("upload", upload), ("post_check", post_check), ("hold", hold),
                     ("remember", remember)):
        g.add_node(name, fn)
    g.add_edge(START, "ingest")
    g.add_edge("ingest", "decide")
    g.add_edge("decide", "render")
    g.add_edge("render", "judge")
    g.add_conditional_edges("judge", route, {"upload": "upload", "advise": "advise", "hold": "hold"})
    g.add_edge("advise", "render")
    g.add_edge("upload", "post_check")
    g.add_edge("post_check", "remember")
    g.add_edge("hold", "remember")
    g.add_edge("remember", END)
    return g.compile(checkpointer=checkpointer)

def run_new():
    """আগের অসমাপ্ত থ্রেড থাকলে সেখান থেকে, নইলে নতুন; একই থ্রেডে ৩ বারের বেশি ঢুকবে না"""
    from langgraph.checkpoint.sqlite import SqliteSaver
    info = json.load(open(THREAD)) if os.path.exists(THREAD) else None
    if info and info.get("v") != 31:            # পুরোনো রেন্ডার ব্যবস্থার অসমাপ্ত কাজ চলবে না
        for f in (CHECKPOINT, THREAD):
            if os.path.exists(f):
                os.remove(f)
        shutil.rmtree(p.JOB, ignore_errors=True)
        info = None
    if info and info.get("tries", 0) >= 3:
        notify("⚠️ একটা কাজ ৩ বার চেষ্টার পরও শেষ হয়নি, বাদ দিলাম")
        for f in (THREAD, CHECKPOINT):
            if os.path.exists(f):
                os.remove(f)
        shutil.rmtree(p.JOB, ignore_errors=True)
        info = None
    resume = info is not None
    info = info or {"id": uuid.uuid4().hex, "tries": 0, "v": 31}
    info["tries"] += 1
    with open(THREAD, "w") as f:
        json.dump(info, f)
    with SqliteSaver.from_conn_string(CHECKPOINT) as saver:
        app = build_graph(saver)
        cfg = {"configurable": {"thread_id": info["id"]}, "recursion_limit": 40}
        app.invoke(None if resume else {"attempt": 0}, cfg)
    for f in (THREAD, CHECKPOINT):                         # শেষ হলে চেকপয়েন্ট মুছে দেওয়া
        if os.path.exists(f):
            os.remove(f)

def main():
    failed = False
    try:
        if E("MODE") in ("research", "analyze"):
            raise RuntimeError("Learning আলাদা workflow-এ চলে; production workflow-এ MODE=research নিষিদ্ধ")
        run_new()
    except Exception as e:
        notify(f"❌ গ্রাফ থেমেছে, পরের রানে এখান থেকে শুরু হবে: {safe(e)}")
        failed = True
    if failed:
        sys.exit(1)

if __name__ == "__main__":
    main()
