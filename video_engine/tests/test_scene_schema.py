import unittest
from timeline import timeline_validator as tv

BG = {"w": 768, "h": 1344, "ground": .84, "person": .38}
ACTOR = [{"id": "a", "x": .75, "tall": 1.0}]
DOOR = [{"id": "d", "type": "door", "place": "left"}]

def build(actions, objects=DOOR, state=None):
    return tv.build(actions, objects, ACTOR, "a", 2.0, BG, 1.0, state)

class SceneTests(unittest.TestCase):
    def test_hidden_speaker_is_rejected(self):
        r = build([{"actor": "a", "type": "open_door", "target": "d"}, {"actor": "a", "type": "enter_room", "target": "d"}])
        self.assertTrue(r["errors"], "ঘরে ঢোকার পর বক্তা অদৃশ্য, কথা বলতে পারে না")

    def test_speak_then_enter(self):
        r = build([{"actor": "a", "type": "open_door", "target": "d"}, {"actor": "a", "type": "speak"},
                   {"actor": "a", "type": "enter_room", "target": "d"}])
        self.assertEqual(r["errors"], [])
        self.assertGreater(r["lead"], 1)
        self.assertEqual(r["state"]["objects"]["d"]["state"], "open")
        self.assertTrue(r["state"]["actors"]["a"]["hidden"])

    def test_rejects_bad_input(self):
        for bad in ([{"actor": "a", "type": "fly"}], [{"actor": "a", "type": "open_door", "target": "nope"}],
                    [{"actor": "a", "type": "wave", "duration": -1}], [{"actor": "a", "type": "enter_room", "target": "d"}]):
            self.assertIsNone(build(bad)["timeline"], bad)

    def test_continuity(self):
        first = build([{"actor": "a", "type": "open_door", "target": "d"}])
        again = build([{"actor": "a", "type": "open_door", "target": "d"}], state=first["state"])
        self.assertTrue(again["errors"])
        self.assertEqual(build([{"actor": "a", "type": "close_door", "target": "d"}], state=first["state"])["errors"], [])

    def test_cup(self):
        objects = [{"id": "t", "type": "table", "place": "center"}, {"id": "c", "type": "cup", "on": "t"}]
        r = build([{"actor": "a", "type": "pick_up", "target": "c"}, {"actor": "a", "type": "put_down", "target": "t"}], objects)
        self.assertEqual(r["errors"], [])
        self.assertIsNone(r["state"]["actors"]["a"]["holding"])

class StrictTests(unittest.TestCase):
    def test_missing_action_fails(self):
        from qa import animation_checks as ac
        tl = build([{"actor": "a", "type": "open_door", "target": "d"}])["timeline"]
        still = {"t": 0, "k": 0, "objects": {"d": {"state": "closed"}}, "actors": [{"id": "a", "h": 500, "action": "idle", "walk": 0, "sit": 0,
                 "alpha": 1, "foot_gap": 0, "speaking": False, "x": 500, "v": .8}]}
        q = ac.check([still], tl)
        self.assertEqual((q["actions_done"], q["object_states"]), ("fail", "fail"))
        self.assertTrue(ac.failed(q))

if __name__ == "__main__":
    unittest.main()
