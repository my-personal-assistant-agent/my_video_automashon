"""প্রতিটি রেসিপি: যাচাই পাস করে, মৌলিক ধাপে ভাঙে, ভুল রেসিপি বাতিল হয়"""
import copy, unittest
from animation import recipes as rc
from timeline import timeline_validator as tv
from tests.demo_scene import case

BG = {"w": 1242, "h": 2208, "ground": .84, "person": .38}

def build(name, state=None, actions=None):
    ids, action, objects = case(tv.RECIPES[name])
    actors = [{"id": i, "x": [.3, .7][n] if len(ids) > 1 else .5, "tall": .55 if i == "goat" else 1.0,
               "rig": "quadruped" if i == "goat" else "human"} for n, i in enumerate(ids)]
    return tv.build([action] if actions is None else actions, objects, actors, "narrator", 3.0, BG, .8, state)

class RecipeTests(unittest.TestCase):
    def test_every_recipe_builds(self):
        self.assertGreaterEqual(set(tv.RECIPES), {"eat", "goat_pull", "fishing", "welding"})
        for name in tv.RECIPES:
            r = build(name)
            self.assertEqual(r["errors"], [], name)
            self.assertTrue(r["timeline"]["ops"], name)
            self.assertTrue(all(o["t1"] >= o["t0"] >= 0 for o in r["timeline"]["ops"]), name)

    def test_attach_ends_at_detach(self):
        ops = build("goat_pull")["timeline"]["ops"]
        hold = next(o for o in ops if o["kind"] == "attach")
        self.assertGreater(hold["t1"], hold["t0"])
        self.assertEqual(sum(o["kind"] == "root" for o in ops), 6)          # ৩ বার × (টান, ঢিল)

    def test_weld_mark_stays_for_next_scene(self):
        first = build("welding")
        self.assertEqual(len(first["state"]["marks"]), 1)
        later = build("welding", first["state"], actions=[])
        self.assertEqual(later["timeline"]["marks"], first["state"]["marks"])

    def test_bad_recipes_are_rejected(self):
        good = tv.RECIPES["eat"]
        for step in ({"do": "explode"}, {"do": "move", "part": "actor.wing", "to": "actor.mouth", "time": 1},
                     {"do": "move", "part": "actor.hand", "to": "actor.mouth", "time": -1}, {"do": "particles", "at": "actor.hand", "type": "lava"}):
            bad = copy.deepcopy(good)
            bad["steps"] = [step]
            self.assertTrue(rc.validate(bad, tv.TYPES), step)

    def test_wrong_body_is_reported(self):
        r = build("eat", actions=[{"actor": "rahim", "type": "goat_pull", "target": "rahim.lungi"}])
        self.assertTrue(r["errors"])

if __name__ == "__main__":
    unittest.main()
