"""SVG পরিবেশ: কোথা থেকে আসে, কোনটা আগে, LLM-এর আঁকা আবার ব্যবহার, ক্ষতিকর SVG বাতিল"""
import os, tempfile, unittest
from unittest import mock
import scenery, llm

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1242 2208" data-tags="{}">'
BODY = '<rect width="1242" height="2208" fill="#9cf"/><g data-anim="sway"><rect width="9" height="9"/></g><g data-react="shake"><circle r="9"/></g></svg>'

class SceneryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        for p in (mock.patch.object(scenery, "local_pending", lambda: os.path.join(self.tmp, "pending")),
                  mock.patch.dict(os.environ, {"HF_TOKEN": "", "HF_REPO": ""})):
            p.start()
            self.addCleanup(p.stop)

    def test_llm_scene_is_used_and_found_again(self):
        calls = []
        def fake(*a, **k):
            calls.append(1)
            return {"svg": HEAD.format("mars") + BODY}
        with mock.patch.object(llm, "_llm", fake), mock.patch.object(scenery, "render", lambda *a: {"image": "i", "ground_y": .84, "person_height": .38, "layers": []}):
            first = scenery.background("red desert on mars", self.tmp, 100, 100)
            again = scenery.background("a mars desert", self.tmp, 100, 100)
        self.assertEqual((first["name"], len(calls)), (again["name"], 1))

    def test_nothing_available(self):
        with mock.patch.object(llm, "_llm", side_effect=RuntimeError("off")):
            self.assertIsNone(scenery.background("mars", self.tmp, 100, 100))

    def test_unsafe_svg_is_rejected(self):
        head = HEAD.format("x")
        for bad in ('<script>1</script>', '<image href="http://x/y.png"/>', '<rect onload="x()"/>', '<rect fill="url(http://x)"/>'):
            self.assertTrue(scenery.check(head + bad + "</svg>"), bad)

if __name__ == "__main__":
    unittest.main()
