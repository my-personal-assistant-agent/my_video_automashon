"""HF Dataset: ভিডিও, তথ্য আর রিপোর্ট"""
import os, io, json
from huggingface_hub import HfApi, hf_hub_download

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
