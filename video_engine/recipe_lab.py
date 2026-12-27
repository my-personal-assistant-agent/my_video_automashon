"""রেসিপি না থাকলে: LLM পরিচিত ধাপ দিয়ে লেখে → কোড যাচাই → আসল রেন্ডার → Gemini ফ্রেম দেখে → pending/ → আপনি অনুমোদন করেন।

  python recipe_lab.py "বঁটিতে সবজি কাটা"
  python recipe_lab.py --approve chop_vegetable
নতুন ইফেক্ট-কোড বা নতুন বস্তু লাগলে কিছু লেখা হয় না; animation/missing.json-এ থাকে।"""
import os, sys, json, shutil, subprocess, tempfile
from animation import recipes as rc
from timeline import timeline_validator as tv
from scene_planner import note_missing
from llm import _llm, image_part, vision_model

PENDING = os.path.join(rc.FOLDER, "pending")

def write(task, problem=""):
    examples = [tv.RECIPES[n] for n in ("eat", "welding", "goat_pull") if n in tv.RECIPES]
    objects = {n: {"tool": bool(d.get("tool")), "points": list(d["points"])} for n, d in tv.TYPES.items()}
    return _llm(
        "Write ONE animation recipe as JSON for a 2D cut-out engine. Data only, no code. Use only the step kinds, body points, "
        f"object types and effects that exist. Steps: {rc.STEPS}. Particle types: {rc.PARTICLES}. Faces: {rc.FACES}. "
        f"Actor points: {json.dumps(rc.ACTOR_POINTS)}. Target points when target is 'cloth' (another character): {rc.TARGET_POINTS}. "
        f"Objects: {json.dumps(objects)}. Total length at most 5 seconds. If the task truly needs a missing object or effect, "
        'return {"missing": "what is needed"}.\n'
        f"Examples: {json.dumps(examples, ensure_ascii=False)}\nTask: {task}"
        + (f"\nYour previous answer was rejected: {problem}" if problem else ""))

def frames(clip, folder, count=7):
    seconds = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", clip], text=True))
    out = []
    for i in range(count):
        path = os.path.join(folder, f"f{i}.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(seconds * (i + .5) / count), "-i", clip,
                        "-frames:v", "1", "-vf", "scale=360:-1", path], check=True)
        out.append(path)
    return out

def review(recipe, task):
    """রেন্ডার করে Gemini-কে দেখানো। ফল: (পাস?, কারণ)"""
    from tests import demo_scene
    name = recipe["name"]
    tv.RECIPES[name] = recipe
    folder = tempfile.mkdtemp()
    _, state = demo_scene.run(folder, render=True, cases={name: demo_scene.case(recipe)})[0]
    clip = state["clips"][0]
    if not os.path.exists(clip):
        return False, "রেন্ডার বা মাপের যাচাই ব্যর্থ"
    res = _llm(f"These are frames in order from a cartoon. Can a viewer tell the character is doing this: {task}? "
               'Return JSON {"understood": true|false, "problem": short}.',
               parts=[image_part(p) for p in frames(clip, folder)], model=vision_model())
    print("রেন্ডার:", clip)
    return res.get("understood") is True, str(res.get("problem", ""))

def create(task):
    problem = ""
    for _ in range(3):
        r = write(task, problem)
        if r.get("missing"):
            note_missing([f"{task}: {r['missing']}"])
            print("নতুন কোড বা বস্তু দরকার, missing.json-এ রাখা হলো:", r["missing"])
            return None
        errors = rc.validate(r, tv.TYPES)
        if not errors and r["name"] in tv.RECIPES:
            errors = [f"name '{r['name']}' আগে থেকেই আছে"]
        if errors:
            problem = "; ".join(errors[:5])
            continue
        try:
            ok, problem = review(r, task)
        except Exception as e:
            ok, problem = False, f"{type(e).__name__}: {e}"
        tv.RECIPES.pop(r["name"], None)
        if ok:
            os.makedirs(PENDING, exist_ok=True)
            path = os.path.join(PENDING, r["name"] + ".json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False, indent=1)
            print("অনুমোদনের অপেক্ষায়:", path)
            return path
    note_missing([task])
    print("পাস করেনি:", problem)

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--approve":
        name = os.path.basename(args[1])
        shutil.move(os.path.join(PENDING, name + ".json"), os.path.join(rc.FOLDER, name + ".json"))
        print("অনুমোদিত:", name)
    elif args:
        create(" ".join(args))
    else:
        print(__doc__)
