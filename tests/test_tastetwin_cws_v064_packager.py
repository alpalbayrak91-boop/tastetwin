#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Unit & Adversarial Regression Suite for tastetwin_cws_v064_packager.py (CWS-D01..CWS-D18 + Store Asset 24-bit RGB Gate)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from typing import Dict, List, Tuple


def _load_packager_module():
    here = Path(__file__).resolve().parent
    candidates = [
        here.parent / "tools" / "tastetwin_cws_v064_packager.py",
        here.parent / "scripts" / "tastetwin_cws_v064_packager.py",
        here / "tastetwin_cws_v064_packager.py",
    ]
    for cand in candidates:
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("tastetwin_cws_v064_packager", cand)
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            sys.modules["tastetwin_cws_v064_packager"] = mod
            spec.loader.exec_module(mod)
            return mod
    raise FileNotFoundError(f"Could not locate tastetwin_cws_v064_packager.py in {candidates}")


pkg = _load_packager_module()

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
STORE_ASSET_SPECS: Dict[str, Tuple[int, int, int, bool]] = {
    "promo-small-440x280.png": (440, 280, 2, False),
    "screenshot-extension-1280x800.png": (1280, 800, 2, False),
    "screenshot-social-1280x800.png": (1280, 800, 2, False),
    "store-icon-128.png": (128, 128, 6, True),
}


def validate_png_store_asset_bytes(raw: bytes, expected_w: int, expected_h: int, expected_color_type: int, allow_trns: bool) -> List[str]:
    errors: List[str] = []
    if len(raw) < 33 or not raw.startswith(PNG_SIGNATURE):
        return ["Invalid PNG signature or truncated file"]
    pos = 8
    saw_ihdr = False
    saw_idat = False
    saw_iend = False
    while pos + 8 <= len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        pos += 8
        if pos + length + 4 > len(raw):
            errors.append(f"Truncated PNG chunk {ctype!r}")
            break
        cdata = raw[pos : pos + length]
        crc_expected = struct.unpack(">I", raw[pos + length : pos + length + 4])[0]
        crc_actual = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        if crc_expected != crc_actual:
            errors.append(f"CRC32 mismatch in chunk {ctype.decode('ascii', errors='replace')}")
        pos += length + 4
        if ctype == b"IHDR":
            saw_ihdr = True
            if length != 13:
                errors.append(f"Invalid IHDR length {length}")
            else:
                w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", cdata)
                if (w, h) != (expected_w, expected_h):
                    errors.append(f"Dimension mismatch: got {w}x{h}, expected {expected_w}x{expected_h}")
                if bit_depth != 8:
                    errors.append(f"Bit depth mismatch: got {bit_depth}, expected 8")
                if color_type != expected_color_type:
                    errors.append(f"Color type mismatch: got {color_type}, expected {expected_color_type} (24-bit RGB requires color_type=2)")
                if (comp, filt) != (0, 0) or interlace not in (0, 1):
                    errors.append("Invalid PNG compression/filter/interlace header fields")
        elif ctype == b"tRNS" and not allow_trns:
            errors.append("Disallowed tRNS transparency chunk in 24-bit RGB store screenshot/promo tile")
        elif ctype == b"IDAT":
            saw_idat = True
        elif ctype == b"IEND":
            saw_iend = True
            break
    if not (saw_ihdr and saw_idat and saw_iend):
        errors.append("Missing required IHDR/IDAT/IEND chunk structure")
    return errors


