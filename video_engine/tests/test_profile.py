import datetime, unittest
from learning import profile, strategy

NOW = datetime.datetime(2026, 12, 29, tzinfo=datetime.timezone.utc)

def data(good, bad):
    records, videos = [], {}
    for n, (conflict, views) in enumerate([("food", good)] * 6 + [("money", bad)] * 6):
        records.append({"ids": {"YouTube": str(n)}, "features": {"conflict": conflict}})
        videos[str(n)] = {"platform": "YouTube", "id": str(n), "views": views, "published": "2026-12-01T00:00:00Z"}
    return records, videos

class ProfileTest(unittest.TestCase):
    def test_winner_is_locked_and_stays(self):
        first = profile.build({}, *data(1000, 100), [], now=NOW)
        self.assertEqual(first["patterns"]["conflict"]["value"], "food")
        self.assertTrue(first["patterns"]["conflict"]["locked"])
        later = profile.build(first, *data(1000, 100), [], now=NOW + datetime.timedelta(1))
        self.assertEqual(later["patterns"]["conflict"]["value"], "food")

    def test_one_change_per_day(self):
        lessons = [{"meta": {"views": 10}, "analysis": {"pace": "fast", "first3s": "action"}}] * 5
        one = profile.build({}, [], {}, lessons, now=NOW)
        self.assertEqual(len(one["patterns"]), 1)
        self.assertEqual(len(profile.build(one, [], {}, lessons, now=NOW)["patterns"]), 1)
        self.assertEqual(len(profile.build(one, [], {}, lessons, now=NOW + datetime.timedelta(1))["patterns"]), 2)

    def test_prompt_and_retention(self):
        text = profile.brief({"patterns": {"pace": {"value": "fast", "locked": True}}})
        pick = {"hook_type": "problem", "angle": "what_if", "length": "mid", "writer_profile": text}
        self.assertIn("do not drop", strategy.guide(pick))
        self.assertEqual(profile.retention_3s([[0.01, 1.0], [0.1, 0.7], [0.5, 0.4]], 30), 0.7)
