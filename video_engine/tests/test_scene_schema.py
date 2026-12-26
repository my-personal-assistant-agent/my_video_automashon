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

if __name__ == "__main__":
    unittest.main()
