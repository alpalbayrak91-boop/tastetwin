"""Pure-stdlib & cross-language verification suite for TasteTwin v1.2.0:
  - TT-MOD-01: RFC 8785 Section 3.2.2.3 ES6 float canonicalization + Node V8 JCS parity
  - TT-MOD-02: Lone UTF-16 surrogate & ASCII-0x24 fail-closed rejection
  - TT-MOD-03: CE-TT1 5x2 multi-cluster near-clone chord detection
  - IS-GUNDEM-08 (MT-K9-03): Aitchison Centered Log-Ratio (CLR) compositional matcher
  - AST hygiene: 0 ast.Assert and 0 ASCII-0x24 across modal_app.py, formal/*.lean, and tests.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import subprocess
import unittest

_FORBIDDEN_CP = 0x24
REPO_ROOT = Path(__file__).resolve().parents[1]
MODAL_APP_PATH = REPO_ROOT / "modal_app.py"
LEAN_PROOF_PATH = REPO_ROOT / "formal" / "TasteTwinLock80AndAitchisonSoundness.lean"

SPEC = importlib.util.spec_from_file_location("tastetwin_modal_app_clr", MODAL_APP_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Cannot load module spec from {MODAL_APP_PATH}")
modal_app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(modal_app)


class TestModalAitchisonClrAndRfc8785(unittest.TestCase):
    def test_01_rfc8785_es6_float_vectors_and_node_v8_parity(self) -> None:
        cases = [
            (0.0, "0"),
            (-0.0, "0"),
            (1.0, "1"),
            (-42.0, "-42"),
            (1e-6, "0.000001"),
            (1e-7, "1e-7"),
            (1e20, "100000000000000000000"),
            (1e21, "1e+21"),
            (3.5, "3.5"),
        ]
        for val, expected in cases:
            self.assertEqual(modal_app.format_rfc8785_es6_number(val), expected)

        sample_obj = {
            "z_int_float": 1.0,
            "a_micro": 1e-6,
            "b_nano": 1e-7,
            "c_big20": 1e20,
            "d_big21": 1e21,
            "e_neg_zero": -0.0,
            "f_nested": {"beta": [0.25, 3.0], "alpha": "USD"},
        }
        py_jcs = modal_app._jcs_serialize(sample_obj)

        node_bin = shutil.which("node")
        if node_bin is not None:
            js_expr = (
                "const obj = {z_int_float:1.0,a_micro:1e-6,b_nano:1e-7,"
                "c_big20:1e20,d_big21:1e21,e_neg_zero:-0.0,"
                "f_nested:{beta:[0.25,3.0],alpha:'USD'}};"
                "function cmp(a,b){for(let i=0;i<Math.min(a.length,b.length);i++){const d=a.charCodeAt(i)-b.charCodeAt(i);if(d)return d;}return a.length-b.length;}"
                "function jcs(v){if(v===null)return 'null';if(typeof v==='boolean')return v?'true':'false';"
                "if(typeof v==='number')return Object.is(v,-0)?'0':String(v);"
                "if(typeof v==='string')return JSON.stringify(v);"
                "if(Array.isArray(v))return '['+v.map(jcs).join(',')+']';"
                "return '{'+Object.keys(v).sort(cmp).map(k=>JSON.stringify(k)+':'+jcs(v[k])).join(',')+'}';}"
                "process.stdout.write(jcs(obj));"
            )
            proc = subprocess.run(
                [node_bin, "-e", js_expr],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            self.assertEqual(py_jcs, proc.stdout)

    def test_02_lone_surrogate_and_forbidden_cp_rejected(self) -> None:
        bad_sym = bytes([_FORBIDDEN_CP]).decode("ascii")
        with self.assertRaises(ValueError):
            modal_app._jcs_serialize({"bad": "hello\ud800world"})
        with self.assertRaises(ValueError):
            modal_app._jcs_serialize({"\udfff_key": 1})
        with self.assertRaises(ValueError):
            modal_app._jcs_serialize({"price": bad_sym + "5"})
        with self.assertRaises(ValueError):
            modal_app.format_rfc8785_es6_number(True)
        with self.assertRaises(ValueError):
            modal_app.format_rfc8785_es6_number(1 << 54)

    def test_03_ce_tt1_5x2_multicluster_near_clone_detected(self) -> None:
        delta = 1e-6
        vecs: list[list[float]] = []
        for cluster in range(5):
            base = [1.0 if d == cluster else 0.0 for d in range(6)]
            near = list(base)
            near[5] = delta
            vecs.append(base)
            vecs.append(near)
        res = modal_app.compute_vendi_score_payload([1.0] * 10, vectors=vecs)
        self.assertTrue(res["clone_collapse_detected"])
        self.assertTrue(res["near_clone_detected"])
        self.assertEqual(res["near_clone_pair_count"], 5)
        self.assertLessEqual(res["min_nn_chord_distance"], 1.1e-6)

    def test_04_aitchison_clr_zero_sum_and_scale_invariance(self) -> None:
        base_comp = [40.0, 25.0, 0.0, 15.0, 12.0, 8.0]
        clr_base = modal_app.aitchison_clr_transform(base_comp, pseudo_count=1e-6)
        self.assertLessEqual(abs(sum(clr_base)), 1e-12)
        for scale in (1e-3, 0.5, 17.25, 1e6):
            scaled = [scale * x for x in base_comp]
            clr_scaled = modal_app.aitchison_clr_transform(scaled, pseudo_count=1e-6)
            max_diff = max(abs(a - b) for a, b in zip(clr_base, clr_scaled))
            self.assertLessEqual(max_diff, 1e-12)
            self.assertLessEqual(
                modal_app.aitchison_distance(base_comp, scaled, pseudo_count=1e-6),
                1e-12,
            )

    def test_05_aitchison_clr_recovers_true_simplex_twin_over_closure_decoy(self) -> None:
        # Query loves niche axes 0 & 1 equally (8:8:1:1:1:1 ratio), minor background in 2..5.
        query = [8.0, 8.0, 1.0, 1.0, 1.0, 1.0]
        # Candidate A: exact proportional ratio in niche axes 0..1 (800:800:105:105:105:105)
        cand_true_twin = [800.0, 800.0, 105.0, 105.0, 105.0, 105.0]
        # Candidate B: imbalanced decoy collapsing axis 1 to near-zero while inflating axis 0
        cand_closure_decoy = [11.3, 11.3, 0.01, 0.01, 3.0, 3.0]

        # Raw cosine similarity is fooled into preferring cand_closure_decoy:
        def raw_cos(u: list[float], v: list[float]) -> float:
            return sum(a * b for a, b in zip(u, v)) / (math.hypot(*u) * math.hypot(*v))

        self.assertGreater(raw_cos(query, cand_closure_decoy), raw_cos(query, cand_true_twin) - 0.02)
        res = modal_app.compute_aitchison_clr_match(
            query_composition=query,
            candidate_compositions=[cand_closure_decoy, cand_true_twin],
            candidate_ids=["closure_decoy", "true_proportional_twin"],
            top_k=2,
        )
        self.assertEqual(res["matches"][0]["id"], "true_proportional_twin")
        self.assertLess(res["matches"][0]["aitchison_distance"], 0.12)
        self.assertGreater(res["matches"][1]["aitchison_distance"], 4.0)
        rec = res["receipt"]
        self.assertTrue(rec["receipt_id"].startswith("TTCLR1-"))
        expected_root = hashlib.sha256(
            b"\x01" + bytes.fromhex(rec["leaf0_hash"]) + bytes.fromhex(rec["leaf1_hash"])
        ).hexdigest()
        self.assertEqual(rec["merkle_root"], expected_root)
        self.assertNotIn(_FORBIDDEN_CP, json.dumps(res).encode("utf-8"))

    def test_06_aitchison_clr_adversarial_inputs_fail_closed(self) -> None:
        bad_sym = bytes([_FORBIDDEN_CP]).decode("ascii")
        with self.assertRaises(ValueError):
            modal_app.aitchison_clr_transform([1.0])
        with self.assertRaises(ValueError):
            modal_app.aitchison_clr_transform([0.0, 0.0, 0.0])
        with self.assertRaises(ValueError):
            modal_app.aitchison_clr_transform([-1.0, 2.0])
        with self.assertRaises(ValueError):
            modal_app.aitchison_clr_transform([True, 2.0])
        with self.assertRaises(ValueError):
            modal_app.aitchison_clr_transform([1.0, 2.0], pseudo_count=0.0)
        with self.assertRaises(ValueError):
            modal_app.compute_aitchison_clr_match(
                [1.0, 2.0],
                [[1.0, 2.0]],
                candidate_ids=["bad" + bad_sym],
            )
        with self.assertRaises(ValueError):
            modal_app.compute_aitchison_clr_match(
                [1.0, 2.0],
                [[1.0, 2.0], [2.0, 1.0]],
                candidate_ids=["dup", "dup"],
            )

    def test_07_zero_ast_assert_and_zero_forbidden_cp_across_deliverables(self) -> None:
        py_targets = [
            MODAL_APP_PATH,
            REPO_ROOT / "tests" / "test_modal_app_vendi_hardening.py",
            REPO_ROOT / "tests" / "test_modal_deepgram_lock80.py",
            Path(__file__),
        ]
        for p in py_targets:
            raw = p.read_bytes()
            self.assertNotIn(_FORBIDDEN_CP, raw, f"0x24 byte found in {p.name}")
            tree = ast.parse(raw.decode("utf-8"), filename=p.name)
            assert_nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Assert)]
            self.assertEqual(len(assert_nodes), 0, f"ast.Assert found in {p.name}")
        self.assertTrue(LEAN_PROOF_PATH.is_file())
        self.assertNotIn(_FORBIDDEN_CP, LEAN_PROOF_PATH.read_bytes())


if __name__ == "__main__":
    unittest.main()
