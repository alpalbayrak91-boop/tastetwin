"""Regression tests for github/tastetwin/modal_app.py Hadamard-cosine Order-2 Vendi Score
and HHI clone-mirage closure (IS-KONU9-TASTETWIN-TT09-SEC02-06-AND-MODAL-VENDI-CLOSURE-20261205).

Hardened for python3 -O -W error (zero ast.Assert, zero ASCII-0x24).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest

_FORBIDDEN_CP = 0x24
MODAL_APP_PATH = Path(__file__).resolve().parents[1] / "modal_app.py"
SPEC = importlib.util.spec_from_file_location("tastetwin_modal_app", MODAL_APP_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Cannot load module spec from {MODAL_APP_PATH}")
modal_app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(modal_app)


class TestTasteTwinModalAppVendiHardening(unittest.TestCase):
    def test_zero_forbidden_cp_in_source_and_test(self) -> None:
        src_bytes = MODAL_APP_PATH.read_bytes()
        test_bytes = Path(__file__).read_bytes()
        self.assertNotIn(_FORBIDDEN_CP, src_bytes)
        self.assertNotIn(_FORBIDDEN_CP, test_bytes)

    def test_four_identical_clones_collapse_to_vs2_1_not_hhi_4(self) -> None:
        """4 identical vanilla clones: true VS_2 = 1.0, HHI^-1 = 4.0, gap = 3.0."""
        clones = [[1.0, 0.0, 0.0, 0.0]] * 4
        res = modal_app.compute_vendi_score_payload([0.25, 0.25, 0.25, 0.25], vectors=clones)
        self.assertEqual(res["kernel_mode"], "hadamard_cosine_gram")
        self.assertAlmostEqual(res["vs2"], 1.0, places=6)
        self.assertAlmostEqual(res["hhi_inverse"], 4.0, places=6)
        self.assertAlmostEqual(res["clone_mirage_gap"], 3.0, places=6)
        self.assertTrue(res["clone_collapse_detected"])
        self.assertTrue(res["near_clone_detected"])
        self.assertEqual(res["near_clone_pair_count"], 6)
        self.assertEqual(res["currency"], "USD")
        self.assertNotIn(_FORBIDDEN_CP, json.dumps(res).encode("utf-8"))

    def test_four_orthogonal_items_match_vs2_4_zero_gap(self) -> None:
        ortho = [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ]
        res = modal_app.compute_vendi_score_payload([0.25, 0.25, 0.25, 0.25], vectors=ortho)
        self.assertAlmostEqual(res["vs2"], 4.0, places=6)
        self.assertAlmostEqual(res["hhi_inverse"], 4.0, places=6)
        self.assertAlmostEqual(res["clone_mirage_gap"], 0.0, places=6)
        self.assertFalse(res["clone_collapse_detected"])
        self.assertFalse(res["near_clone_detected"])

    def test_two_clones_plus_one_ortho_exact_1_8_uniform_and_2_0_optimal(self) -> None:
        vecs = [[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]]
        res_unif = modal_app.compute_vendi_score_payload([1, 1, 1], vectors=vecs)
        self.assertAlmostEqual(res_unif["vs2"], 1.8, places=6)
        self.assertAlmostEqual(res_unif["hhi_inverse"], 3.0, places=6)
        self.assertTrue(res_unif["clone_collapse_detected"])

        res_opt = modal_app.compute_vendi_score_payload([0.25, 0.25, 0.5], vectors=vecs)
        self.assertAlmostEqual(res_opt["vs2"], 2.0, places=6)
        self.assertAlmostEqual(res_opt["uniform_vs2"], 1.8, places=6)

    def test_legacy_weights_only_explicitly_flags_hhi_mode(self) -> None:
        res = modal_app.compute_vendi_score_payload([0.25, 0.25, 0.25, 0.25])
        self.assertEqual(res["kernel_mode"], "orthogonal_identity_hhi_only")
        self.assertIn("NO_VECTORS_SUPPLIED", res["warning"])
        self.assertAlmostEqual(res["vs2"], 4.0, places=6)

    def test_adversarial_inputs_rejected_fail_closed(self) -> None:
        bad_sym = bytes([_FORBIDDEN_CP]).decode("ascii")
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([float("nan"), 1.0])
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([-0.5, 1.0])
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([True, 1.0])
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([0.0, 0.0])
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([0.5, 0.5], vectors=[[1, 0]])
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([0.5, 0.5], vectors=[[1, 0], [0, 1, 0]])
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([0.5, 0.5], vectors=[[0, 0], [0, 1]])
        with self.assertRaises(ValueError):
            modal_app.compute_vendi_score_payload([0.5, 0.5], transcript_excerpt="Price " + bad_sym + "10")


if __name__ == "__main__":
    unittest.main()
