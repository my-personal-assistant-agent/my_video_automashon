"""আসল Chromium + PixiJS দিয়ে দরজার দৃশ্যের কয়েকটা ফ্রেম মাপা। চালাতে: RENDER_TEST=1 python -m unittest tests.test_render_smoke"""
import os, json, tempfile, unittest

@unittest.skipUnless(os.environ.get("RENDER_TEST") == "1", "RENDER_TEST=1 দিলে চলবে")
class SmokeTest(unittest.TestCase):
    def test_door_scene(self):
        from tests.demo_scene import run
        for name, qa in run(tempfile.mkdtemp()):
            self.assertFalse(qa["issues"], f"{name}: {qa['issues']}")

if __name__ == "__main__":
    unittest.main()
