import os, random, datetime, unittest
from unittest import mock
import llm
from learning import strategy
from timeline import timeline_validator as tv

class Reply:
    def __init__(self, code, data=None):
        self.status_code, self.ok, self.text, self._data = code, code == 200, str(data), data or {}
    def json(self):
        return self._data

OK = {"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}]}

class RouterTests(unittest.TestCase):
    def setUp(self):
        for box in (llm._cool, llm._strikes, llm._dead_models, llm._dead_keys, llm._sent):
            box.clear()
        self.clock, self.calls = [1000.0], []
        env = {"GEMINI_API_KEY": "k1", "GEMINI_API_KEY_2": "k2", "GEMINI_API_KEY_3": "k3",
               "GEMINI_MODEL": "lite", "GEMINI_VISION_MODEL": "big"}
        for p in (mock.patch.dict(os.environ, env, clear=True),
                  mock.patch.object(llm.time, "time", lambda: self.clock[0]),
                  mock.patch.object(llm.time, "sleep", lambda s: self.clock.__setitem__(0, self.clock[0] + s))):
            p.start()
            self.addCleanup(p.stop)

    def serve(self, answer):
        def post(url, headers, **kw):
            model = url.split("/models/")[1].split(":")[0]
            self.calls.append((model, headers["x-goog-api-key"]))
            return answer(model, headers["x-goog-api-key"])
        p = mock.patch.object(llm.requests, "post", post)
        p.start()
        self.addCleanup(p.stop)

    def test_busy_model_is_skipped_next_time(self):
        self.serve(lambda m, k: Reply(503) if m == "big" else Reply(200, OK))
        self.assertEqual(llm._llm("x", model="big"), {"a": 1})
        self.assertEqual([m for m, _ in self.calls], ["big", "big", "lite"])
        self.calls.clear()
        llm._llm("x", model="big")
        self.assertEqual([m for m, _ in self.calls], ["lite"])
        self.clock[0] += 700
        self.calls.clear()
        llm._llm("x", model="big")          # বিশ্রাম শেষে একবার পরখ, ব্যর্থ হলে সঙ্গে সঙ্গে বিকল্প
        self.assertEqual([m for m, _ in self.calls], ["big", "lite"])

    def test_quota_rotates_key(self):
        self.serve(lambda m, k: Reply(429) if k == "k1" else Reply(200, OK))
        llm._llm("x")
        llm._llm("x")
        self.assertEqual([k for _, k in self.calls], ["k1", "k2", "k2"])

    def test_bad_key_and_missing_model(self):
        self.serve(lambda m, k: Reply(404) if m == "big" else Reply(403) if k == "k1" else Reply(200, OK))
        llm._llm("x", model="big")
        self.assertEqual(self.calls, [("big", "k1"), ("lite", "k1"), ("lite", "k2")])

    def test_tts_never_falls_back_to_text_model(self):
        self.serve(lambda m, k: Reply(503))
        with self.assertRaises(RuntimeError):
            llm._llm_raw("tts", {"contents": [], "generationConfig": {"responseModalities": ["AUDIO"]}})
        self.assertEqual({m for m, _ in self.calls}, {"tts"})

    def test_broken_json_is_retried(self):
        answers = [Reply(200, {"candidates": [{"content": {"parts": [{"text": "{oops"}]}}]}), Reply(200, OK)]
        self.serve(lambda m, k: answers.pop(0))
        self.assertEqual(llm._llm("x"), {"a": 1})

class PlacementTests(unittest.TestCase):
    def test_room_no_longer_breaks_the_scene(self):
        objects = [{"id": "d", "type": "door", "place": "room"}, {"id": "t", "type": "table", "place": "room"},
                   {"id": "c", "type": "cup", "place": "room", "on": "table"}]
        r = tv.build([], objects, [{"id": "a", "x": .75, "tall": 1.0}], "a", 2.0,
                     {"w": 768, "h": 1344, "ground": .84, "person": .38})
        self.assertEqual(r["errors"], [])
        self.assertEqual(set(r["state"]["objects"]), {"d", "t", "c"})

class StrategyTests(unittest.TestCase):
    def data(self):
        now = datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc)
        own, records = {}, []
        for i in range(12):
            good = i % 2 == 0
            own[f"YouTube:{i}"] = {"platform": "YouTube", "id": str(i), "published": "2026-12-10T00:00:00Z",
                                   "views": 1000 + i if good else 10 + i, "avg_watch_percent": 80 if good else 20}
            records.append({"ids": {"youtube": str(i)}, "posted_at": "20261210_000000", "mood": "funny" if good else "sad",
                            "brief": {"content_mode": "story" if good else "info", "target_seconds": 18 if good else 40}})
        return now, own, records

    def test_learns_and_prefers_winners(self):
        now, own, records = self.data()
        board = strategy.learn(records, own, now)
        self.assertEqual(board["videos_used"], 12)
        self.assertGreater(board["arms"]["content_mode"]["story"]["score"], board["arms"]["content_mode"]["info"]["score"])
        rng = random.Random(1)
        picks = [strategy.choose(board, rng=rng)["content_mode"] for _ in range(400)]
        self.assertGreater(picks.count("story"), 3 * picks.count("info"))

    def test_cold_start_and_little_data(self):
        self.assertIn(strategy.choose({})["content_mode"], strategy.MODES)
        now, own, records = self.data()
        self.assertEqual(strategy.learn(records[:2], dict(list(own.items())[:2]), now)["videos_used"], 0)

    def test_script_gate(self):
        self.assertTrue(strategy.script_problem(["এক দুই", "এক দুই।"]))
        self.assertEqual(strategy.script_problem(["এক দুই", "তিন চার"]), "")

