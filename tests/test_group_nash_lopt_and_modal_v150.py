"""Regression & COI=0 red-team test suite for TasteTwin v1.5.0:
  - Self-contained TT011 Multi-Guest Group-Nash Menu Bargaining (tastetwin_group_nash_menu.py)
    including EU-14 union allergen veto, Nash vs Utilitarian minority-crush protection,
    Rawlsian Leximin scale-invariance, cheapest_feasible_seed (CE-TT11-4), 4300-digit DoS
    rejection (CE-TT11-1), and 1e308 max_abs-prescaled Vendi overflow fix (CE-TT11-7).
  - Self-contained TT010 L-Optimal Cold-Start Anchor Selector (tastetwin_lopt_coldstart.py)
    and Modal endpoint (/api/v1/taste/lopt-coldstart).
  - Modal v1.5.0 security hardenings:
      * CE-MOD-05: Zero-width (U+200B), BiDi (U+202E), C0 control (NUL), and Zl/Zp Sybil-ID
        rejection in compute_aitchison_clr_match & _jcs_serialize.
      * CE-MOD-06: Antipodal collinearity vs near-clone disambiguation telemetry.
      * CE-MOD-07: Bounded audio_base64 length & strict language whitelist.
  - AST & byte hygiene: zero ast.Assert and zero ASCII-0x24 across all deliverables.
"""

from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
import unittest
import warnings

try:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Warning)
        from fastapi.testclient import TestClient
    _TESTCLIENT_AVAILABLE = True
except ImportError:
    TestClient = None  # type: ignore[assignment,misc]
    _TESTCLIENT_AVAILABLE = False

_FORBIDDEN_CP = 0x24
REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_repo_mod(name: str) -> object:
    path = REPO_ROOT / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"tt_v150_{name}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


group_nash: Any = _load_repo_mod("tastetwin_group_nash_menu")
lopt_cs: Any = _load_repo_mod("tastetwin_lopt_coldstart")
modal_app: Any = _load_repo_mod("modal_app")

from typing import Any  # noqa: E402


