"""এজেন্টের স্কিল: HF dataset-এর skills/ ফোল্ডার (ডেটা ম্যানেজার নামায়, এজেন্টরা লোকাল কপি থেকে পড়ে)।
- skills/skill.md  : আপনার লেখা নোট (মুক্ত লেখা)। এজেন্ট শুধু <!-- AGENT:START --> ... <!-- AGENT:END --> অংশটুকু লেখে, বাকিটা কখনো ছোঁয় না।
- skills/skill.json: স্কিলের তালিকা। "source": "human" গুলো আপনার (এজেন্ট বদলায় না), "source": "agent" গুলো এজেন্ট ভিডিও দেখে বানায়/মার্জ করে।
- skills/ ফোল্ডারে আরও যেকোনো .md/.json দিলে সেগুলোও আপনার স্কিল হিসেবে পড়া হয়।
স্কিল = পরিচালকের কাজের কৌশল (কখন কী করব, কী এড়াব)। স্ক্রিপ্ট/কপি নয়।"""
import os, re, json, datetime
from tools import hf_tools as store
from llm import _llm
from tools.net import safe

DIR, MD, JS = "skills/", "skills/skill.md", "skills/skill.json"
OLD = "skill/"                       # আগের ফোল্ডার: প্রথমবার skills/-এ কপি হয়
SEEDS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skill_seeds")
A0, A1 = "<!-- AGENT:START -->", "<!-- AGENT:END -->"
MAX_AGENT = 30

def _read_md():
    try:
        return store.get_text(MD)
    except Exception:
        return ""

def _items_from(obj, source):
    rows = obj.get("skills") if isinstance(obj, dict) else obj
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and (r.get("title") or r.get("do")):
            r = dict(r)
            r.setdefault("source", source)
            out.append(r)
        elif isinstance(r, str) and r.strip():
            out.append({"title": r.strip()[:80], "do": [r.strip()], "source": source})
    return out

def seed():
    """HF-এ skills/ তৈরি: আগে পুরোনো skill/ কপি, তারপর repo-র skill_seeds/-এর যে ফাইল নেই শুধু সেগুলো। আপনার বদল কখনো চাপা পড়ে না"""
    if not store.enabled():
        return
    try:
        have = {p for p, _ in store.list_dir(DIR)}
        for path, _ in store.list_dir(OLD):
            if path.endswith((".md", ".json")) and DIR + path[len(OLD):] not in have:
                store.put_text(DIR + path[len(OLD):], store.get_text(path))
                have.add(DIR + path[len(OLD):])
        for name in sorted(os.listdir(SEEDS)):
            if DIR + name not in have:
                with open(os.path.join(SEEDS, name), encoding="utf-8") as f:
                    store.put_text(DIR + name, f.read())
    except Exception as e:
        print("স্কিল HF-এ রাখা যায়নি:", safe(e))

def read(names, limit=3000):
    """নামানো কপি (hf_cache/skills/) থেকে; না থাকলে repo-র seed"""
    import data_manager
    out, share = [], limit // max(len(names), 1)
    for n in names:
        for path in (data_manager.path(f"skills/{n}.md"), os.path.join(SEEDS, n + ".md")):
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    out.append(f.read()[:share])
                break
    return "\n".join(out)

def load():
    """(মানুষের লেখা মুক্ত পাঠ্য, স্কিলের তালিকা)। ফোল্ডার না থাকলে খালি"""
    if not store.enabled():
        text = []
        try:
            for name in sorted(os.listdir(SEEDS)):
                if name.endswith(".md"):
                    with open(os.path.join(SEEDS, name), encoding="utf-8") as f:
                        text.append(f.read().strip())
        except OSError:
            pass
        return "\n\n".join(x for x in text if x), []
    text, items = [], []
    for path, _ in store.list_dir(DIR):
        try:
            if path == MD:
                raw = _read_md()
                human = re.sub(re.escape(A0) + r".*?" + re.escape(A1), "", raw, flags=re.S).strip()
                if human:
                    text.append(human)
            elif path.endswith(".md"):
                text.append(store.get_text(path).strip())
            elif path.endswith(".json"):
                items += _items_from(store.get(path), "human")      # source লেখা না থাকলে আপনার ধরা হয়; এজেন্ট নিজের ঢোকানোতে সবসময় "agent" লেখে
        except Exception as e:
            print("স্কিল পড়া যায়নি:", path, safe(e))
    return "\n\n".join(t for t in text if t), items

