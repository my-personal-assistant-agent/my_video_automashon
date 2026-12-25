"""HF Dataset-এর সব ফাইল নিয়ন্ত্রণ। ওপরে সাধারণ ফাংশন, নিচে LangGraph টুল।"""
import os, io, json
from huggingface_hub import HfApi, hf_hub_download
from langchain_core.tools import tool

E = os.environ.get

def enabled():
    return bool(E("HF_TOKEN") and E("HF_REPO"))

def api():
    a = HfApi(token=E("HF_TOKEN"))
    a.create_repo(E("HF_REPO"), repo_type="dataset", private=True, exist_ok=True)
    return a

def put(name, data):
    body = json.dumps(data, ensure_ascii=False, indent=2).encode()
    api().upload_file(path_or_fileobj=io.BytesIO(body), path_in_repo=name,
                      repo_id=E("HF_REPO"), repo_type="dataset")

def get(name):
    path = hf_hub_download(E("HF_REPO"), name, repo_type="dataset", token=E("HF_TOKEN"),
                           force_download=True)
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def files():
    return api().list_repo_files(E("HF_REPO"), repo_type="dataset")

def records(limit=30):
    names = sorted(n for n in files() if n.startswith("records/"))[-limit:]
    return [(n, get(n)) for n in names]

def latest_report():
    if enabled() and "reports/latest.json" in files():
        return get("reports/latest.json")
    return {}

def save_video(video, stamp, record):
    api().upload_file(path_or_fileobj=video, path_in_repo=f"videos/{stamp}.mp4",
                      repo_id=E("HF_REPO"), repo_type="dataset")
    put(f"records/{stamp}.json", record)

def get_text(name):
    path = hf_hub_download(E("HF_REPO"), name, repo_type="dataset", token=E("HF_TOKEN"), force_download=True)
    with open(path, encoding="utf-8") as f:
        return f.read()

def put_text(name, text):
    api().upload_file(path_or_fileobj=io.BytesIO(text.encode()), path_in_repo=name,
                      repo_id=E("HF_REPO"), repo_type="dataset")

def save_held(video, stamp, record):
    """মান ঊর্ধ্বসীমায় পৌঁছায়নি: আপলোড হয়নি, কিন্তু দেখার জন্য রাখা হলো"""
    api().upload_file(path_or_fileobj=video, path_in_repo=f"held/{stamp}.mp4",
                      repo_id=E("HF_REPO"), repo_type="dataset")
    put(f"held/{stamp}.json", record)

def safe_get(name, default):
    try:
        return get(name)
    except Exception:
        return default

def list_dir(prefix):
    """ফোল্ডারের ফাইল: [(পথ, তারিখ)], নতুন আগে। তারিখ না পেলে নামের উল্টো ক্রমে। ফোল্ডার না থাকলে খালি"""
    from huggingface_hub.hf_api import RepoFile
    prefix = prefix.rstrip("/") + "/"
    try:
        rows = []
        for f in api().list_repo_tree(E("HF_REPO"), path_in_repo=prefix.rstrip("/"), repo_type="dataset", expand=True):
            if isinstance(f, RepoFile):
                lc = getattr(f, "last_commit", None)
                rows.append((f.path, str(getattr(lc, "date", "") or "")))
        return sorted(rows, key=lambda r: (r[1], r[0]), reverse=True)
    except Exception:
        names = sorted((n for n in files() if n.startswith(prefix)), reverse=True)
        return [(n, "") for n in names]

def list_files(prefix):
    """[{path, blob}] (ফাইল বদলেছে কিনা বোঝার জন্য git blob ছাপ সহ); ফোল্ডার না থাকলে খালি"""
    from huggingface_hub.hf_api import RepoFile
    try:
        return [{"path": f.path, "blob": str(getattr(f, "blob_id", "") or "")}
                for f in api().list_repo_tree(E("HF_REPO"), path_in_repo=prefix.rstrip("/"), repo_type="dataset", recursive=True) if isinstance(f, RepoFile)]
    except Exception:
        return []

def put_file(local, name):
    api().upload_file(path_or_fileobj=local, path_in_repo=name, repo_id=E("HF_REPO"), repo_type="dataset")

def get_file(name, dest):
    import shutil
    path = hf_hub_download(E("HF_REPO"), name, repo_type="dataset", token=E("HF_TOKEN"), force_download=True)
    shutil.copy(path, dest)
    return dest

# ---------------- LangGraph টুল ----------------
@tool
def hf_list_files(folder: str) -> list:
    """HF dataset-এর একটি ফোল্ডারের ফাইলের পথ (নতুন আগে)।"""
    return [p for p, _ in list_dir(folder)]

@tool
def hf_read_text(name: str) -> str:
    """HF dataset থেকে একটি লেখা-ফাইল পড়ে।"""
    return get_text(name)

@tool
def hf_write_text(name: str, text: str) -> str:
    """HF dataset-এ লেখা-ফাইল লেখে (থাকলে বদলে দেয়)।"""
    put_text(name, text)
    return name

@tool
def hf_read_json(name: str) -> dict:
    """HF dataset থেকে JSON ফাইল পড়ে।"""
    return {"data": get(name)}

@tool
def hf_write_json(name: str, data: dict) -> str:
    """HF dataset-এ JSON ফাইল লেখে।"""
    put(name, data)
    return name

@tool
def hf_upload_file(local_path: str, name: str) -> str:
    """স্থানীয় ফাইল HF dataset-এ তোলে।"""
    put_file(local_path, name)
    return name

@tool
def hf_download_file(name: str, dest: str) -> str:
    """HF dataset থেকে ফাইল নামিয়ে স্থানীয় পথে রাখে।"""
    return get_file(name, dest)

TOOLS = [hf_list_files, hf_read_text, hf_write_text, hf_read_json, hf_write_json, hf_upload_file, hf_download_file]
