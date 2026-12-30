"""studio-র যাচাই ও টুল: LLM, ইন্টারনেট, ব্রাউজার ছাড়া"""
import os, json, tempfile, unittest

SVG = 'xmlns="http://www.w3.org/2000/svg"'

def make_assets(root):
    """পরীক্ষার ন্যূনতম এসেট"""
    def put(rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    shapes = {"torso": (300, 640, 220, 340, 160, 300), "head": (300, 340, 220, 140, 160, 200),
              "uarm_l": (208, 366, 180, 360, 50, 130), "farm_l": (205, 490, 180, 485, 50, 120), "hand_l": (205, 605, 180, 600, 50, 60),
              "uarm_r": (392, 366, 370, 360, 50, 130), "farm_r": (395, 490, 370, 485, 50, 120), "hand_r": (395, 605, 370, 600, 50, 60),
              "thigh_l": (260, 640, 230, 635, 60, 170), "shin_l": (260, 800, 232, 795, 55, 150), "foot_l": (260, 940, 225, 935, 80, 45),
              "thigh_r": (340, 640, 310, 635, 60, 170), "shin_r": (340, 800, 312, 795, 55, 150), "foot_r": (340, 940, 305, 935, 80, 45)}
    views = "".join(f'<g id="view_{v}">' + "".join(f'<g id="{v}_{n}" data-pivot="{px},{py}"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#468"/></g>'
                    for n, (px, py, x, y, w, h) in shapes.items()) + "</g>" for v in ("front", "side"))
    put("characters/rahim.svg", f'<svg {SVG} viewBox="0 0 600 1000" width="600" height="1000" data-name="রহিম" data-voice="male">{views}</svg>')
    put("scenes/yard.svg", f'<svg {SVG} viewBox="0 0 1242 2208" data-ground="0.84" data-person="0.38" data-tags="village yard"><rect width="1242" height="2208" fill="#9cf"/><rect y="1800" width="1242" height="408" fill="#b96"/></svg>')
    put("effects/blue_aura.json", json.dumps({"name": "blue_aura", "about": "blue energy", "layers": [{"kind": "aura", "color": "#2f9bff"}]}))

SHOT = {"id": "s01", "duration": 5, "environment": {"scene": "yard"},
        "actors": [{"id": "rahim", "at": .2, "tracks": [{"t": [0, 2.5], "do": "walk", "to": .5}, {"t": [2.5, 4.5], "do": "wave", "hand": "right"}]}],
        "effects": [{"effect": "blue_aura", "on": "rahim", "t": [3, 4]}],
        "camera": [{"t": 0, "shot": "wide", "target": "rahim"}]}

class StudioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from behaviors import registry
        from studio import tools
        from studio.project import Project
        tmp = tempfile.mkdtemp()
        cls.old = (registry.CACHE, os.environ.get("ASSET_ROOT"), os.environ.get("STUDIO_DIR"))
        registry.CACHE = os.path.join(tmp, "cache")
        os.environ["ASSET_ROOT"], os.environ["STUDIO_DIR"] = os.path.join(tmp, "assets"), os.path.join(tmp, "projects")
        make_assets(os.environ["ASSET_ROOT"])
        registry.sync(force=True)
        from timeline import timeline_validator as tv
        tv.refresh(force=True)
        cls.tools, cls.p = tools, Project("t")
        r = tools.call(cls.p, "set_story", {"title": "t", "characters": [{"id": "rahim", "asset": "rahim"}], "shots": [{"id": "s01", "summary": "হাঁটা"}]})
        assert r["ok"], r

    @classmethod
    def tearDownClass(cls):
        from behaviors import registry
        registry.CACHE = cls.old[0]
        for key, v in zip(("ASSET_ROOT", "STUDIO_DIR"), cls.old[1:]):
            os.environ.pop(key, None)
            if v:
                os.environ[key] = v

    def codes(self, **change):
        shot = json.loads(json.dumps(SHOT))
        shot.update(change)
        r = self.tools.call(self.p, "set_shots", {"shots": [shot]})
        return [e["code"] for e in r.get("errors", {}).get("s01", [])]

    def tracks(self, *rows):
        return [{"id": "rahim", "at": .2, "tracks": list(rows)}]

    def test_good_shot(self):
        self.assertEqual(self.codes(), [])
        tl = self.p.compile("s01")["timeline"]
        self.assertEqual(tl["actors"][0]["actions"][0]["to"][0], .5)        # যেমন লেখা তেমনই

    def test_search(self):
        r = self.tools.call(self.p, "search", {"query": "energy", "kind": "effect"})
        self.assertEqual(r["results"][0]["name"], "blue_aura")

    def test_errors(self):
        walk = {"t": [0, 2], "do": "walk", "to": .5}
        self.assertIn("conflict", self.codes(actors=self.tracks(walk, {"t": [1, 3], "do": "walk", "to": .2})))
        self.assertIn("speed", self.codes(actors=self.tracks({"t": [0, .2], "do": "walk", "to": .9})))
        self.assertIn("still", self.codes(actors=self.tracks(), effects=[]))
        self.assertIn("time", self.codes(actors=self.tracks({"t": [4, 9], "do": "wave", "hand": "left"})))
        self.assertIn("name", self.codes(actors=self.tracks({"t": [0, 3], "do": "fly"})))
        self.assertIn("schema", self.codes(speed=3))

    def test_position_is_not_auto_fixed(self):
        env = {"scene": "yard", "objects": [{"id": "door1", "type": "door", "at": .8}]}
        self.assertIn("position", self.codes(environment=env, actors=self.tracks({"t": [0, 3], "do": "open_door", "target": "door1", "hand": "right"})))

    def test_timeline_page(self):
        self.codes(actors=self.tracks(), effects=[])
        with open(self.tools.call(self.p, "timeline")["html"], encoding="utf-8") as f:
            self.assertIn('class="zone"', f.read())

if __name__ == "__main__":
    unittest.main()
