"""প্রতিটি ছবির উৎস ও লাইসেন্স: data/assets/<নাম>.json (HF-এ যায়)। লাইসেন্স অজানা হলে প্রকাশ আটকায়।"""
import os, hashlib
import data_manager as dm

def _name(path):
    return os.path.splitext(os.path.basename(path))[0].removesuffix("_raw")

def record(path, source_type, license, prompt="", **extra):
    try:
        with open(path, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        dm.write(f"data/assets/{_name(path)}.json", {"asset_id": _name(path), "source_type": source_type,
                 "license": license or "license_unknown", "sha256": sha, "prompt_hash": hashlib.sha256(prompt.encode()).hexdigest()[:16] if prompt else None,
                 **extra})
    except OSError as e:
        print("উৎস-তথ্য রাখা যায়নি:", type(e).__name__)

def unknown(paths):
    """রেকর্ডে license_unknown লেখা ছবি। রেকর্ড নেই = আপনার নিজের ভাণ্ডার"""
    return sorted({_name(p) for p in paths if (dm.read(f"data/assets/{_name(p)}.json", {}) or {}).get("license") == "license_unknown"})
