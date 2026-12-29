"""Unified Behavior: নতুন ফাইল নিজে থেকে ধরা, অংশ-লক, ক্ষমতা-যাচাই, pending-এর অগ্রাধিকার। ইন্টারনেট/ব্রাউজার লাগে না"""
import os, json, tempfile, unittest
from unittest import mock
from behaviors import registry, library, scheduler
from timeline import timeline_validator as tv

GLOW = {"name": "test_glow", "layers": [{"kind": "glow", "color": "#ffffff"}]}
BG = {"w": 1242, "h": 2208, "ground": .84, "person": .38}
HANDS = ["head", "torso", "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r"]

class BehaviorTests(unittest.TestCase):
    def setUp(self):
        self.src, cache = tempfile.mkdtemp(), tempfile.mkdtemp()
        for p in (mock.patch.object(registry, "CACHE", cache), mock.patch.dict(os.environ, {"ASSET_ROOT": self.src}),
                  mock.patch.dict(registry._state, {"done": False}), mock.patch.dict(tv.FX_LIBRARY, {"test_glow": GLOW})):
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(tv._loaded.clear)
        tv._loaded[:] = [True]                     # এই পরীক্ষায় HF থেকে আবার পড়া নয়

    def put(self, rel, data):
        path = os.path.join(self.src, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def build(self, actions, rig="human", parts=HANDS):
        return tv.build(actions, [], [{"id": "a", "x": .5, "tall": 1, "rig": rig, "parts": parts}], "narrator", 2.0, BG)

    def test_new_file_is_picked_up_and_approved_wins(self):
        self.put("pending/effects/x.json", {**GLOW, "name": "x", "about": "agent"})
        self.assertEqual(library.effects()["x"]["about"], "agent")
        self.put("effects/x.json", {**GLOW, "name": "x", "about": "owner"})
        registry.sync(force=True)
        self.assertEqual(library.effects()["x"]["about"], "owner")

    def test_numbered_variants(self):
        table = {"goat_2": 2, "goat": 1, "goatherd": 3}
        self.assertEqual(registry.variants("goat", table), ["goat", "goat_2"])

    def test_parallel_only_for_free_body_parts(self):
        wave = {"actor": "a", "type": "wave", "hand": "right"}
        for second, together in (("left", True), ("right", False)):
            res = self.build([wave, {**wave, "hand": second, "with": "previous"}])
            first, other = res["timeline"]["actors"][0]["actions"][:2]
            self.assertEqual(first["t0"] == other["t0"], together, second)

    def test_effect_works_without_hands_but_hand_action_does_not(self):
        res = self.build([{"actor": "a", "type": "test_glow"}], rig="bird", parts=["body", "head"])
        self.assertEqual(res["errors"], [])
        self.assertEqual([o["name"] for o in res["timeline"]["ops"] if o["kind"] == "fx"], ["test_glow"])
        sequences = {"loop": {"name": "loop", "sequence": [{"type": "loop"}]}}
        with mock.patch.dict(tv.SEQUENCES, sequences):
            self.assertTrue(self.build([{"actor": "a", "type": "loop"}])["errors"])

    def test_bad_effect_is_rejected(self):
        for bad in ({"name": "a"}, {**GLOW, "layers": [{"kind": "explode"}]}, {**GLOW, "layers": [{"kind": "glow", "size": 99}]}):
            self.assertTrue(library.check_effect(bad), bad)

if __name__ == "__main__":
    unittest.main()