class TestGroupNashLOptAndModalV150(unittest.TestCase):
    def test_01_demo_group_nash_menu_exact_match_and_eu14_union_veto(self) -> None:
        demo = group_nash.build_demo_group_menu_payload()
        res = group_nash.optimize_group_nash_menu(
            demo["guests"],
            demo["catalog"],
            demo["max_total_budget_usd"],
            min_items=demo["min_items"],
            max_items=demo["max_items"],
            diversity_lambda=demo["diversity_lambda"],
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["regime"], "nash_bargaining")
        self.assertTrue(res["safety_proof"]["zero_allergen_leaks"])
        self.assertTrue(res["safety_proof"]["zero_tag_violations"])
        self.assertEqual(
            set(res["safety_proof"]["eu14_recognized"]),
            {"cereals_gluten", "milk", "peanuts", "tree_nuts"},
        )
        selected_ids = {m["id"] for m in res["menu"]}
        self.assertNotIn("praline_milk_bar", selected_ids)
        self.assertNotIn("spiced_rum_glaze", selected_ids)
        self.assertTrue(res["exact_audit"]["computed"])
        self.assertTrue(res["exact_audit"]["greedy_matches_exact"])
        self.assertTrue(res["receipt_id"].startswith("TT011-"))
        self.assertNotIn(_FORBIDDEN_CP, json.dumps(res).encode("utf-8"))

    def test_02_nash_prevents_minority_crush_and_leximin_is_scale_invariant(self) -> None:
        guests = [
            {"id": "g_maj1", "name": "M1", "vec": [1.0, 0.0], "disagreement_utility": "0.10"},
            {"id": "g_maj2", "name": "M2", "vec": [1.0, 0.0], "disagreement_utility": "0.10"},
            {"id": "g_maj3", "name": "M3", "vec": [1.0, 0.0], "disagreement_utility": "0.10"},
            {"id": "g_maj4", "name": "M4", "vec": [1.0, 0.0], "disagreement_utility": "0.10"},
            {"id": "g_min", "name": "Min", "vec": [0.0, 1.0], "disagreement_utility": "0.10"},
        ]
        catalog = [
            {"id": "maj_only_a", "name": "Maj A", "vec": [1.0, 0.0], "price_usd": "4.00", "allergens": []},
            {"id": "maj_only_b", "name": "Maj B", "vec": [0.99, 0.01], "price_usd": "4.00", "allergens": []},
            {"id": "shared_bridge", "name": "Bridge", "vec": [0.70, 0.70], "price_usd": "4.00", "allergens": []},
        ]
        res = group_nash.optimize_group_nash_menu(
            guests, catalog, "8.00", min_items=2, max_items=2, diversity_lambda="0.20"
        )
        self.assertTrue(res["ok"])
        self.assertIn("shared_bridge", {m["id"] for m in res["menu"]})
        self.assertTrue(res["utilitarian_comparison"]["avoids_minority_crush"])

        # Rawlsian Leximin scale-invariance under 25x rescaling of guest 1
        g_unscaled = [
            {"id": "g1", "name": "G1", "vec": [1.0, 0.0], "disagreement_utility": "5.0", "utility_scale": "1"},
            {"id": "g2", "name": "G2", "vec": [0.0, 1.0], "disagreement_utility": "5.0", "utility_scale": "1"},
        ]
        g_scaled = [
            {"id": "g1", "name": "G1", "vec": [1.0, 0.0], "disagreement_utility": "125.0", "utility_scale": "25"},
            {"id": "g2", "name": "G2", "vec": [0.0, 1.0], "disagreement_utility": "5.0", "utility_scale": "1"},
        ]
        lex_cat = [
            {"id": "skew_g1", "name": "Skew1", "vec": [1.0, 0.0], "price_usd": "3.00", "allergens": []},
            {"id": "balanced", "name": "Bal", "vec": [0.75, 0.75], "price_usd": "3.00", "allergens": []},
        ]
        r_u = group_nash.optimize_group_nash_menu(
            g_unscaled, lex_cat, "3.50", min_items=1, max_items=1, affinity_mode="cosine"
        )
        r_s = group_nash.optimize_group_nash_menu(
            g_scaled, lex_cat, "3.50", min_items=1, max_items=1, affinity_mode="cosine"
        )
        self.assertEqual(r_u["regime"], "rawlsian_leximin_fallback")
        self.assertEqual([m["id"] for m in r_u["menu"]], [m["id"] for m in r_s["menu"]])

    def test_03_ce_tt11_7_extreme_1e308_vectors_and_adversarial_rationals(self) -> None:
        # CE-TT11-7: 1e308 vectors previously overflowed sum(v[c]) in centered_vendi_score_order2
        extreme_vecs = [[1e308, 0.0, 0.0], [0.0, 1e308, 0.0], [0.0, 0.0, 1e308]]
        div = group_nash.centered_vendi_score_order2(extreme_vecs)
        self.assertAlmostEqual(div["vs2"], 2.0, places=6)
        self.assertAlmostEqual(div["damped_vs2"], 2.0, places=6)
        extreme_vecs_4d = [
            [1e308, 0.0, 0.0, 0.0],
            [0.0, 1e308, 0.0, 0.0],
            [0.0, 0.0, 1e308, 0.0],
            [0.0, 0.0, 0.0, 1e308],
        ]
        div4 = group_nash.centered_vendi_score_order2(extreme_vecs_4d)
        self.assertAlmostEqual(div4["vs2"], 3.0, places=6)
        self.assertAlmostEqual(div4["damped_vs2"], 3.0, places=6)

        # CE-TT11-1: 4300-digit rational exponent DoS rejected cleanly with ValueError
        demo = group_nash.build_demo_group_menu_payload()
        bad_guests = [dict(demo["guests"][0], disagreement_utility="1e-5000"), demo["guests"][1]]
        with self.assertRaises(ValueError):
            group_nash.optimize_group_nash_menu(bad_guests, demo["catalog"], "12.00")

        # CE-TT11-5: BiDi RLO in guest ID rejected
        bidi_guests = [dict(demo["guests"][0], id="guest\u202eevil"), demo["guests"][1]]
        with self.assertRaises(ValueError):
            group_nash.optimize_group_nash_menu(bidi_guests, demo["catalog"], "12.00")

    def test_04_lopt_coldstart_global_optimum_and_tt010_trigger(self) -> None:
        catalog = [
            {"id": "a1", "name": "Citrus1", "vec": [1.0, 0.0, 0.0], "allergens": []},
            {"id": "a2", "name": "CitrusClone", "vec": [0.99, 0.01, 0.0], "allergens": []},
            {"id": "b1", "name": "Roast1", "vec": [0.0, 1.0, 0.0], "allergens": []},
            {"id": "c1", "name": "Floral1", "vec": [0.0, 0.0, 1.0], "allergens": []},
            {"id": "nut_bad", "name": "Walnut", "vec": [0.5, 0.5, 0.5], "allergens": ["walnuts"]},
        ]
        res = lopt_cs.select_l_optimal_cold_start(
            catalog,
            k=3,
            lam=0.05,
            exclude_allergens=["tree_nuts"],
            initial_ids=["a1", "a2", "b1"],
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["excluded_count"], 1)
        self.assertTrue(res["exact_audit"]["matches_global_optimum"])
        self.assertEqual(set(res["selected_ids"]), {"a1", "b1", "c1"})
        self.assertTrue(res["initial_audit"]["tt010_suboptimality_triggered"])
        self.assertEqual(res["findings"][0]["rule_id"], "TT010")
        self.assertTrue(res["receipt"]["receipt_id"].startswith("TTLOPT-"))

    def test_05_modal_v150_ce_mod_05_06_07_hardenings(self) -> None:
        # CE-MOD-05: Zero-width Sybil duplicate IDs, BiDi RLO, and NUL control chars rejected
        for bad_ids in (
            ["item_1", "item_1\u200b"],
            ["item\u202eevil", "item_ok"],
            ["item\x00nul", "item_ok"],
            ["item\u2028sep", "item_ok"],
        ):
            with self.assertRaises(ValueError):
                modal_app.compute_aitchison_clr_match(
                    [10.0, 20.0, 30.0],
                    [[10.0, 20.0, 30.0], [30.0, 20.0, 10.0]],
                    candidate_ids=bad_ids,
                    top_k=2,
                )

        # CE-MOD-06: Antipodal opposites disambiguated from near-clones
        antipodal_res = modal_app.compute_vendi_score_payload(
            [0.5, 0.5],
            vectors=[[1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]],
        )
        self.assertEqual(antipodal_res["near_clone_pair_count"], 0)
        self.assertFalse(antipodal_res["near_clone_detected"])
        self.assertEqual(antipodal_res["antipodal_pair_count"], 1)
        self.assertTrue(antipodal_res["collinear_antipodal_only"])

        # CE-MOD-07: Invalid language and oversized base64 rejected fail-closed
        bad_lang_req = modal_app.VoiceTranscribeMatchRequest(
            audio_duration_ms=1000,
            compute_ms=100,
            transcript_override="Bergman chamber drama",
            language="en&model=whisper",
            bill_credit_simulation=False,
        )
        with self.assertRaises(ValueError):
            modal_app.process_voice_transcribe_match(bad_lang_req)

        oversized_req = modal_app.VoiceTranscribeMatchRequest(
            audio_duration_ms=1000,
            compute_ms=100,
            live_deepgram=True,
            audio_base64="A" * (modal_app.MAX_AUDIO_BASE64_CHARS + 4),
            bill_credit_simulation=False,
        )
        with self.assertRaises(ValueError):
            modal_app.process_voice_transcribe_match(oversized_req)

    @unittest.skipUnless(_TESTCLIENT_AVAILABLE, "fastapi TestClient not installed in pure stdlib env")
    def test_06_modal_v150_asgi_group_nash_and_lopt_endpoints(self) -> None:
        client = TestClient(modal_app.web_app)
        demo = group_nash.build_demo_group_menu_payload()
        r_gn = client.post("/api/v1/taste/group-nash-menu", json=demo)
        self.assertEqual(r_gn.status_code, 200)
        b_gn = r_gn.json()
        self.assertTrue(b_gn["ok"])
        self.assertTrue(b_gn["receipt_id"].startswith("TT011-"))

        r_lo = client.post(
            "/api/v1/taste/lopt-coldstart",
            json={
                "catalog": [
                    {"id": "i1", "name": "A", "vec": [1.0, 0.0, 0.0], "allergens": []},
                    {"id": "i2", "name": "B", "vec": [0.0, 1.0, 0.0], "allergens": []},
                    {"id": "i3", "name": "C", "vec": [0.0, 0.0, 1.0], "allergens": []},
                ],
                "k": 2,
                "lam": 0.05,
            },
        )
        self.assertEqual(r_lo.status_code, 200)
        self.assertTrue(r_lo.json()["ok"])

    def test_07_ast_and_zero_forbidden_cp_hygiene(self) -> None:
        py_files = [
            REPO_ROOT / "modal_app.py",
            REPO_ROOT / "tastetwin_group_nash_menu.py",
            REPO_ROOT / "tastetwin_lopt_coldstart.py",
            REPO_ROOT / "tastetwin_simplex_blend.py",
            Path(__file__),
        ]
        for p in py_files:
            raw = p.read_bytes()
            self.assertNotIn(_FORBIDDEN_CP, raw, f"0x24 byte found in {p.name}")
            tree = ast.parse(raw.decode("utf-8"), filename=p.name)
            asserts = [n for n in ast.walk(tree) if isinstance(n, ast.Assert)]
            self.assertEqual(len(asserts), 0, f"ast.Assert found in {p.name}")

        lean_files = [
            REPO_ROOT / "formal" / "TasteTwinLock80AndAitchisonSoundness.lean",
            REPO_ROOT / "formal" / "TasteTwinGroupNashLeximinSoundness.lean",
        ]
        for lp in lean_files:
            self.assertTrue(lp.is_file(), f"Missing {lp}")
            self.assertNotIn(_FORBIDDEN_CP, lp.read_bytes(), f"0x24 byte found in {lp.name}")


    def test_08_lopt_coldstart_overflow_int_and_non_psd_xtx_rejected(self) -> None:
        with self.assertRaises(ValueError):
            lopt_cs.evaluate_l_optimal_subset([[1.0, 0.0], [0.0, 1.0]], [0], lam=10**400)
        with self.assertRaises(ValueError):
            lopt_cs.evaluate_l_optimal_subset(
                [[1.0, 0.0], [0.0, 1.0]],
                [0, 1],
                lam=0.05,
                xtx=[[1.0, 2.0], [2.0, 1.0]],
            )


if __name__ == "__main__":
    unittest.main()
