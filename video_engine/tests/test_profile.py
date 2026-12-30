import datetime, json, os, subprocess, tempfile, unittest
from unittest import mock
import render_checks, scene_planner
from learning import profile, strategy

NOW = datetime.datetime(2026, 12, 29, tzinfo=datetime.timezone.utc)

def data(good, bad, start=0):
    records, videos = [], {}
    for n, (conflict, views) in enumerate([("food", good)] * 6 + [("money", bad)] * 6, start):
        records.append({"ids": {"YouTube": str(n)}, "features": {"conflict": conflict}})
        videos[str(n)] = {"platform": "YouTube", "id": str(n), "views": views, "published": "2026-12-01T00:00:00Z"}
    return records, videos

class ProfileTest(unittest.TestCase):
    def test_winner_locked_counted_once_and_small(self):
        state = profile.build({}, *data(1000, 100), [], now=NOW)
        self.assertTrue(state["patterns"]["conflict"]["locked"])
        for day in range(1, 20):
            state = profile.build(state, *data(1000, 100), [], now=NOW + datetime.timedelta(day))
        self.assertEqual(state["videos_used"], 12)
        self.assertEqual(state["patterns"]["conflict"]["value"], "food")
        self.assertLess(len(json.dumps(state)), 2000)

    def test_visual_one_change_per_day(self):
        lessons = [{"meta": {"video_id": str(i), "views": 10}, "analysis": {"camera": "zoom_in", "sound_hit": "on_twist"}} for i in range(6)]
        one = profile.build({}, [], {}, lessons, now=NOW, kind="visual")
        self.assertEqual(len(one["patterns"]), 1)
        two = profile.build(one, [], {}, lessons, now=NOW + datetime.timedelta(1), kind="visual")
        self.assertEqual(len(two["patterns"]), 2)
        self.assertIn("JSON format", profile.brief(two, "visual"))
        pick = {"hook_type": "problem", "angle": "what_if", "length": "mid", "writer_profile": profile.brief(two, "visual")}
        self.assertIn("zoom_in", strategy.guide(pick))

class PlannerTest(unittest.TestCase):
    def test_every_scene_reaches_llm_and_output_shape(self):
        seen = []
        def fake(prompt):
            rows = json.loads(prompt.split("SCENES: ")[1])
            seen.extend(r["i"] for r in rows)
            return {"objects": [], "scenes": [{"i": r["i"], "actions": []} for r in rows]}
        plan = {"scenes": [{"narration_bn": "মা রান্নাঘর থেকে ডাক দিল, রিমা উত্তর দিল না।" * 3, "shot": ["rima"]} for _ in range(48)]}
        with mock.patch.object(scene_planner, "_llm", fake):
            out = scene_planner.plan_actions(plan)
        self.assertEqual(seen, list(range(48)))
        self.assertTrue(all(s["actions"] == [] for s in out["scenes"]))

class RenderCheckTest(unittest.TestCase):
    def test_pass_and_fail(self):
        with tempfile.TemporaryDirectory() as d:
            video = os.path.join(d, "a.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=108x192:d=3", "-f", "lavfi", "-i",
                            "sine=d=3", "-shortest", video], check=True)
            out = os.path.join(d, "qa.json")
            self.assertEqual(render_checks.report(video, [], 3, out, (108, 192))["status"], "pass")
            self.assertEqual(render_checks.report(video, [], 30, out, (1080, 1920))["status"], "fail")
