"""আসল Chromium + Remotion দিয়ে প্রতিটি রেসিপি রেন্ডার ও মাপা। চালাতে: RENDER_TEST=1 python -m unittest tests.test_render_smoke"""
import os, json, tempfile, unittest

@unittest.skipUnless(os.environ.get("RENDER_TEST") == "1", "RENDER_TEST=1 দিলে চলবে")
class SmokeTest(unittest.TestCase):
    def test_recipe_scenes(self):
        from tests.demo_scene import run, svg_folder
        if not (svg_folder("rahim") and svg_folder("goat")):
            self.skipTest("rahim/goat SVG HF dataset-এ নেই")
        for name, state in run(tempfile.mkdtemp(), render=True):
            clip = state["clips"][0]
            self.assertTrue(os.path.exists(clip), name)
            with open(clip + ".json", encoding="utf-8") as f:
                self.assertEqual(json.load(f)["qa"]["issues"], [], name)

if __name__ == "__main__":
    unittest.main()
