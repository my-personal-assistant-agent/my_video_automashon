"""HF dataset-এর assets/ ফোল্ডারই একমাত্র ডেটাবেস। প্রতি রানে একবার পুরো ফোল্ডার পড়া হয়, তাই নতুন ফাইল
দিলে কোড না বদলেই ব্যবহার হয়। ASSET_ROOT দিলে HF-এর বদলে স্থানীয় ফোল্ডার (পরীক্ষার জন্য)।

assets/<ধরন>/...          স্থায়ী (মালিকের অনুমোদিত)
assets/pending/<ধরন>/...  এজেন্টের তৈরি; ব্যবহার হয়, তবে একই নামে স্থায়ী ফাইল থাকলে সেটাই"""
import os, re, json, shutil

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(BASE, ".hf_assets", "assets")
KINDS = {"characters": ".svg", "animal": ".svg", "props": ".svg", "scenes": ".svg", "actions": ".json", "effects": ".json"}
ALIAS = {"animals": "animal"}
_state = {"done": False}

def _split(rel):
    """'pending/animal/goat.svg' → ('animal', 'goat.svg', True); অচেনা হলে None"""
    parts = rel.split("/")
    pending = parts[0] == "pending"
    if pending:
        parts = parts[1:]
    if len(parts) < 2 or ".." in parts:
        return None
    kind = ALIAS.get(parts[0], parts[0])
    if kind not in KINDS or not parts[-1].lower().endswith(KINDS[kind]):
        return None
    return kind, "/".join(parts[1:]), pending

def _local(kind, name, pending):
    return os.path.join(CACHE, "pending" if pending else "", kind, *name.split("/"))

def sync(force=False):
    """HF (বা ASSET_ROOT) → স্থানীয় ক্যাশ। বদলানো ফাইলই নামে; মুছে ফেলা ফাইল ক্যাশ থেকেও যায়"""
    if _state["done"] and not force:
        return
    _state["done"] = True
    source = os.environ.get("ASSET_ROOT")
    remote = []                                     # (kind, name, pending, ছাপ, আনার ফাংশন)
    try:
        if source:
            for root, _, files in os.walk(source):
                for f in files:
                    full = os.path.join(root, f)
                    hit = _split(os.path.relpath(full, source).replace(os.sep, "/"))
                    if hit:
                        st = os.stat(full)
                        remote.append((*hit, f"{st.st_mtime_ns}-{st.st_size}", lambda d, s=full: shutil.copy(s, d)))
        else:
            from tools import hf_tools as store
            if not store.enabled():
                return
            for item in store.list_files("assets"):
                hit = _split(item["path"][len("assets/"):])
                if hit:
                    remote.append((*hit, item["blob"], lambda d, p=item["path"]: store.get_file(p, d)))
    except Exception as e:
        print("assets তালিকা পড়া যায়নি:", type(e).__name__, str(e)[:120])
        return
    if not remote:
        return                                      # খালি তালিকা মানে পড়া ব্যর্থও হতে পারে: ক্যাশ মুছব না
    index_path = os.path.join(CACHE, "index.json")
    try:
        with open(index_path, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    new = {}
    for kind, name, pending, blob, get in remote:
        dest = _local(kind, name, pending)
        key = os.path.relpath(dest, CACHE)
        if old.get(key) != blob or not blob or not os.path.exists(dest):
            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                get(dest)
            except Exception as e:
                print("asset নামানো যায়নি:", kind, name, type(e).__name__)
                continue
        new[key] = blob
    for key in set(old) - set(new):
        try:
            os.remove(os.path.join(CACHE, key))
        except OSError:
            pass
    os.makedirs(CACHE, exist_ok=True)
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(new, f)

def files(kind, pending=None):
    """{নাম (ছোট হাতের, extension ছাড়া): পথ}। pending=None: দুটোই, স্থায়ী আগে; False/True: শুধু একটা"""
    sync()
    out = {}
    for flag in ((False, True) if pending is None else (pending,)):
        folder = os.path.join(CACHE, "pending" if flag else "", kind)
        if os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                if f.lower().endswith(KINDS[kind]):
                    out.setdefault(os.path.splitext(f)[0].lower(), os.path.join(folder, f))
    return out

def base_name(stem):
    """goat_2, goat2, goat → goat"""
    return re.sub(r"[_\- ]?\d+$", "", str(stem).lower()) or str(stem).lower()

def variants(name, table):
    """একই নামের সব সংস্করণ, সংখ্যার ক্রমে"""
    name = str(name or "").strip().lower()
    if name in table:
        same = [s for s in table if base_name(s) == name]
        return sorted(same, key=lambda s: (s != name, len(s), s)) if same else [name]
    return sorted((s for s in table if base_name(s) == name), key=lambda s: (len(s), s))

def publish(local, kind, filename):
    """এজেন্টের তৈরি ফাইল → assets/pending/<kind>/ (HF) ও স্থানীয় ক্যাশ। ফল: ক্যাশের পথ"""
    dest = _local(kind, filename, True)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.abspath(local) != os.path.abspath(dest):
        shutil.copy(local, dest)
    try:
        root = os.environ.get("ASSET_ROOT")
        if root:
            target = os.path.join(root, "pending", kind, filename)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy(dest, target)
        else:
            from tools import hf_tools as store
            if store.enabled():
                store.put_file(dest, f"assets/pending/{kind}/{filename}")
        print(f"এজেন্টের তৈরি: assets/pending/{kind}/{filename} (স্থায়ী করতে assets/{kind}/-এ সরান)")
    except Exception as e:
        print("pending-এ রাখা যায়নি:", filename, type(e).__name__)
    return dest