if __name__ == "__main__":
    unittest.main()

class ExplainerTests(unittest.TestCase):
    def test_bad_design_still_renders_something_valid(self):
        from explainer import scene
        v = scene.clean({"layout": "bars", "items": [{"icon": "abc", "label": "x"}], "enter": "teleport"}, 0)
        self.assertEqual(v["items"][0]["icon"], "💡")
        self.assertIn(v["layout"], scene.LAYOUTS)
        self.assertNotEqual(v["layout"], "bars")          # সংখ্যা ছাড়া চার্ট নয়
        self.assertIn(v["enter"], scene.ENTERS)
        self.assertEqual(scene.clean(None, 3)["layout"], "hero")

    def test_plan_from_llm_answer(self):
        from explainer import writer
        out = {"title": "ট", "scenes": [{"narration_bn": f"লাইন {w}", "visual": {"layout": "hero"}} for w in "কখগঘঙচ"]}
        plan = writer.build_plan(out, {"topic": "t"}, {"hook_type": "question"})
        self.assertEqual((plan["format"], len(plan["scenes"]), plan["brief"]["hook_type"]), ("explainer", 6, "question"))

    def test_learns_from_viral_and_ignores_tiny_own_data(self):
        rows = [{"views": 5_000_000 if i % 2 else 60_000, "like_rate": .05, "depth": "deep", "seconds": 30,
                 "hook_type": "myth_bust" if i % 2 else "question"} for i in range(20)]
        public = strategy.learn_public(rows)
        self.assertGreater(public["arms"]["hook_type"]["myth_bust"]["score"], public["arms"]["hook_type"]["question"]["score"])
        own = {"videos_used": 3, "arms": {"hook_type": {"question": {"good": 3, "bad": 0, "videos": 3, "score": 1}}}}
        self.assertEqual(strategy.combine(public, own)["arms"], public["arms"])

class AnimatorTests(unittest.TestCase):
    def test_code_precheck(self):
        from explainer import animator
        self.assertEqual(animator.problems_in("const top = 5; kit.rect(100, top, 200, 200, {fill:'red'});" + " " * 40), "")
        self.assertIn("fetch", animator.problems_in("fetch('x');" + " " * 90))

    def test_accept_revise_and_reject(self):
        import tempfile
        from explainer import animator
        code = "kit.rect(100, 500 + t * 300, 200, 200, {fill:'red'});" + " " * 40
        class FakeStage:
            def __enter__(self): return self
            def __exit__(self, *a): pass
        for scores, expected, calls in (([4, 8], code, 2), ([3, 4, 5], None, 3)):
            left, used = list(scores), []
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(animator, "LIBRARY", tmp + "/lib"), \
                    mock.patch.object(animator.render, "Stage", FakeStage), \
                    mock.patch.object(animator, "_llm", lambda *a, **k: used.append(1) or {"code": code}), \
                    mock.patch.object(animator, "probe", lambda s, spec: (["f"], "")), \
                    mock.patch.object(animator, "review", lambda *a: (left.pop(0), ["x"])):
                self.assertEqual(animator.create({"action": "weld metal pieces"}, "l", tmp), expected)
                self.assertEqual(len(used), calls)
                self.assertEqual(animator.create({"action": "weld metal pieces"}, "l", tmp), expected)
                self.assertEqual(len(used), calls)          # দ্বিতীয়বার LLM ডাকা হয় না

