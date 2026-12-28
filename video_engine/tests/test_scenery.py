"""SVG পরিবেশ: রেপোর সব ফাইল নিরাপদ, বর্ণনা থেকে ঠিক পরিবেশ, ক্ষতিকর SVG বাতিল; RENDER_TEST=1 হলে স্তরও আঁকা"""
import os, tempfile, unittest
import scenery

class SceneryTests(unittest.TestCase):
    def setUp(self):
        self.lib = scenery.library(tempfile.mkdtemp())

    def test_bundled_scenes_are_valid(self):
        self.assertGreaterEqual(set(self.lib), {"village_yard", "city_street", "room", "riverside"})
        for path in self.lib.values():
            with open(path, encoding="utf-8") as f:
                self.assertEqual(scenery.check(f.read()), [], path)

    def test_match(self):
        self.assertEqual(scenery.match("a busy city street with shops", self.lib)[0], "city_street")
        self.assertEqual(scenery.match("quiet river bank", self.lib)[0], "riverside")
        self.assertEqual(scenery.match("surface of mars", self.lib), ("village_yard", 0))

    def test_unsafe_svg_is_rejected(self):
        head = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        for bad in ('<script>1</script>', '<image href="http://x/y.png"/>', '<rect onload="x()"/>', '<rect fill="url(http://x)"/>'):
            self.assertTrue(scenery.check(head + bad + "</svg>"), bad)

    @unittest.skipUnless(os.environ.get("RENDER_TEST") == "1", "RENDER_TEST=1 দিলে চলবে")
    def test_render_layers(self):
        r = scenery.render(self.lib["village_yard"], tempfile.mkdtemp(), 1242, 2208)
        self.assertTrue(os.path.exists(r["image"]))
        reacts = {a for x in r["layers"] for a in x["react"]}
        self.assertGreaterEqual(reacts, {"shake", "bend", "flee"})
        self.assertTrue(any(x["front"] for x in r["layers"]))

if __name__ == "__main__":
    unittest.main()
