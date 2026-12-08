"""Checks for the non-sequential Zemax files (formats/zemax-ns). Run: python3 -m unittest discover tests

These read the plan and the saved files only; they do not need OpticStudio. The traced checks (retinal power and the
spot at the fovea against the sequential file) need OpticStudio: python scripts/make_ns_zemax.py --check"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import make_formats as F       # noqa: E402
import make_ns_zemax as NS     # noqa: E402

MODELS = [m for m in F.all_models() if m["id"] != "paraxial-reduced-eye"]
TYPES = ["NSC_SRCE", "NSC_SLEN", "NSC_SLEN", "NSC_ANNU", "NSC_SLEN", "NSC_SLEN", "NSC_DETS"]


def seq_stop_semi_diameter(model_id):
    text = (ROOT / "formats" / "zemax" / ("%s.zmx" % model_id)).read_text(encoding="utf-16")
    block = text.split("  STOP")[1].split("SURF")[0]
    return float(re.search(r"DIAM (\S+)", block).group(1))


def ns_objects(path):
    """[(type code, comment, z, material)] in object order, from a saved NS .zmx."""
    out, cur = [], None
    for line in path.read_text(encoding="utf-16").splitlines():
        if line.startswith("  NSOH "):
            t = line.split(None, 4)
            cur = [t[1], t[4] if len(t) > 4 else "", None, ""]
            out.append(cur)
        elif line.startswith("  NSOP ") and cur is not None:
            t = line.split()
            cur[2] = float(t[3])
            cur[3] = t[7] if len(t) > 7 else ""
    return out


class Plan(unittest.TestCase):
    def test_iris_matches_the_sequential_stop(self):
        for m in MODELS:
            iris = next(o for o in NS.plan(m) if o["type"] == "Annulus")["par"]["minimum x half width"]
            self.assertAlmostEqual(iris, seq_stop_semi_diameter(m["id"]), places=6, msg=m["id"])

    def test_positions_follow_the_thicknesses(self):
        for m in MODELS:
            objs = NS.plan(m)
            z = 0.0
            for o, s in zip([objs[1], objs[2], objs[4], objs[5]], m["surfaces"][:4]):
                self.assertAlmostEqual(o["z"], z, places=9, msg=m["id"])
                self.assertAlmostEqual(o["par"]["thickness"], s["thickness_mm"], places=9, msg=m["id"])
                z += s["thickness_mm"]
            self.assertAlmostEqual(objs[6]["z"], z + 0.001, places=9, msg=m["id"])

    def test_lens_edge_is_positive_and_faces_meet(self):
        for m in MODELS:
            objs = NS.plan(m)
            lr = NS.lens_aperture(m)
            lf, lb = m["surfaces"][2], m["surfaces"][3]
            self.assertGreaterEqual(NS.edge_thickness(lf, lb, lr), NS.MIN_EDGE - 1e-9, m["id"])
            self.assertGreater(lr, objs[3]["par"]["minimum x half width"], m["id"])     # the pupil is inside the lens
            self.assertEqual(objs[2]["par"]["clear 2"], lr)    # aqueous back = lens front
            self.assertEqual(objs[4]["par"]["clear 1"], lr)
            self.assertEqual(objs[5]["par"]["clear 1"], lr)    # vitreous front = lens back
            for a, b in ((objs[1], objs[2]), (objs[2], objs[4]), (objs[4], objs[5])):
                self.assertEqual(a["par"]["radius 2"], b["par"]["radius 1"], m["id"])
                self.assertEqual(a["par"]["conic 2"], b["par"]["conic 1"], m["id"])

    def test_media_match_the_sequential_glasses(self):
        for m in MODELS:
            lenses = [o for o in NS.plan(m) if o["type"] == "StandardLens"]
            for o, s in zip(lenses, m["surfaces"][:4]):
                self.assertEqual(o["glass"], F.model_glass(s)[:2], m["id"])


class SavedFiles(unittest.TestCase):
    def test_every_model_has_a_file(self):
        for m in MODELS:
            self.assertTrue((NS.OUT / ("%s-ns.zmx" % m["id"])).exists(), m["id"])

    def test_licence_field_is_neutral(self):
        for m in MODELS:
            text = (NS.OUT / ("%s-ns.zmx" % m["id"])).read_text(encoding="utf-16")
            self.assertRegex(text.splitlines()[0], r"^VERS \d+ 0 100569$", m["id"])
            self.assertIn("MODE NSC", text, m["id"])

    def test_objects_match_the_plan(self):
        for m in MODELS:
            objs = ns_objects(NS.OUT / ("%s-ns.zmx" % m["id"]))
            plan = NS.plan(m)
            self.assertEqual([o[0] for o in objs], TYPES, m["id"])
            for got, want in zip(objs, plan):
                self.assertEqual(got[1], want["comment"], m["id"])
                self.assertAlmostEqual(got[2], want["z"], places=9, msg=m["id"])
            self.assertEqual(objs[3][3], "ABSORB", m["id"])

    def test_retina_face_is_coated(self):
        for m in MODELS:
            text = (NS.OUT / ("%s-ns.zmx" % m["id"])).read_text(encoding="utf-16")
            vitreous = text.split("  NSOH NSC_SLEN 0 0 Vitreous")[1].split("  NSOH ")[0]
            self.assertIn("NSCS 1 2 I.%02d" % round(100 * (1 - NS.RETINA_R)), vitreous, m["id"])


if __name__ == "__main__":
    unittest.main()