def prompt(limit=5200):
    """এজেন্টের প্রম্পটে বসানোর সংক্ষিপ্ত স্কিল-পাঠ। আপনারগুলো আগে ও পুরো; এজেন্টেরগুলো নম্বর অনুযায়ী সেরা কয়েকটা"""
    try:
        text, items = load()
    except Exception as e:
        print("স্কিল লোড ব্যর্থ:", safe(e))
        return ""
    human = [i for i in items if i.get("source") != "agent"]
    agent = sorted([i for i in items if i.get("source") == "agent"], key=lambda i: -float(i.get("confidence", 0.5) or 0))[:12]
    parts = []
    if text:
        parts.append("OWNER SKILL NOTES:\n" + text[:2600])
    for tag, rows in (("OWNER SKILL", human), ("LEARNED SKILL", agent)):
        for r in rows:
            parts.append(f"{tag} [{r.get('title', '')}] when: {r.get('when', '')} | do: {'; '.join(map(str, r.get('do', [])))[:300]}"
                         f" | avoid: {'; '.join(map(str, r.get('avoid', [])))[:200]}")
    out = "\n".join(parts)
    return out[:limit]

LEARN = """You maintain the SKILLS of a Bangla short-video director agent. A skill is reusable craft: when to use it,
what to do, what to avoid. Never a script, joke text, lyric or copied wording.
Current skills (source "human" are owner-written: never edit, remove or duplicate them; source "agent" are yours): %s
Newly studied videos (compact analyses): %s
Return JSON {"skills": [ ... ]} = the FULL updated list of source "agent" skills only (max %d). Each item:
{"id": short ascii slug, "title": short Bangla or English, "when": one line, "do": [1-4 concrete imperatives],
 "avoid": [0-3], "evidence": [video ids or "own result"], "confidence": 0.0-1.0}.
Merge duplicates, keep skills that stay supported, drop contradicted or weak ones, add at most 6 new skills from the new videos."""

def learn(lessons, why="videos"):
    """নতুন দেখা ভিডিওর পাঠ (compact JSON লাইন) থেকে স্কিল তালিকা হালনাগাদ করে skill/skill.json ও skill/skill.md-এর এজেন্ট-অংশ লেখে"""
    if not lessons or not store.enabled():
        return
    _, items = load()
    human = [i for i in items if i.get("source") != "agent"]
    agent = [i for i in items if i.get("source") == "agent"]
    res = _llm(LEARN % (json.dumps(human + agent, ensure_ascii=False)[:9000],
                                         json.dumps(lessons, ensure_ascii=False)[:9000], MAX_AGENT))
    today = datetime.date.today().isoformat()
    new = []
    for r in (res.get("skills") if isinstance(res, dict) else res) or []:
        if not isinstance(r, dict) or not r.get("title"):
            continue
        new.append({"id": re.sub(r"[^a-z0-9_-]", "", str(r.get("id", "")).lower())[:40] or f"s{len(new)}",
                    "title": str(r["title"])[:90], "when": str(r.get("when", ""))[:200],
                    "do": [str(x)[:220] for x in r.get("do", [])][:4], "avoid": [str(x)[:180] for x in r.get("avoid", [])][:3],
                    "evidence": [str(x)[:20] for x in r.get("evidence", [])][:6],
                    "confidence": min(max(float(r.get("confidence", 0.5) or 0.5), 0), 1), "source": "agent", "updated": today})
    new = new[:MAX_AGENT]
    if not new:
        return
    store.put(JS, human_in_json(human) + new)
    block = [A0, "## এজেন্টের শেখা স্কিল (স্বয়ংক্রিয়, এই অংশ হাতে বদলাবেন না)", ""]
    for r in new:
        block += [f"### {r['title']}", f"- কখন: {r['when']}"] + [f"- করুন: {x}" for x in r["do"]] + [f"- এড়ান: {x}" for x in r["avoid"]] + [""]
    block.append(A1)
    raw = _read_md()
    if A0 in raw and A1 in raw:
        out = re.sub(re.escape(A0) + r".*?" + re.escape(A1), "\n".join(block).replace("\\", "\\\\"), raw, flags=re.S)
    else:
        out = (raw.rstrip() + "\n\n" if raw.strip() else "# আমার স্কিল\n(এখানে নিজের স্কিল লিখুন; নিচের এজেন্ট-অংশ ছাড়া সব আপনার)\n\n") + "\n".join(block)
    store.put_text(MD, out)
    print(f"স্কিল হালনাগাদ ({why}): মোট এজেন্ট-স্কিল {len(new)}টা")

def human_in_json(human):
    """skill.json-এ আপনার লেখা স্কিলগুলো হুবহু রেখে দেওয়া (skill.json থেকে পড়া অংশ)"""
    try:
        raw = store.get(JS)
    except Exception:
        return []
    return [i for i in _items_from(raw, "human") if i.get("source") != "agent"]
