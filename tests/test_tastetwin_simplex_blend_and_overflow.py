"""Regression & Red-Team Unittest Suite for TasteTwin Simplex-Blend & Modal Overflow Fixes.

Covers:
  - BLG-F9AC31A3 / FLEX-202612081955-B3D50B self-contained Simplex-Blend optimizer
    (EU-14 Annex II allergen aliases, zero-width Unicode strip, discrete 0.0001-grid
    box feasibility, 64-digit Decimal budget repair, TT005/TT009 dilution mirage audit).
  - TT-MOD-03: _unit_normalize & compute_vendi_score_payload max_abs pre-scaling
    (no OverflowError at 1e200, no false ZERO_NORM_VECTOR at 1e-120).
  - TT-MOD-04: aitchison_clr_transform max_val pre-scaling (no +inf sum zero-collapse at 1e308).
  - Modal /api/v1/taste/simplex-blend endpoint round-trip & AST / KURAL-3 hygiene.
Zero ast.Assert statements (python3 -O safe) and zero ASCII-0x24 bytes.
"""

from __future__ import annotations

import ast
import asyncio
from decimal import Decimal
import json
import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import modal_app
import tastetwin_simplex_blend as sblend


class TestTasteTwinSimplexBlendAndModalHardening(unittest.TestCase):
    def test_01_ast_hygiene_zero_assert_and_zero_0x24(self) -> None:
        targets = [
            REPO_ROOT / "modal_app.py",
            REPO_ROOT / "tastetwin_simplex_blend.py",
            pathlib.Path(__file__).resolve(),
        ]
        for path in targets:
            raw = path.read_bytes()
            self.assertNotIn(0x24, raw, f"Forbidden 0x24 byte in {path.name}")
            tree = ast.parse(raw.decode("utf-8"), filename=str(path))
            assert_lines = [
                node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)
            ]
            self.assertEqual(assert_lines, [], f"ast.Assert found in {path.name}: {assert_lines}")

    def test_02_simplex_blend_orthogonal_lift_and_budget_repair(self) -> None:
        catalog = [
            {
                "id": "citrus_yuzu",
                "name": "Yuzu Zest",
                "vec": [1.0, 0.0, 0.0, 0.0],
                "price_usd": "12.00",
                "allergens": [],
                "min_share": 0.10,
                "max_share": 0.60,
            },
            {
                "id": "roast_cacao",
                "name": "Roasted Cacao Nib",
                "vec": [0.0, 1.0, 0.0, 0.0],
                "price_usd": "8.00",
                "allergens": [],
                "min_share": 0.10,
                "max_share": 0.60,
            },
            {
                "id": "floral_jasmine",
                "name": "Jasmine Absolute",
                "vec": [0.0, 0.0, 1.0, 0.0],
                "price_usd": "4.00",
                "allergens": [],
                "min_share": 0.10,
                "max_share": 0.60,
            },
            {
                "id": "umami_kombu",
                "name": "Aged Kombu Dashi",
                "vec": [0.0, 0.0, 0.0, 1.0],
                "price_usd": "2.00",
                "allergens": [],
                "min_share": 0.10,
                "max_share": 0.60,
            },
        ]
        res = sblend.optimize_simplex_blend(
            catalog,
            max_cost_per_unit_usd="5.50",
            initial_weights={"citrus_yuzu": 0.85, "roast_cacao": 0.05, "floral_jasmine": 0.05, "umami_kombu": 0.05},
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["weight_sum"], "1.0000")
        exact_cost = Decimal(res["exact_cost_per_unit_usd"].split()[0])
        self.assertLessEqual(exact_cost, Decimal("5.5000"))
        self.assertGreater(res["optimal_weighted_vs2"], 3.1)
        self.assertIsNotNone(res["initial_audit"])
        self.assertTrue(res["initial_audit"]["tt009_dilution_mirage_triggered"])
        rule_ids = [f["rule_id"] for f in res["findings"]]
        self.assertIn("TT009", rule_ids)
        self.assertTrue(res["receipt"]["receipt_id"].startswith("TTBLND-"))

    def test_03_eu14_allergen_alias_and_zero_width_evasion_blocked(self) -> None:
        catalog = [
            {
                "id": "hazelnut_praline",
                "name": "Praline Paste",
                "vec": [1.0, 0.2, 0.0],
                "price_usd": "5.00",
                "allergens": ["ha\u200bzel\u200cnut"],
            },
            {
                "id": "tahini_base",
                "name": "Stoneground Paste",
                "vec": [0.2, 1.0, 0.0],
                "price_usd": "3.50",
                "allergens": [],
                "may_contain": ["ta\ufeffhini"],
            },
            {
                "id": "clean_berry",
                "name": "Wild Berry",
                "vec": [0.0, 0.0, 1.0],
                "price_usd": "4.00",
                "allergens": [],
            },
        ]
        res = sblend.optimize_simplex_blend(
            catalog,
            exclude_allergens=["tree_nuts", "sesame"],
            strict_allergens=True,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["eligible_count"], 1)
        self.assertEqual(res["excluded_count"], 2)
        self.assertEqual(res["allocations"][0]["id"], "clean_berry")
        self.assertEqual(res["allocations"][0]["weight"], "1.0000")

    def test_04_redteam_strict_allergens_and_discrete_grid_infeasibility(self) -> None:
        # TTBLND-RT-01: undeclared allergens rejected in strict mode even when exclude_allergens is None
        res_undeclared = sblend.optimize_simplex_blend(
            [{"id": "x1", "name": "Mystery Syrup", "vec": [1.0, 0.0], "price_usd": "1.00"}],
            strict_allergens=True,
        )
        self.assertFalse(res_undeclared["ok"])
        self.assertEqual(res_undeclared["reason"], "NO_ELIGIBLE_ITEMS_AFTER_FILTERING")

        # TTBLND-RT-06: continuous interval [0.33331, 0.33332] has no 0.0001-grid point
        res_grid = sblend.optimize_simplex_blend(
            [
                {"id": "a", "name": "A", "vec": [1.0, 0.0, 0.0], "allergens": [], "min_share": 0.33331, "max_share": 0.33332},
                {"id": "b", "name": "B", "vec": [0.0, 1.0, 0.0], "allergens": [], "min_share": 0.33331, "max_share": 0.33339},
                {"id": "c", "name": "C", "vec": [0.0, 0.0, 1.0], "allergens": [], "min_share": 0.33331, "max_share": 0.33339},
            ]
        )
        self.assertFalse(res_grid["ok"])
        self.assertEqual(res_grid["reason"], "INFEASIBLE_DISCRETE_SHARE_BOUNDS")

        # TTBLND-RT-07: error message strips raw 0x24 if caller passes forbidden symbol in invalid field
        bad_price = chr(0x24) + "9.99"
        with self.assertRaises(ValueError) as ctx:
            sblend.optimize_simplex_blend(
                [{"id": "a", "name": "A", "vec": [1.0, 0.0], "allergens": [], "price_usd": bad_price}]
            )
        self.assertNotIn(chr(0x24), str(ctx.exception))

    def test_05_tt_mod_03_extreme_magnitude_vectors_and_weights(self) -> None:
        # Previously crashed with OverflowError at 1e200 and false ZERO_NORM_VECTOR at 1e-120
        res_hi = modal_app.compute_vendi_score_payload(
            weights=[1e250, 1e250],
            vectors=[[1e200, 0.0], [0.0, 1e200]],
        )
        self.assertAlmostEqual(res_hi["vs2"], 2.0, places=5)
        self.assertFalse(res_hi["near_clone_detected"])

        res_lo = modal_app.compute_vendi_score_payload(
            weights=[1e-120, 1e-120],
            vectors=[[1e-120, 0.0], [0.0, 1e-120]],
        )
        self.assertAlmostEqual(res_lo["vs2"], 2.0, places=5)

    def test_06_tt_mod_04_aitchison_clr_extreme_scale_invariance(self) -> None:
        # Previously overflowed sum([1e308, 1.5e308, 0.8e308]) to +inf and collapsed CLR to all-zeros
        base = [1.0, 1.5, 0.8, 0.4, 0.2, 0.1]
        huge = [x * 1e307 for x in base]
        dist = modal_app.aitchison_distance(base, huge, pseudo_count=1e-6)
        self.assertLess(dist, 1e-12)
        clr_huge = modal_app.aitchison_clr_transform(huge, pseudo_count=1e-6)
        self.assertGreater(max(abs(v) for v in clr_huge), 0.5)
        self.assertLess(abs(sum(clr_huge)), 1e-12)

    def test_07_modal_simplex_blend_endpoint_roundtrip(self) -> None:
        req = modal_app.SimplexBlendRequest(
            catalog=[
                {"id": "m1", "name": "Bergman Chamber", "vec": [1.0, 0.0, 0.0], "price_usd": "2.50", "allergens": []},
                {"id": "m2", "name": "Solaris Orbit", "vec": [0.0, 1.0, 0.0], "price_usd": "3.50", "allergens": []},
                {"id": "m3", "name": "Noir Pulse", "vec": [0.0, 0.0, 1.0], "price_usd": "4.00", "allergens": []},
            ],
            max_cost_per_unit_usd="3.60",
        )
        out = asyncio.run(modal_app.simplex_blend_endpoint(req))
        self.assertTrue(out["ok"])
        self.assertAlmostEqual(out["optimal_weighted_vs2"], 3.0, places=3)
        serialized = json.dumps(out)
        self.assertNotIn(chr(0x24), serialized)


if __name__ == "__main__":
    unittest.main()