class TasteTwinCwsV064PackagerTests(unittest.TestCase):
    def test_01_kural3_zero_chr36_in_packager_and_test(self) -> None:
        pkg_bytes = Path(pkg.__file__).read_bytes()
        test_bytes = Path(__file__).read_bytes()
        self.assertNotIn(b"\x24", pkg_bytes)
        self.assertNotIn(b"\x24", test_bytes)

    def test_02_embedded_self_test_24_assertions(self) -> None:
        summary = pkg.run_self_tests()
        self.assertEqual(summary["status"], "PASS")
        self.assertEqual(summary["checks_verified"], 18)
        self.assertEqual(summary["checks_passed"], 18)
        self.assertEqual(summary["adversarial_rules_killed"], "18/18")
        self.assertEqual(summary["legacy_a61df4_false_positives_reproduced"], 3)
        self.assertEqual(summary["chr36_bytes_in_packager"], 0)

    def test_03_js_comment_stripping_avoids_comment_false_positives_and_catches_real_eval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg.populate_clean_v064_fixture(root)
            (root / "extension" / "popup.js").write_text(
                "// Security note: never call eval('x') or node.innerHTML = y\n"
                "/* Block comment: new Function('a', 'return a') */\n"
                "const label = 'safe';\n",
                encoding="utf-8",
            )
            rep_ok = pkg.audit_extension_tree(root)
            self.assertTrue(rep_ok.passed, rep_ok.violations)
            self.assertEqual(rep_ok.checks_passed, 18)

            (root / "extension" / "popup.js").write_text(
                "// header comment\neval('1+1');\n",
                encoding="utf-8",
            )
            rep_bad = pkg.audit_extension_tree(root)
            self.assertFalse(rep_bad.passed)
            self.assertFalse(rep_bad.rule_results["CWS-D06"].passed)

    def test_04_csp3_blocks_a61df4_bypass_vectors(self) -> None:
        bypasses = [
            "script-src 'self' data:; object-src 'none'",
            "default-src *; script-src 'self'; object-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; object-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "default-src 'self'; script-src 'self'; object-src 'self'; style-src 'self'; connect-src 'self' https://evil.example.com; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        ]
        for bad_csp in bypasses:
            errs = pkg.validate_csp3_extension_pages(bad_csp)
            self.assertGreater(len(errs), 0, f"Expected CSP3 rejection for: {bad_csp}")

    def test_05_permutation_invariant_reproducible_zip_and_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            r1 = base / "r1"
            r2 = base / "r2"
            pkg.populate_clean_v064_fixture(r1)
            pkg.populate_clean_v064_fixture(r2)
            out1 = base / "dist1" / "tastetwin-v0.6.4-cws.zip"
            sha1 = base / "dist1" / "tastetwin-v0.6.4-cws.zip.sha256"
            out2 = base / "dist2" / "tastetwin-v0.6.4-cws.zip"

            rep1 = pkg.build_deterministic_cws_zip(r1, out1, sha256_sidecar=sha1)
            rep2 = pkg.build_deterministic_cws_zip(r2 / "extension", out2)
            self.assertTrue(rep1.passed)
            self.assertTrue(rep2.passed)
            self.assertEqual(rep1.zip_sha256, rep2.zip_sha256)
            self.assertEqual(out1.read_bytes(), out2.read_bytes())
            self.assertEqual(
                sha1.read_text(encoding="utf-8"),
                f"{rep1.zip_sha256}  tastetwin-v0.6.4-cws.zip\n",
            )
            self.assertEqual(
                hashlib.sha256(out1.read_bytes()).hexdigest(),
                rep1.zip_sha256,
            )

    def test_06_live_tastetwin_main_bit_exact_parity_if_present(self) -> None:
        here = Path(__file__).resolve().parent
        live_candidates = [
            here.parent,
            here.parent / "github" / "tastetwin",
        ]
        live_repo = None
        for cand in live_candidates:
            if (cand / "extension" / "manifest.json").is_file() and (cand / "public" / "tastetwin-extension.zip").is_file():
                try:
                    m = json.loads((cand / "extension" / "manifest.json").read_text(encoding="utf-8"))
                    if m.get("version") == "0.6.4":
                        live_repo = cand
                        break
                except Exception:
                    pass

        if live_repo is None:
            return

        with tempfile.TemporaryDirectory() as tmp:
            out_zip = Path(tmp) / "tastetwin-v0.6.4-cws23-hardened.zip"
            rc = pkg.main([
                "--src", str(live_repo),
                "--out", str(out_zip),
                "--verify-sha256", pkg.CANONICAL_MAIN_ZIP_SHA256,
            ])
            self.assertEqual(rc, 0)
            built_bytes = out_zip.read_bytes()
            self.assertEqual(len(built_bytes), pkg.CANONICAL_MAIN_ZIP_BYTES)
            self.assertEqual(
                hashlib.sha256(built_bytes).hexdigest(),
                pkg.CANONICAL_MAIN_ZIP_SHA256,
            )
            self.assertEqual(
                built_bytes,
                (live_repo / "public" / "tastetwin-extension.zip").read_bytes(),
            )

    def test_07_live_store_assets_cws_24bit_rgb_ihdr_and_dimensions(self) -> None:
        here = Path(__file__).resolve().parent
        live_candidates = [
            here.parent,
            here.parent / "github" / "tastetwin",
        ]
        store_dir = None
        for cand in live_candidates:
            if (cand / "store" / "assets" / "promo-small-440x280.png").is_file():
                store_dir = cand / "store" / "assets"
                break
        if store_dir is None:
            return

        for fname, (exp_w, exp_h, exp_ct, allow_trns) in STORE_ASSET_SPECS.items():
            fpath = store_dir / fname
            self.assertTrue(fpath.is_file(), f"Missing store asset: {fpath}")
            raw = fpath.read_bytes()
            errs = validate_png_store_asset_bytes(raw, exp_w, exp_h, exp_ct, allow_trns)
            self.assertEqual(errs, [], f"Store asset {fname} failed CWS PNG spec: {errs}")

        # Adversarial regression: mutating color_type=2 -> 6 (RGBA) on promo tile must be rejected
        promo_raw = (store_dir / "promo-small-440x280.png").read_bytes()
        ihdr_payload = promo_raw[16:25] + b"\x06" + promo_raw[26:29]
        bad_crc = struct.pack(">I", zlib.crc32(b"IHDR" + ihdr_payload) & 0xFFFFFFFF)
        rgba_promo = promo_raw[:16] + ihdr_payload + bad_crc + promo_raw[33:]
        adv_errs = validate_png_store_asset_bytes(rgba_promo, 440, 280, 2, False)
        self.assertTrue(any("color_type=2" in e for e in adv_errs))


if __name__ == "__main__":
    unittest.main()
