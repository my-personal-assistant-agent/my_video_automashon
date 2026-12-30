"""প্রকল্পের ফোল্ডার: story.json (চরিত্র, শট-তালিকা, সংলাপ), shots/<id>.json, audio/audio.json"""
import os, re, json, hashlib
from behaviors import registry
from . import catalog, compiler

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID = re.compile(r"^[a-z0-9_]{1,40}$")

def read(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default

def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".part", path)

def digest(*parts):
    return hashlib.md5(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]

class Project:
    def __init__(self, name):
        if not ID.match(name):
            raise ValueError("প্রকল্পের নাম: a-z, 0-9, _")
        self.dir = os.path.join(os.environ.get("STUDIO_DIR") or os.path.join(BASE, "studio_projects"), name)

    def path(self, *p):
        return os.path.join(self.dir, *p)

    def story(self):
        s = read(self.path("story.json"))
        if not s:
            raise ValueError("আগে set_story দিন")
        return s

    def shot(self, sid):
        return read(self.path("shots", sid + ".json")) if ID.match(str(sid)) else None

    def audio(self):
        return read(self.path("audio", "audio.json"), {})

    def lines(self):
        """সংলাপ + মাপা দৈর্ঘ্য; লেখা বদলালে পুরোনো অডিও বাতিল"""
        story, audio, out = self.story(), self.audio(), {}
        for ln in story["lines"]:
            a = audio.get(ln["id"])
            if a and a["key"] == digest(ln["text"], ln["actor"], ln.get("emotion")):
                out[ln["id"]] = {**ln, "duration": a["duration"], "path": a["path"]}
        return out

    def actors(self, shot):
        """যাচাইয়ের জন্য প্রতি চরিত্রের রিগের তথ্য (SVG থেকে; ব্রাউজার লাগে না)"""
        story = self.story()
        by_id = {c["id"]: c for c in story["characters"]}
        out = {}
        for a in shot.get("actors") or []:
            c = by_id.get(a.get("id")) if isinstance(a, dict) else None
            if not c:
                continue
            d = catalog.character(c["asset"])
            anchors = {n: True for n in d["anchors"]}
            path = registry.files("characters").get(c["asset"]) or registry.files("animal").get(c["asset"])
            import svg_puppet, xml.etree.ElementTree as ET
            from behaviors import library
            from timeline import timeline_validator as tv
            builtin = library.builtin(svg_puppet.metadata(ET.parse(path).getroot()), tv.TYPES, d["parts"], anchors)
            tall = d["height"] if d["rig"] in ("quadruped", "bird") else {"child": .66, "elder": .94}.get(c.get("voice") or d["voice"], 1.0)
            out[c["id"]] = {"id": c["id"], "tall": tall, "rig": d["rig"], "parts": d["parts"], "anchors": anchors, "builtin": builtin}
        return out

    def background(self, shot):
        """মাপ: মঞ্চের পটভূমি ফ্রেমের ১.১৫ গুণ (scenery.render-এর সাথে একই হিসাব)"""
        import frame
        d = catalog.scene((shot.get("environment") or {}).get("scene"))
        W, H = (round(v * 1.15) for v in frame.size())
        import xml.etree.ElementTree as ET
        _, _, w, h = [float(v) for v in ET.parse(registry.files("scenes")[d["name"]]).getroot().get("viewBox").split()]
        k = max(W / w, H / h)
        return {"w": W, "h": H, "ground": (d["ground"] * h * k + H - h * k) / H, "person": d["person"] * h * k / H}

    def compile(self, sid):
        shot = self.shot(sid)
        if shot is None:
            return {"timeline": None, "talk": [], "spans": [], "duration": 0,
                    "errors": [{"code": "missing", "at": sid, "message": "শটের JSON লেখা হয়নি", "t": None, "who": None}]}
        try:
            res = compiler.compile_shot(shot, self.actors(shot), self.background(shot), self.lines())
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            res = {"timeline": None, "talk": [], "spans": [], "duration": 0,
                   "errors": [{"code": "schema", "at": sid, "message": f"{type(e).__name__}: {e}", "t": None, "who": None}]}
        return res

    def validate(self, ids=None):
        """{শট: [ভুল]}; পরপর তিন শট একই হলে তৃতীয়টায় 'repeat'; বাদ পড়া সংলাপও ভুল"""
        order = [s["id"] for s in self.story()["shots"]]
        report, sigs = {}, []
        for sid in order:
            shot = self.shot(sid)
            res = self.compile(sid)
            errors = list(res["errors"])
            sigs.append(compiler.signature(shot) if shot else None)
            if len(sigs) >= 3 and sigs[-1] and sigs[-1] == sigs[-2] == sigs[-3] and "repeat" not in (shot.get("allow") or []):
                errors.append({"code": "repeat", "at": sid, "message": "পরপর তিনবার একই শট; ক্যামেরা বা কাজ বদলান", "t": None, "who": None})
            if shot:
                used = {d.get("line") for d in shot.get("dialogue") or [] if isinstance(d, dict)}
                for ln in self.story()["lines"]:
                    if ln["shot"] == sid and ln["id"] not in used:
                        errors.append({"code": "name", "at": "dialogue", "message": f"সংলাপ {ln['id']} বাদ পড়েছে", "t": None, "who": ln["actor"]})
            report[sid] = errors
        return {s: report[s] for s in (ids or order) if s in report}
