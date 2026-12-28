"""৪ মিনিটের নাটক ভাগে ভাগে লেখা, দৈর্ঘ্য অনুযায়ী আপলোড-পথ, AI টিক কোড থেকেই"""
import unittest, itertools
from unittest import mock
import writer
from tools import upload_tools as up

class LongStoryTests(unittest.TestCase):
    def test_dialogue_is_written_in_parts(self):
        n = itertools.count()
        def fake(prompt):
            return {"scenes": [{"narration_bn": f"লাইন নম্বর {next(n)}"} for _ in range(12)]}
        with mock.patch.object(writer, "ask", fake), mock.patch.object(writer.skills, "read", lambda *a: ""):
            out = writer.dialogue({"outline": {"title": "t", "beats": ["a", "b", "c", "d"]}, "extra": {}, "tries": 0})
        self.assertEqual(len(out["plan"]["scenes"]), 48)

class UploadTests(unittest.TestCase):
    def test_reel_and_long_limits(self):
        self.assertFalse(up.is_long(240))
        self.assertTrue(up.is_long(361))
        self.assertIn("Reels", up.make_caption({}, 240)[1])
        self.assertNotIn("Shorts", up.make_caption({}, 240)[1])
        self.assertNotIn("Reels", up.make_caption({}, 400)[1])

    def test_facebook_long_video_skips_reels_api(self):
        seen = []
        with mock.patch.object(up, "seconds", lambda p: 240), mock.patch.object(up, "graph", lambda: "https://graph.facebook.com/v1"), \
             mock.patch.object(up.requests, "post", lambda url, **k: seen.append(url)), mock.patch.object(up, "check", lambda r: {"id": "1"}):
            up.facebook(__file__, "t", "c", [])
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0].startswith("https://graph-video.facebook.com/") and seen[0].endswith("/videos"))

if __name__ == "__main__":
    unittest.main()
