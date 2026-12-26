"""রিগ: কাটা টুকরোয় কোনো পিক্সেল হারায় না, সব অংশ থাকে"""
import unittest
import numpy as np
try:
    import cv2
    import asset_processing as ap
except ImportError:                      # ভারী লাইব্রেরি না থাকলে
    ap = None

@unittest.skipIf(ap is None, "opencv/Pillow নেই")
class RigTests(unittest.TestCase):
    def test_parts_cover_character(self):
        h, w = 1000, 500
        pose = {"joints": ap._default_joints(.25), "skirt": False}
        im = np.zeros((h, w, 4), np.uint8)
        for name, a, b, *_ in ap._bones({k: (v[0] * w, v[1] * h) for k, v in pose["joints"].items()}, False):
            cv2.line(im, tuple(map(int, a)), tuple(map(int, b)), (90, 120, 200, 255), 36)
        parts = ap.cut_parts(im, pose)
        self.assertTrue({"head", "torso", "uarm_l", "farm_r", "hand_l", "thigh_r", "shin_l", "foot_r"} <= set(parts))
        self.assertGreaterEqual(sum(p["own"] for p in parts.values()), int((im[:, :, 3] > 12).sum()) * .999)

if __name__ == "__main__":
    unittest.main()
