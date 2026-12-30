"""Remotion দিয়ে দৃশ্যের (শব্দহীন) mp4: spec-গুলো jobs.json-এ লিখে remotion/render.mjs চালায়।"""
import os, json, shutil, subprocess, tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(BASE, "remotion")
SOURCES = ("remotion/render.mjs", "remotion/src/index.jsx", "remotion/src/SceneGraph.jsx", "remotion/src/Captions.jsx",
           "remotion/src/Motion.jsx", "remotion/package.json")

def install():
    """node_modules না থাকলে একবার npm install"""
    if os.path.isdir(os.path.join(APP, "node_modules", "@remotion", "renderer")):
        return
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("Node.js/npm নেই: Remotion চালাতে Node 18+ লাগে")
    subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=APP, check=True)

def render(jobs, files, modules, font, size, placeholder, budget_s, step=1, crf=20, preset="medium"):
    """jobs: [(spec, out.mp4)]; spec-এর ঠিকানা placeholder + "f/<key>", files: {key: স্থানীয় পথ}।
    কোনো দৃশ্য ব্যর্থ হলে তার mp4 থাকে না, পাশে .error.json থাকে। সময়-সীমা পেরোলে RuntimeError।"""
    install()
    served = {**{m: os.path.join(BASE, m) for m in modules}, **{"f/" + k: v for k, v in files.items()}}
    if font:
        served["font.ttf"] = font
    cfg = {"width": size[0], "height": size[1], "placeholder": placeholder, "scripts": list(modules), "files": served,
           "budgetMs": int(budget_s * 1000), "step": step, "crf": crf, "preset": preset,
           "jobs": [{"spec": spec, "out": os.path.abspath(out)} for spec, out in jobs]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)
    try:
        code = subprocess.run([shutil.which("node") or "node", "render.mjs", f.name], cwd=APP).returncode
    finally:
        os.remove(f.name)
    if code == 3:
        raise RuntimeError("রেন্ডারের সময়-সীমা শেষ")
    if code not in (0, 2):
        raise RuntimeError(f"Remotion রেন্ডার বন্ধ হয়ে গেছে (exit {code})")
