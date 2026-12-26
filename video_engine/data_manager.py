"""ডেটা ম্যানেজার এজেন্ট (LangGraph): কাজের শুরুতে HF dataset থেকে সব ডেটা আনে, শেষে দরকারি ডেটা ফেরত রাখে।

pull: connect → download      push: collect → commit (এক কমিটে সব)
অন্য এজেন্টরা HF-এ সরাসরি না গিয়ে read()/write() ব্যবহার করে; লোকাল কপি hf_cache/-এ।
নিরাপত্তা: আনা ব্যর্থ হলে push বন্ধ থাকে, যাতে খালি ডেটা দিয়ে পুরোনো ডেটা চাপা না পড়ে।
"""
import os, json
from typing import TypedDict
from tools import hf_tools as store
from tools.net import safe

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "hf_cache")
PATTERNS = ["data/*", "records/*.json", "reports/*.json", "knowledge/*", "human/*", "skills/*", "natok/*"]
_dirty, _pull_failed = set(), False

def path(name):
    return os.path.join(CACHE, *name.split("/"))

def read(name, default=None):
    try:
        with open(path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default

def write(name, data):
    p = path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".part", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(p + ".part", p)
    _dirty.add(name)

def names(prefix):
    root = path(prefix.rstrip("/"))
    if not os.path.isdir(root):
        return []
    return sorted(f"{prefix.rstrip('/')}/{f}" for f in os.listdir(root) if f.endswith(".json"))

class S(TypedDict, total=False):
    ok: bool; files: list

def connect(s):
    if not store.enabled():
        print("ডেটা ম্যানেজার: HF_TOKEN/HF_REPO নেই, শুধু লোকাল ডেটা")
        return {"ok": False}
    return {"ok": True}

def download(s):
    global _pull_failed
    if not s["ok"]:
        return {}
    try:
        from huggingface_hub import snapshot_download
        store.api()                                        # dataset না থাকলে বানায়
        snapshot_download(os.environ["HF_REPO"], repo_type="dataset", token=os.environ["HF_TOKEN"],
                          local_dir=CACHE, allow_patterns=PATTERNS)
        _pull_failed = False
        print("ডেটা ম্যানেজার: HF থেকে ডেটা আনা হলো")
    except Exception as e:
        _pull_failed = True
        print("ডেটা ম্যানেজার: আনা ব্যর্থ, এই রানে HF-এ লেখা হবে না:", safe(e))
    return {}

def collect(s):
    return {"files": sorted(n for n in _dirty if os.path.exists(path(n)))}

def commit(s):
    if not s["files"] or not store.enabled() or _pull_failed:
        return {}
    try:
        from huggingface_hub import CommitOperationAdd
        store.api().create_commit(os.environ["HF_REPO"], repo_type="dataset", commit_message=f"agent data: {len(s['files'])} files",
                                  operations=[CommitOperationAdd(path_in_repo=n, path_or_fileobj=path(n)) for n in s["files"]])
        _dirty.difference_update(s["files"])
        print(f"ডেটা ম্যানেজার: {len(s['files'])}টা ফাইল HF-এ সেভ")
    except Exception as e:
        print("ডেটা ম্যানেজার: সেভ ব্যর্থ:", safe(e))
    return {}

def _graph(steps):
    from langgraph.graph import StateGraph, START, END
    g = StateGraph(S)
    prev = START
    for fn in steps:
        g.add_node(fn.__name__, fn)
        g.add_edge(prev, fn.__name__)
        prev = fn.__name__
    g.add_edge(prev, END)
    return g.compile()

def pull():
    _graph((connect, download)).invoke({})

def push():
    _graph((collect, commit)).invoke({})
