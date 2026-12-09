"""ASGI & unit tests for TasteTwin Modal Serverless + Deepgram Nova-2 + Lock-80 Credit Shield
+ Aitchison CLR ASGI endpoint (IS-AWEBGEM-7ED1C5 & IS-GUNDEM-08:MT-K9-03).

Zero ASCII-0x24 and zero ast.Assert policy enforced (python3 -O -W error safe).
"""

from __future__ import annotations

import hashlib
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
MODAL_APP_PATH = Path(__file__).resolve().parents[1] / "modal_app.py"
SPEC = importlib.util.spec_from_file_location("tastetwin_modal_app_v12", MODAL_APP_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Cannot load module spec from {MODAL_APP_PATH}")
modal_app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(modal_app)


@unittest.skipUnless(_TESTCLIENT_AVAILABLE, "fastapi TestClient not installed in pure stdlib env")
class TestTasteTwinModalDeepgramLock80(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(modal_app.web_app)

    def test_01_zero_forbidden_cp_in_modal_app_and_tests(self) -> None:
        self.assertNotIn(_FORBIDDEN_CP, MODAL_APP_PATH.read_bytes())
        self.assertNotIn(_FORBIDDEN_CP, Path(__file__).read_bytes())

    def test_02_healthz_and_lock80_status_endpoints(self) -> None:
        r_health = self.client.get("/healthz")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["currency"], "USD")
        self.assertEqual(r_health.json()["status"], "ok")

        r_lock = self.client.get(
            "/api/v1/credit/lock80-status",
            params={"initial_credit_uusd": 200_000_000, "remaining_credit_uusd": 150_000_000},
        )
        self.assertEqual(r_lock.status_code, 200)
        body = r_lock.json()
        self.assertFalse(body["lock80_triggered"])
        self.assertEqual(body["shield_floor_uusd"], 40_000_000)
        self.assertEqual(body["consumed_bps"], 2500)
        self.assertEqual(body["cash_outflow_usd"], "0.0000 USD")

    def test_03_voice_deepgram_transcribe_orthogonal_pairing_and_rfc6962_receipt(self) -> None:
        payload = {
            "audio_duration_ms": 60_000,
            "compute_ms": 1_000,
            "transcript_override": "Intimate Bergman Tarkovsky chamber drama portrait",
            "candidate_vectors": [
                [0.0, 1.0, 0.0, 0.0, 0.0, 0.0],
                [0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
            ],
            "initial_credit_uusd": 200_000_000,
            "remaining_credit_uusd": 200_000_000,
            "bill_credit_simulation": True,
        }
        resp = self.client.post("/api/v1/voice/deepgram-transcribe", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["provider_mode"], "local_deterministic_transcript")
        self.assertEqual(data["voice_vector_6d"], [1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        self.assertAlmostEqual(data["vendi"]["vs2"], 3.0, places=6)
        self.assertFalse(data["vendi"]["clone_collapse_detected"])
        self.assertEqual(data["metering"]["billed_total_uusd"], 4318)
        self.assertEqual(data["metering"]["remaining_after_uusd"], 200_000_000 - 4318)
        self.assertEqual(data["metering"]["cash_outflow_usd"], "0.0000 USD")
        rec = data["receipt"]
        self.assertTrue(rec["receipt_id"].startswith("TTMOD1-"))
        expected_root = hashlib.sha256(
            b"\x01" + bytes.fromhex(rec["leaf0_hash"]) + bytes.fromhex(rec["leaf1_hash"])
        ).hexdigest()
        self.assertEqual(rec["merkle_root"], expected_root)
        self.assertEqual(rec["receipt_id"], "TTMOD1-" + expected_root[:12].upper())
        self.assertNotIn(_FORBIDDEN_CP, json.dumps(data).encode("utf-8"))

    def test_04_lock80_exact_boundary_pass_vs_429_block(self) -> None:
        ok_payload = {
            "audio_duration_ms": 60_000,
            "compute_ms": 1_000,
            "transcript_override": "Kubrick Solaris cyberpunk scifi",
            "initial_credit_uusd": 200_000_000,
            "remaining_credit_uusd": 40_004_318,
            "bill_credit_simulation": True,
        }
        r_ok = self.client.post("/api/v1/voice/deepgram-transcribe", json=ok_payload)
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["metering"]["remaining_after_uusd"], 40_000_000)

        block_payload = dict(ok_payload, remaining_credit_uusd=40_004_317)
        r_429 = self.client.post("/api/v1/voice/deepgram-transcribe", json=block_payload)
        self.assertEqual(r_429.status_code, 429)
        self.assertIn("LOCK80_CREDIT_SHIELD_ACTIVE", r_429.json()["detail"])

    def test_05_clone_mirage_and_fail_closed_adversarial_guards(self) -> None:
        bad_sym = bytes([_FORBIDDEN_CP]).decode("ascii")
        clone_payload = {
            "audio_duration_ms": 15_000,
            "compute_ms": 200,
            "transcript_override": "Kubrick Solaris cyberpunk scifi",
            "candidate_vectors": [[0.0, 1.0, 0.0, 0.0, 0.0, 0.0]] * 3,
            "bill_credit_simulation": False,
        }
        r_clone = self.client.post("/api/v1/voice/deepgram-transcribe", json=clone_payload)
        self.assertEqual(r_clone.status_code, 200)
        vendi = r_clone.json()["vendi"]
        self.assertAlmostEqual(vendi["vs2"], 1.0, places=6)
        self.assertAlmostEqual(vendi["hhi_inverse"], 4.0, places=6)
        self.assertTrue(vendi["clone_collapse_detected"])

        bad_cp = dict(clone_payload, transcript_override="Ticket " + bad_sym + "15")
        self.assertEqual(self.client.post("/api/v1/voice/deepgram-transcribe", json=bad_cp).status_code, 400)

        sha_payload = {
            "audio_duration_ms": 10_000,
            "compute_ms": 100,
            "audio_sha256_hex": "a1" * 32,
            "bill_credit_simulation": False,
        }
        r_sha = self.client.post("/api/v1/voice/deepgram-transcribe", json=sha_payload)
        self.assertEqual(r_sha.status_code, 200)
        self.assertEqual(r_sha.json()["provider_mode"], "local_deterministic_audio_sha256")

    def test_06_aitchison_clr_match_asgi_endpoint(self) -> None:
        payload = {
            "query_composition": [40.0, 40.0, 5.0, 5.0, 5.0, 5.0],
            "candidate_compositions": [
                [400.0, 400.0, 50.0, 50.0, 50.0, 50.0],
                [5.0, 5.0, 40.0, 40.0, 5.0, 5.0],
            ],
            "candidate_ids": ["twin_scaled_10x", "orth_genre_profile"],
            "top_k": 2,
        }
        resp = self.client.post("/api/v1/taste/aitchison-clr-match", json=payload)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["matches"][0]["id"], "twin_scaled_10x")
        self.assertEqual(body["matches"][0]["aitchison_distance"], 0.0)
        self.assertTrue(body["receipt"]["receipt_id"].startswith("TTCLR1-"))
        self.assertEqual(body["currency"], "USD")


if __name__ == "__main__":
    unittest.main()
