"""আগে প্ল্যান, পরে আঁকা: খারাপ কাজটাই বাদ যায়, বাকিগুলো থাকে; ভাঙা মঞ্চ চুপচাপ গিলে ফেলা হয় না"""
import unittest
from unittest import mock
import video_shuter as vs
import xml.etree.ElementTree as ET
import scenery
from animation import recipes as rc

class PlanTests(unittest.TestCase):
    def plan(self, actions, judge):
        s = {"plan": {"scenes": [{"actions": actions}]}}
        def timeline(plan, sc, spec, world):
            return [why for a in sc["actions"] if (why := judge(a["type"]))]
        with mock.patch.object(vs, "scene_spec", lambda s, i: {}), mock.patch.object(vs, "add_timeline", timeline), \
             mock.patch.object(vs.scene_planner, "repair", lambda *a: False):
            return vs.plan_scene(s, 0, {}, lambda spec: None), s["plan"]["scenes"][0]["actions"]

    def test_only_the_bad_action_is_dropped(self):
        (_, _, _, dropped, _), kept = self.plan([{"type": "wave"}, {"type": "fly"}, {"type": "speak"}], lambda t: "bad" if t == "fly" else None)
        self.assertEqual([a["type"] for a in kept], ["wave", "speak"])
        self.assertEqual([a["type"] for a, _ in dropped], ["fly"])

    def test_broken_stage_is_reported(self):
        with self.assertRaises(RuntimeError):
            self.plan([{"type": "wave"}, {"type": "speak"}], lambda t: "rig: মাপা যায়নি KeyError")

    def test_zero_person_height_is_repaired(self):
        self.assertEqual(vs._fraction(0, .12, .8, .38, "person"), .38)
        self.assertEqual(vs._fraction(.5, .12, .8, .38, "person"), .5)
        self.assertEqual(scenery._meta(ET.fromstring('<svg data-person="0"/>'), "data-person", .1, .8, .38), .38)

    def test_universal_animal_action_may_move_its_rig_parts(self):
        action = {"name": "butt", "roles": {"actor": "quadruped"}, "steps": [{"do": "rotate", "part": "actor.neck", "angle": .5, "time": .4}]}
        self.assertEqual(rc.validate(action, {}), [])

if __name__ == "__main__":
    unittest.main()