class RepeatTests(unittest.TestCase):
    def test_near_duplicate_and_blocked_topics(self):
        import memory
        old = ["পোশাক দেখে মানুষকে বিচার করা যায় না"]
        self.assertTrue(memory.repeats("পোশাক দেখে কাউকে বিচার করা যায় না", old))
        self.assertFalse(memory.repeats("ওয়াইফাই কীভাবে কাজ করে", old))
        self.assertTrue(memory.blocked("লুঙ্গি পরা ক্রেতা"))
        self.assertEqual(memory.scrub({"do": ["লুঙ্গি পরা নায়ক", "ছোট হুক"]}), {"do": ["ছোট হুক"]})

    def test_writer_rejects_old_topic(self):
        from explainer import writer
        answers = [{"topic": "লুঙ্গি পরা ক্রেতা"}, {"topic": "ওয়াইফাই কীভাবে কাজ করে"}, {"topic": "ব্যাটারি কেন ফুলে যায়"}]
        with mock.patch.object(writer, "_llm", lambda *a, **k: answers.pop(0)), \
                mock.patch.object(writer.knowledge, "playbook_for", lambda b: {}):
            self.assertEqual(writer.pick_topic(["ওয়াইফাই কীভাবে কাজ করে"], {})["topic"], "ব্যাটারি কেন ফুলে যায়")

class VoiceCutTests(unittest.TestCase):
    def test_cuts_only_at_real_sentence_pauses(self):
        from tools import audio_tools as a
        # তিনটা বাক্য; প্রথমটার ভেতরে ছোট দম (1.0s), বাক্যের শেষে লম্বা বিরতি
        silences = [(1.0, 1.32), (2.0, 2.8), (6.0, 6.8)]
        cuts = a._cut_points(silences, [20, 40, 30], 9.6)
        self.assertEqual([round(c, 1) for c in cuts], [2.4, 6.4])
        self.assertIsNone(a._cut_points([(1.0, 1.32)], [20, 40, 30], 9.6))

class NarratorActionTests(unittest.TestCase):
    def test_narrator_speak_does_not_break_scene(self):
        r = tv.build([{"actor": "narrator", "type": "speak"}], [], [{"id": "a", "x": .5, "tall": 1.0}], "narrator", 2.0,
                     {"w": 768, "h": 1344, "ground": .84, "person": .38})
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["lead"], 0.0)

class GroqRoutingTests(unittest.TestCase):
    def run_llm(self, env, groq=lambda *a: '{"by": "groq"}', **kw):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", **env}, clear=True), \
                mock.patch.object(llm, "_grok", groq), \
                mock.patch.object(llm, "_gemini_text", lambda *a: '{"by": "gemini"}'):
            return llm._llm("hello", **kw)["by"]

    def test_either_spelling_and_task_routing(self):
        self.assertEqual(self.run_llm({"GROQ_API_KEY": "gsk_x"}), "groq")
        self.assertEqual(self.run_llm({"GROK_API_KEY": "gsk_x"}), "groq")
        self.assertEqual(self.run_llm({"GROQ_API_KEY": "gsk_x"}, model="big"), "gemini")
        self.assertEqual(self.run_llm({"GROQ_API_KEY": "gsk_x", "GROQ_FIRST": "0"}), "gemini")
        self.assertEqual(self.run_llm({}), "gemini")

    def test_groq_failure_falls_back(self):
        def broken(*a):
            raise RuntimeError("HTTP 429")
        self.assertEqual(self.run_llm({"GROQ_API_KEY": "gsk_x"}, groq=broken), "gemini")

class CastAndVoiceTests(unittest.TestCase):
    def test_only_own_svg_cast_is_used(self):
        import svg_puppet as sp
        if not sp.sheets():
            self.skipTest("চরিত্রের SVG HF dataset-এ থাকে; এখানে নামানো নেই")
        people = sp.cast([{"id": "rafi", "voice": "child"}, {"id": "shopkeeper", "voice": "male"}])
        self.assertTrue({p["asset"] for p in people} <= set(sp.sheets()))
        self.assertEqual(people[0]["asset"], "rafi")
        for path in sp.sheets().values():
            views = sp.split_sheet(path)
            self.assertEqual(set(views), {"main", "side", "back"})
            self.assertIn("mouth_a", views["main"][1])

    def test_piper_takes_over_when_cloud_voices_fail(self):
        import tempfile
        from tools import audio_tools as a
        def down(*args):
            raise RuntimeError("NoAudioReceived")
        def local(scene, plan, path):
            open(path, "wb").close()
        plan = {"narrator": "female", "scenes": [{"narration_bn": "এক"}]}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}, clear=True), \
                mock.patch.dict(a.ENGINES, {"gemini": down, "edge": down, "piper": local}), \
                mock.patch.object(a, "polish", lambda p: None), mock.patch.object(a, "tighten", lambda p: p):
            paths, engine = a.synth_all(plan, tmp)
        self.assertEqual((engine, len(paths)), ("piper", 1))
        self.assertIn("CC BY-SA", plan["description"])

    def test_speaker_choice_by_pitch(self):
        from tools import piper_tts
        hz = {0: 110, 1: 130, 2: 150, 3: 210, 4: 230, 5: 250, 6: 0}
        self.assertEqual(piper_tts.pick(hz, "male"), 1)
        self.assertEqual(piper_tts.pick(hz, "female"), 4)
