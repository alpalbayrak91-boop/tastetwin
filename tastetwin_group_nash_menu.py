"""TasteTwin TT011 Self-Contained Multi-Guest EU-14 Allergen-Safe Nash Bargaining Menu Optimizer (v0.9.3).

Promotes IS-GUNDEM-08 (MT-K9-DEC09-01: Nash Bargaining -> Hospitality & Group Tasting Menu)
and products_v2/tastetwin TT011 directly into the public TasteTwin repository with zero external
runtime dependencies (Python 3.11+ stdlib only):
- Multi-guest (2..12) individual flavor preference vectors, disagreement baselines, and positive
  utility_scale weights.
- Fail-closed union veto across EU Regulation 1169/2011 Annex II direct allergens, may_contain
  trace allergens, undeclared allergens under strict mode, personal forbidden tags, and required tags.
- Exact Decimal USD total and per-item budget caps.
- Scale-invariant log-free exact rational (Fraction) Nash Bargaining Product combined with
  Hardened Centered Order-2 Vendi diversity (VS_2).
- Scale-invariant deterministic Rawlsian Leximin fallback when every feasible bundle has zero
  Nash surplus.
- Overflow/underflow-safe max_abs-prescaled centered_vendi_score_order2 (CE-TT11-7: eliminates
  1e308 unnormalized sum overflow and 1e-120 false zero-norm filtering).
- Constraint-aware min_damped_vs2 optimization and cheapest_feasible_seed guarantee (CE-TT11-1..6).
- Exact combinatorial audit on small candidate pools (<= 14 eligible items, max_items <= 4),
  arithmetic-mean utilitarian minority-crush counterfactual comparison, and RFC 8785 ES6 JCS
  SHA-256 receipts (TT011-...).
- Strict USD-only policy (zero ASCII-0x24 bytes) and zero ast.Assert statements (python3 -O safe).
"""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import itertools
import json
import math
import os
import pathlib
import re
import stat
from typing import Any, Mapping, Sequence
import unicodedata

RULE_ID_TT011: str = "TT011"
SCHEMA_VERSION: str = "tastetwin-v0.9.3"
TOOL_VERSION: str = "0.9.3"
DEFAULT_DISPERSION_TAU: float = 0.25
MAX_JSON_FILE_BYTES: int = 16 * 1024 * 1024
MIN_GUESTS: int = 2
MAX_GUESTS: int = 12
DEFAULT_EXACT_AUDIT_MAX_POOL: int = 14
MAX_GROUP_EXACT_AUDIT_POOL: int = 20
MAX_EXACT_AUDIT_ITEMS: int = 4
UTILITY_SCALE: int = 1_000_000
FORBIDDEN_CURRENCY_CODEPOINT: int = 0x24
MAX_PRICE_USD_DECIMAL: Decimal = Decimal("1000000000000")
MIN_DECIMAL_EXPONENT: int = -18
MAX_ABS_RATIONAL_BOUND: Fraction = Fraction(1_000_000_000_000, 1)
MAX_RATIONAL_STR_LEN: int = 64
MAX_ABS_RATIONAL_EXPONENT: int = 18
MAX_RATIONAL_BIT_LENGTH: int = 128
_FORBIDDEN_ID_CATEGORIES: frozenset[str] = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
_ALLERGEN_COMPOUND_SPLIT_RE = re.compile(r"[,;/()\[\]&+|]+")
_SQRT2_FLOAT: float = math.sqrt(2.0)

EU14_ALLERGENS: frozenset[str] = frozenset(
    {
        "celery",
        "cereals_gluten",
        "crustaceans",
        "eggs",
        "fish",
        "lupin",
        "milk",
        "molluscs",
        "mustard",
        "peanuts",
        "sesame",
        "soybeans",
        "sulphites",
        "tree_nuts",
    }
)

EU14_ALLERGEN_ALIASES: dict[str, str] = {
    "gluten": "cereals_gluten",
    "wheat": "cereals_gluten",
    "spelt": "cereals_gluten",
    "khorasan": "cereals_gluten",
    "khorasan_wheat": "cereals_gluten",
    "kamut": "cereals_gluten",
    "rye": "cereals_gluten",
    "barley": "cereals_gluten",
    "oat": "cereals_gluten",
    "oats": "cereals_gluten",
    "semolina": "cereals_gluten",
    "wheat_flour": "cereals_gluten",
    "wheat_gluten": "cereals_gluten",
    "crustacean": "crustaceans",
    "shrimp": "crustaceans",
    "prawn": "crustaceans",
    "prawns": "crustaceans",
    "crab": "crustaceans",
    "lobster": "crustaceans",
    "egg": "eggs",
    "egg_white": "eggs",
    "egg_yolk": "eggs",
    "peanut": "peanuts",
    "groundnut": "peanuts",
    "groundnuts": "peanuts",
    "arachis": "peanuts",
    "arachis_oil": "peanuts",
    "peanut_oil": "peanuts",
    "soy": "soybeans",
    "soya": "soybeans",
    "soybean": "soybeans",
    "tofu": "soybeans",
    "edamame": "soybeans",
    "soy_lecithin": "soybeans",
    "soya_lecithin": "soybeans",
    "dairy": "milk",
    "lactose": "milk",
    "whey": "milk",
    "casein": "milk",
    "butter": "milk",
    "cream": "milk",
    "nuts": "tree_nuts",
    "tree_nut": "tree_nuts",
    "almond": "tree_nuts",
    "almonds": "tree_nuts",
    "hazelnut": "tree_nuts",
    "hazelnuts": "tree_nuts",
    "walnut": "tree_nuts",
    "walnuts": "tree_nuts",
    "cashew": "tree_nuts",
    "cashews": "tree_nuts",
    "pecan": "tree_nuts",
    "pecans": "tree_nuts",
    "brazil_nut": "tree_nuts",
    "brazil_nuts": "tree_nuts",
    "pistachio": "tree_nuts",
    "pistachios": "tree_nuts",
    "macadamia": "tree_nuts",
    "queensland_nut": "tree_nuts",
    "sesame_seed": "sesame",
    "sesame_seeds": "sesame",
    "sesame_oil": "sesame",
    "tahini": "sesame",
    "sulfite": "sulphites",
    "sulfites": "sulphites",
    "sulphite": "sulphites",
    "sulfur_dioxide": "sulphites",
    "sulphur_dioxide": "sulphites",
    "so2": "sulphites",
    "mollusc": "molluscs",
    "mollusk": "molluscs",
    "mollusks": "molluscs",
    "mussel": "molluscs",
    "mussels": "molluscs",
    "oyster": "molluscs",
    "oysters": "molluscs",
    "squid": "molluscs",
    "celeriac": "celery",
    "lupine": "lupin",
    "lupins": "lupin",
    "mustard_seed": "mustard",
    "mustard_seeds": "mustard",
}


def _reject_forbidden_text(value: str, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    for ch in value:
        cp = ord(ch)
        if cp == FORBIDDEN_CURRENCY_CODEPOINT:
            raise ValueError(f"FORBIDDEN_CURRENCY_SYMBOL_IN_{label.upper()}")
        if 0xD800 <= cp <= 0xDFFF:
            raise ValueError(f"SURROGATE_CODEPOINT_IN_{label.upper()}")
    return value


def _validate_clean_identifier(raw: Any, label: str) -> str:
    if not isinstance(raw, str):
        raise ValueError(f"{label} must be a non-empty string")
    _reject_forbidden_text(raw, label)
    if any(
        ord(ch) < 32 or ord(ch) == 127 or unicodedata.category(ch) in _FORBIDDEN_ID_CATEGORIES
        for ch in raw
    ):
        raise ValueError(f"CONTROL_CHAR_IN_{label.upper()}")
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError(f"{label} must be a non-empty string")
    return cleaned


def _strip_invisible_and_nfkc(token: str) -> str:
    nfkc = unicodedata.normalize("NFKC", token)
    nfd = unicodedata.normalize("NFD", nfkc)
    cleaned = "".join(
        ch for ch in nfd if unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Mn")
    )
    return unicodedata.normalize("NFC", cleaned)


def canonicalize_allergen(token: str) -> str:
    cleaned = _strip_invisible_and_nfkc(token).strip(" \t\r\n.,;:!?()[]{}\"'`")
    norm = "_".join(cleaned.lower().replace("-", "_").split())
    return EU14_ALLERGEN_ALIASES.get(norm, norm)


def _normalize_allergen_set(values: Sequence[str] | None) -> set[str]:
    if not values:
        return set()
    if isinstance(values, (str, bytes)):
        raise ValueError("ALLERGEN_COLLECTION_MUST_BE_SEQUENCE")
    out: set[str] = set()
    for v in values:
        if not isinstance(v, str):
            continue
        cleaned = _strip_invisible_and_nfkc(v)
        if not cleaned.strip():
            continue
        parts = [
            p for p in _ALLERGEN_COMPOUND_SPLIT_RE.split(cleaned) if p.strip(" \t\r\n.,;:!?\"'`")
        ]
        if len(parts) > 1:
            for part in parts:
                canon = canonicalize_allergen(part)
                if canon:
                    out.add(canon)
        else:
            canon = canonicalize_allergen(cleaned)
            if canon:
                out.add(canon)
    return out


def _normalize_token_set(values: Sequence[str] | None) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple, set, frozenset)):
        raise ValueError("TOKEN_COLLECTION_MUST_BE_SEQUENCE")
    out: set[str] = set()
    for v in values:
        if not isinstance(v, str):
            raise ValueError("TOKEN_ELEMENT_MUST_BE_STR")
        cleaned = _strip_invisible_and_nfkc(v).strip().lower()
        if cleaned:
            out.add(cleaned)
    return out


def _validate_allergen_field_schema(raw: Any, field_name: str) -> tuple[bool, str | None]:
    if raw is None:
        return True, None
    if not isinstance(raw, list):
        code = "ALLERGEN_MALFORMED_TYPE" if field_name == "allergens" else "MAY_CONTAIN_MALFORMED_TYPE"
        return False, code
    for elem in raw:
        if not isinstance(elem, str):
            code = (
                "ALLERGEN_MALFORMED_ELEMENT"
                if field_name == "allergens"
                else "MAY_CONTAIN_MALFORMED_ELEMENT"
            )
            return False, code
        visible = _strip_invisible_and_nfkc(elem).strip(" \t\r\n.,;:!?()[]{}\"'`")
        if not visible:
            code = (
                "ALLERGEN_MALFORMED_ELEMENT"
                if field_name == "allergens"
                else "MAY_CONTAIN_MALFORMED_ELEMENT"
            )
            return False, code
    return True, None


def _to_finite_float(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite numeric value")
    try:
        fx = float(value)
    except OverflowError as exc:
        raise ValueError(f"{label} overflows finite float") from exc
    if not math.isfinite(fx):
        raise ValueError(f"{label} must be finite")
    return 0.0 if fx == 0.0 else fx


def _validate_vector(
    vec: Any,
    expected_dim: int | None = None,
    label: str = "vec",
) -> list[float]:
    if not isinstance(vec, (list, tuple)) or len(vec) == 0:
        raise ValueError(f"{label} must be a non-empty list of finite numbers")
    if expected_dim is not None and len(vec) != expected_dim:
        raise ValueError(f"{label} dimension {len(vec)} does not match expected {expected_dim}")
    return [_to_finite_float(x, f"{label}[{idx}]") for idx, x in enumerate(vec)]


def _unit_normalize_safe(vec: Sequence[float]) -> tuple[list[float], float]:
    """Overflow/underflow-safe L2 normalization via max_abs pre-scaling (CE-TT11-7)."""
    max_abs = max((abs(x) for x in vec), default=0.0)
    if max_abs <= 1e-150:
        return [0.0 for _ in vec], 0.0
    scaled = [x / max_abs for x in vec]
    scaled_norm = math.sqrt(sum(s * s for s in scaled))
    return [s / scaled_norm for s in scaled], max_abs * scaled_norm


def cosine_sim(a: Sequence[float], b: Sequence[float]) -> float:
    va = _validate_vector(a, label="a")
    vb = _validate_vector(b, expected_dim=len(va), label="b")
    ua, na = _unit_normalize_safe(va)
    ub, nb = _unit_normalize_safe(vb)
    if na == 0.0 or nb == 0.0:
        return 0.0
    sim = sum(x * y for x, y in zip(ua, ub))
    if sim > 1.0:
        return 1.0
    if sim < -1.0:
        return -1.0
    return 0.0 if sim == 0.0 else sim


def _median(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    mid = len(s) // 2
    if len(s) % 2 == 1:
        return s[mid]
    return 0.5 * (s[mid - 1] + s[mid])


def centered_vendi_score_order2(
    vectors: Sequence[Sequence[float]],
    eps: float = 1e-12,
    dispersion_tau: float = DEFAULT_DISPERSION_TAU,
) -> dict[str, Any]:
    """Overflow-safe Hardened Centered Order-2 Vendi Score with TT007 v2 damping (CE-TT11-7)."""
    eps_val = _to_finite_float(eps, "eps")
    if eps_val < 0.0:
        raise ValueError("eps must be non-negative")
    tau_val = _to_finite_float(dispersion_tau, "dispersion_tau")
    if tau_val < 0.0:
        raise ValueError("dispersion_tau must be non-negative")
    if not isinstance(vectors, (list, tuple)):
        raise ValueError("vectors must be a sequence")
    if len(vectors) == 0:
        return {
            "vs2": 0.0,
            "damped_vs2": 0.0,
            "active_count": 0,
            "effective_residual_count": 0,
            "zero_vectors_filtered": 0,
            "zero_residuals_filtered": 0,
            "min_pairwise_distance": 0.0,
            "median_pairwise_unit_distance": 0.0,
            "dispersion_tau": round(tau_val, 6),
            "dispersion_damping": 0.0,
            "degenerate_collapse": False,
        }

    first = _validate_vector(vectors[0], label="vectors[0]")
    dim = len(first)
    validated: list[list[float]] = [first]
    for idx in range(1, len(vectors)):
        validated.append(_validate_vector(vectors[idx], expected_dim=dim, label=f"vectors[{idx}]"))

    # Pre-scale entire matrix by global_max_abs when huge (>1e100) so mean_vec never overflows
    global_max_abs = max(max((abs(x) for x in v), default=0.0) for v in validated)
    scale_div = global_max_abs if global_max_abs > 1e100 else 1.0
    eff_eps = (eps_val / scale_div) if scale_div > 1.0 else eps_val

    active: list[list[float]] = []
    unit_active: list[list[float]] = []
    zero_vectors_filtered = 0
    for v in validated:
        sv = [x / scale_div for x in v] if scale_div != 1.0 else list(v)
        uv, nv = _unit_normalize_safe(sv)
        if nv <= eff_eps:
            zero_vectors_filtered += 1
        else:
            active.append(sv)
            unit_active.append(uv)

    k = len(active)
    if k == 0:
        return {
            "vs2": 0.0,
            "damped_vs2": 0.0,
            "active_count": 0,
            "effective_residual_count": 0,
            "zero_vectors_filtered": zero_vectors_filtered,
            "zero_residuals_filtered": 0,
            "min_pairwise_distance": 0.0,
            "median_pairwise_unit_distance": 0.0,
            "dispersion_tau": round(tau_val, 6),
            "dispersion_damping": 0.0,
            "degenerate_collapse": False,
        }
    if k == 1:
        return {
            "vs2": 1.0,
            "damped_vs2": 1.0,
            "active_count": 1,
            "effective_residual_count": 0,
            "zero_vectors_filtered": zero_vectors_filtered,
            "zero_residuals_filtered": 1,
            "min_pairwise_distance": 0.0,
            "median_pairwise_unit_distance": 0.0,
            "dispersion_tau": round(tau_val, 6),
            "dispersion_damping": 0.0,
            "degenerate_collapse": False,
        }

    pairwise_dists: list[float] = []
    min_dist = math.inf
    for i in range(k):
        for j in range(i + 1, k):
            d_ij = math.hypot(*(unit_active[i][c] - unit_active[j][c] for c in range(dim)))
            pairwise_dists.append(d_ij)
            if d_ij < min_dist:
                min_dist = d_ij
    med_dist = _median(pairwise_dists)

    if tau_val == 0.0:
        damping = 1.0
    else:
        ratio = med_dist / tau_val
        damping = 1.0 if ratio >= 1.0 else (ratio * ratio)

    mean_vec = [sum(v[c] for v in active) / k for c in range(dim)]
    unit_residuals: list[list[float]] = []
    zero_residuals_filtered = 0
    for v in active:
        res = [v[c] - mean_vec[c] for c in range(dim)]
        ur, nr = _unit_normalize_safe(res)
        if nr <= eff_eps:
            zero_residuals_filtered += 1
        else:
            unit_residuals.append(ur)

    m = len(unit_residuals)
    if m == 0:
        return {
            "vs2": 1.0,
            "damped_vs2": 1.0,
            "active_count": k,
            "effective_residual_count": 0,
            "zero_vectors_filtered": zero_vectors_filtered,
            "zero_residuals_filtered": zero_residuals_filtered,
            "min_pairwise_distance": round(min_dist, 6),
            "median_pairwise_unit_distance": round(med_dist, 6),
            "dispersion_tau": round(tau_val, 6),
            "dispersion_damping": round(damping, 6),
            "degenerate_collapse": True,
        }

    tr_k2 = 0.0
    for i in range(m):
        tr_k2 += 1.0
        for j in range(i + 1, m):
            dot_ij = sum(unit_residuals[i][c] * unit_residuals[j][c] for c in range(dim))
            tr_k2 += 2.0 * (dot_ij * dot_ij)
    vs2 = max(1.0, min(float(m), (m * m) / tr_k2))
    damped_vs2 = 1.0 + (vs2 - 1.0) * damping
    return {
        "vs2": round(vs2, 6),
        "damped_vs2": round(damped_vs2, 6),
        "active_count": k,
        "effective_residual_count": m,
        "zero_vectors_filtered": zero_vectors_filtered,
        "zero_residuals_filtered": zero_residuals_filtered,
        "min_pairwise_distance": round(min_dist, 6),
        "median_pairwise_unit_distance": round(med_dist, 6),
        "dispersion_tau": round(tau_val, 6),
        "dispersion_damping": round(damping, 6),
        "degenerate_collapse": False,
    }


def format_jcs_number(value: int | float) -> str:
    if isinstance(value, bool):
        raise ValueError("RFC8785_BOOL_NOT_NUMBER")
    if isinstance(value, int):
        if abs(value) > (1 << 53) - 1:
            raise ValueError("RFC8785_SAFE_INT_OVERFLOW")
        return str(value)
    if not isinstance(value, float) or not math.isfinite(value):
        raise ValueError("RFC8785_NON_FINITE")
    if value == 0.0:
        return "0"
    sign = "-" if value < 0.0 else ""
    text = repr(abs(value))
    if "e" in text or "E" in text:
        mantissa, exp_str = text.lower().split("e", 1)
        exp10 = int(exp_str)
    else:
        mantissa, exp10 = text, 0
    if "." in mantissa:
        int_part, frac_part = mantissa.split(".", 1)
    else:
        int_part, frac_part = mantissa, ""
    raw_digits = int_part + frac_part
    stripped_lead = raw_digits.lstrip("0")
    lead_zeros = len(raw_digits) - len(stripped_lead)
    digits = stripped_lead.rstrip("0")
    k = len(digits)
    n = len(int_part) - lead_zeros + exp10
    if k <= n <= 21:
        return f"{sign}{digits}{'0' * (n - k)}"
    if 0 < n <= 21:
        return f"{sign}{digits[:n]}.{digits[n:]}"
    if -6 < n <= 0:
        return f"{sign}0.{'0' * (-n)}{digits}"
    exp_out = n - 1
    exp_sign = "+" if exp_out >= 0 else "-"
    if k == 1:
        return f"{sign}{digits}e{exp_sign}{abs(exp_out)}"
    return f"{sign}{digits[0]}.{digits[1:]}e{exp_sign}{abs(exp_out)}"


def rfc8785_jcs(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return format_jcs_number(value)
    if isinstance(value, str):
        _reject_forbidden_text(value, "jcs_str")
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(rfc8785_jcs(item) for item in value) + "]"
    if isinstance(value, Mapping):
        items: list[tuple[str, Any]] = []
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError("RFC8785_KEY_MUST_BE_STR")
            _reject_forbidden_text(k, "jcs_key")
            items.append((k, v))
        items.sort(key=lambda kv: kv[0].encode("utf-16-be"))
        return "{" + ",".join(
            json.dumps(k, ensure_ascii=False, allow_nan=False) + ":" + rfc8785_jcs(v)
            for k, v in items
        ) + "}"
    raise ValueError(f"UNSUPPORTED_JCS_TYPE:{type(value).__name__}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in pairs:
        if key in out:
            raise ValueError(f"INVALID_DUPLICATE_JSON_KEY:{key}")
        out[key] = val
    return out


def _reject_nonfinite_json_constant(token: str) -> Any:
    raise ValueError(f"NON_FINITE_JSON_CONSTANT:{token}")


def load_group_menu_json_strict(text: str) -> Any:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("JSON input text must be a non-empty string")
    _reject_forbidden_text(text, "json_input")
    parsed = json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_nonfinite_json_constant,
    )
    rfc8785_jcs(parsed)
    return parsed


def validate_safe_path(
    path: str | pathlib.Path,
    *,
    anchor: str | pathlib.Path | None = None,
    for_write: bool = False,
) -> pathlib.Path:
    raw_str = os.fspath(path)
    if not raw_str or "\x00" in raw_str:
        raise ValueError("Invalid empty or NUL-containing file path")
    raw = pathlib.Path(raw_str)
    if raw.name in ("", ".", ".."):
        raise ValueError(f"Invalid target file path: {raw}")
    if raw.is_symlink():
        raise ValueError(f"Symlink target rejected: {raw}")
    resolved_parent = raw.parent.resolve(strict=False)
    candidate = resolved_parent / raw.name
    if candidate.is_symlink():
        raise ValueError(f"Symlink target rejected: {raw}")
    if anchor is not None:
        anchor_str = os.fspath(anchor)
        if not anchor_str or "\x00" in anchor_str:
            raise ValueError("Invalid anchor directory path")
        resolved_anchor = pathlib.Path(anchor_str).resolve(strict=False)
        if not candidate.is_relative_to(resolved_anchor):
            raise ValueError(f"Path escapes anchor directory: {raw}")
        if not candidate.resolve(strict=False).is_relative_to(resolved_anchor):
            raise ValueError(f"Path escapes anchor directory: {raw}")
    if for_write and candidate.exists() and candidate.is_dir():
        raise ValueError(f"Output path is a directory: {raw}")
    return candidate


def load_group_menu_file_strict(
    path: str | pathlib.Path,
    *,
    anchor: str | pathlib.Path | None = None,
    max_bytes: int = MAX_JSON_FILE_BYTES,
) -> Any:
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
        raise ValueError("max_bytes must be a positive integer")
    safe_path = validate_safe_path(path, anchor=anchor, for_write=False)
    if not safe_path.exists():
        raise FileNotFoundError(f"missing file: {path}")
    if safe_path.is_dir():
        raise ValueError(f"Expected file, got directory: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(safe_path, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"Non-regular file rejected: {path}")
        if st.st_size > max_bytes:
            raise ValueError(f"JSON file exceeds maximum allowed size ({max_bytes} bytes)")
    except Exception:
        os.close(fd)
        raise
    with os.fdopen(fd, "rb") as fh:
        raw_bytes = fh.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise ValueError(f"JSON file exceeds maximum allowed size ({max_bytes} bytes)")
    return load_group_menu_json_strict(raw_bytes.decode("utf-8"))


def build_demo_group_menu_payload() -> dict[str, Any]:
    return {
        "guests": [
            {
                "id": "guest_alp",
                "name": "Alp",
                "vec": [0.92, 0.78, 0.15, 0.20, 0.85, 0.30],
                "disagreement_utility": "0.05",
                "exclude_allergens": ["peanuts", "wheat"],
                "exclude_tags": ["alcohol"],
                "required_tags": ["fresh"],
            },
            {
                "id": "guest_deniz",
                "name": "Deniz",
                "vec": [0.85, 0.72, 0.20, 0.25, 0.80, 0.35],
                "disagreement_utility": "0.05",
                "exclude_allergens": ["dairy"],
                "exclude_tags": [],
                "required_tags": ["fresh"],
            },
            {
                "id": "guest_ece",
                "name": "Ece",
                "vec": [0.25, 0.20, 0.88, 0.92, 0.18, 0.78],
                "disagreement_utility": "0.05",
                "exclude_allergens": ["hazelnuts"],
                "exclude_tags": [],
                "required_tags": ["fresh"],
            },
        ],
        "catalog": [
            {
                "id": "yuzu_cold_brew",
                "name": "Yuzu Bergamot Cold Brew",
                "vec": [0.90, 0.65, 0.20, 0.55, 0.30, 0.25],
                "price_usd": "3.80",
                "allergens": [],
                "may_contain": [],
                "tags": ["fresh", "vegan"],
            },
            {
                "id": "cardamom_fig_tart",
                "name": "Cardamom Roasted Fig Tart",
                "vec": [0.30, 0.35, 0.82, 0.78, 0.68, 0.60],
                "price_usd": "4.40",
                "allergens": [],
                "may_contain": [],
                "tags": ["fresh", "vegan"],
            },
            {
                "id": "kombu_citrus_sip",
                "name": "Roasted Kombu Mandarin Infusion",
                "vec": [0.55, 0.50, 0.40, 0.65, 0.45, 0.90],
                "price_usd": "3.60",
                "allergens": [],
                "may_contain": [],
                "tags": ["fresh", "vegan"],
            },
            {
                "id": "praline_milk_bar",
                "name": "Hazelnut Milk Praline Bar",
                "vec": [0.50, 0.50, 0.90, 0.50, 0.50, 0.50],
                "price_usd": "4.10",
                "allergens": ["hazelnuts", "whey"],
                "may_contain": ["arachis_oil"],
                "tags": ["fresh"],
            },
            {
                "id": "spiced_rum_glaze",
                "name": "Spiced Rum Citrus Glaze",
                "vec": [0.80, 0.70, 0.40, 0.40, 0.85, 0.40],
                "price_usd": "3.90",
                "allergens": [],
                "may_contain": [],
                "tags": ["fresh", "alcohol"],
            },
        ],
        "max_total_budget_usd": "12.00",
        "min_items": 2,
        "max_items": 3,
        "diversity_lambda": "0.35",
    }


def _to_nonneg_usd_decimal(value: Any, label: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} must be a non-negative finite USD decimal")
    if isinstance(value, str):
        _reject_forbidden_text(value, label)
        stripped = value.strip()
        if not stripped or len(stripped) > MAX_RATIONAL_STR_LEN:
            raise ValueError(f"{label} must be a non-empty bounded decimal string")
        try:
            dec = Decimal(stripped)
        except InvalidOperation as exc:
            raise ValueError(f"{label} is not a valid decimal number") from exc
    elif isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        if value.bit_length() > MAX_RATIONAL_BIT_LENGTH:
            raise ValueError(f"{label} exceeds maximum supported USD bound")
        dec = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{label} must be finite")
        dec = Decimal(str(value))
    else:
        raise ValueError(f"{label} has unsupported price type {type(value).__name__}")

    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{label} must be non-negative and finite")
    if dec > MAX_PRICE_USD_DECIMAL:
        raise ValueError(f"{label} exceeds maximum supported USD bound")
    if dec != Decimal("0") and dec.adjusted() < MIN_DECIMAL_EXPONENT:
        raise ValueError(f"{label} exponent below minimum supported precision")
    if not math.isfinite(float(dec)):
        raise ValueError(f"{label} overflows finite float")
    return dec


def _validate_bounded_decimal_for_fraction(dec: Decimal, label: str) -> Fraction:
    if not dec.is_finite():
        raise ValueError(f"{label} must be finite")
    exp = dec.as_tuple().exponent
    if not isinstance(exp, int):
        raise ValueError(f"{label} must be finite")
    if abs(exp) > MAX_ABS_RATIONAL_EXPONENT or (
        dec != Decimal("0") and abs(dec.adjusted()) > MAX_ABS_RATIONAL_EXPONENT
    ):
        raise ValueError(f"{label} decimal exponent exceeds safe rational bound")
    return Fraction(dec)


def _to_exact_fraction(value: Any, label: str) -> Fraction:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} must be a finite numeric or rational value")
    if isinstance(value, Fraction):
        frac = value
    elif isinstance(value, int):
        if value.bit_length() > MAX_RATIONAL_BIT_LENGTH:
            raise ValueError(f"{label} exceeds rational magnitude bound")
        frac = Fraction(value, 1)
    elif isinstance(value, Decimal):
        frac = _validate_bounded_decimal_for_fraction(value, label)
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{label} must be finite")
        frac = _validate_bounded_decimal_for_fraction(Decimal(str(value)), label)
    elif isinstance(value, str):
        _reject_forbidden_text(value, label)
        s = value.strip()
        if not s or len(s) > MAX_RATIONAL_STR_LEN:
            raise ValueError(f"{label} must be a non-empty bounded rational string")
        if "/" in s:
            parts = s.split("/")
            if len(parts) != 2:
                raise ValueError(f"{label} is not a valid rational value")
            try:
                num_i = int(parts[0].strip())
                den_i = int(parts[1].strip())
            except ValueError as exc:
                raise ValueError(f"{label} is not a valid rational value") from exc
            if den_i == 0:
                raise ValueError(f"{label} is not a valid rational value")
            if (
                num_i.bit_length() > MAX_RATIONAL_BIT_LENGTH
                or den_i.bit_length() > MAX_RATIONAL_BIT_LENGTH
            ):
                raise ValueError(f"{label} exceeds rational component bit-length bound")
            frac = Fraction(num_i, den_i)
        else:
            try:
                dec = Decimal(s)
            except InvalidOperation as exc:
                raise ValueError(f"{label} is not a valid rational value") from exc
            frac = _validate_bounded_decimal_for_fraction(dec, label)
    else:
        raise ValueError(f"{label} has unsupported rational type {type(value).__name__}")

    if (
        frac.numerator.bit_length() > MAX_RATIONAL_BIT_LENGTH
        or frac.denominator.bit_length() > MAX_RATIONAL_BIT_LENGTH
    ):
        raise ValueError(f"{label} exceeds rational component bit-length bound")
    if abs(frac) > MAX_ABS_RATIONAL_BOUND:
        raise ValueError(f"{label} exceeds rational magnitude bound")
    return frac


def _validate_string_list_strict(
    raw: Any,
    label: str,
    *,
    canonicalize_as_allergens: bool = False,
) -> set[str]:
    if raw is None:
        return set()
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple, set, frozenset)):
        raise ValueError(f"{label} must be a sequence of non-empty strings")
    out: set[str] = set()
    for idx, elem in enumerate(raw):
        if not isinstance(elem, str):
            raise ValueError(f"{label}[{idx}] must be a string")
        _reject_forbidden_text(elem, f"{label}[{idx}]")
        visible = _strip_invisible_and_nfkc(elem).strip(" \t\r\n.,;:!?()[]{}\"'`")
        if not visible:
            raise ValueError(f"{label}[{idx}] must contain visible characters")
        if canonicalize_as_allergens:
            out |= _normalize_allergen_set([elem])
        else:
            out |= _normalize_token_set([elem])
    return out


def compute_exact_nash_product(
    guest_utilities: Sequence[Fraction],
    disagreement_baselines: Sequence[Fraction],
) -> tuple[Fraction, int, tuple[Fraction, ...]]:
    if len(guest_utilities) != len(disagreement_baselines) or len(guest_utilities) == 0:
        raise ValueError("guest_utilities and disagreement_baselines must have matching positive length")
    surpluses: list[Fraction] = []
    prod_frac = Fraction(1, 1)
    prod_scaled_int = 1
    scale_frac = Fraction(UTILITY_SCALE, 1)
    for u_g, d_g in zip(guest_utilities, disagreement_baselines):
        net = u_g - d_g
        if net > 0:
            surpluses.append(net)
            prod_frac *= net
            scaled_term = net * scale_frac
            prod_scaled_int *= scaled_term.numerator // scaled_term.denominator
        else:
            surpluses.append(Fraction(0, 1))
            prod_frac = Fraction(0, 1)
            prod_scaled_int = 0
    return prod_frac, prod_scaled_int, tuple(surpluses)


def compare_rawlsian_leximin(
    net_utilities_a: Sequence[Fraction],
    net_utilities_b: Sequence[Fraction],
) -> int:
    sa = tuple(sorted(net_utilities_a))
    sb = tuple(sorted(net_utilities_b))
    if sa > sb:
        return 1
    if sa < sb:
        return -1
    return 0


def _fraction_to_str(val: Fraction) -> str:
    if val.denominator == 1:
        return str(val.numerator)
    return f"{val.numerator}/{val.denominator}"


def _evaluate_menu_slate(
    combo: Sequence[dict[str, Any]],
    guests: Sequence[dict[str, Any]],
    lam_frac: Fraction,
    dispersion_tau: float,
    min_damped_vs2: float | None = None,
) -> dict[str, Any]:
    if not combo:
        raise ValueError("combo must be non-empty")
    cost_dec = sum((item["price_dec"] for item in combo), Decimal("0"))
    guest_u: list[Fraction] = []
    guest_d: list[Fraction] = []
    guest_net: list[Fraction] = []
    guest_norm_net: list[Fraction] = []
    for g_idx, g in enumerate(guests):
        u_val = sum((item["guest_aff_frac"][g_idx] for item in combo), Fraction(0, 1))
        d_val = g["d_frac"]
        net_val = u_val - d_val
        guest_u.append(u_val)
        guest_d.append(d_val)
        guest_net.append(net_val)
        guest_norm_net.append(net_val / g["scale_frac"])

    nash_raw_frac, nash_scaled_int, surpluses = compute_exact_nash_product(guest_u, guest_d)
    div_metrics = centered_vendi_score_order2(
        [item["vec"] for item in combo],
        dispersion_tau=dispersion_tau,
    )
    meets_min_vs2 = (min_damped_vs2 is None) or (div_metrics["damped_vs2"] >= min_damped_vs2)
    damped_vs2_frac = Fraction(int(round(div_metrics["damped_vs2"] * UTILITY_SCALE)), UTILITY_SCALE)
    if len(combo) == 2:
        pair_disp = min(1.0, div_metrics["median_pairwise_unit_distance"] / _SQRT2_FLOAT)
        eff_div_gain_frac = Fraction(int(round(pair_disp * UTILITY_SCALE)), UTILITY_SCALE)
    else:
        eff_div_gain_frac = damped_vs2_frac - Fraction(1, 1)
    vendi_bonus_frac = lam_frac * eff_div_gain_frac
    vendi_multiplier_frac = Fraction(1, 1) + vendi_bonus_frac
    nash_vendi_obj_frac = nash_raw_frac * vendi_multiplier_frac
    leximin_sorted = tuple(sorted(guest_norm_net))
    sum_net_frac = sum(guest_norm_net, Fraction(0, 1))
    sum_raw_u_frac = sum(guest_u, Fraction(0, 1))
    sorted_ids = tuple(sorted(item["id"] for item in combo))

    return {
        "combo": list(combo),
        "sorted_ids": sorted_ids,
        "cost_dec": cost_dec,
        "guest_utilities_frac": tuple(guest_u),
        "guest_net_utilities_frac": tuple(guest_net),
        "guest_surpluses_frac": surpluses,
        "nash_raw_frac": nash_raw_frac,
        "nash_scaled_int": nash_scaled_int,
        "damped_vs2_frac": damped_vs2_frac,
        "meets_min_vs2": meets_min_vs2,
        "eff_div_gain_frac": eff_div_gain_frac,
        "vendi_bonus_frac": vendi_bonus_frac,
        "vendi_multiplier_frac": vendi_multiplier_frac,
        "nash_vendi_obj_frac": nash_vendi_obj_frac,
        "has_positive_nash": nash_vendi_obj_frac > 0,
        "leximin_sorted": leximin_sorted,
        "sum_net_frac": sum_net_frac,
        "sum_raw_u_frac": sum_raw_u_frac,
        "div_metrics": div_metrics,
    }


def _is_better_slate(cand: dict[str, Any], incumbent: dict[str, Any] | None) -> bool:
    if incumbent is None:
        return True
    if cand["meets_min_vs2"] != incumbent["meets_min_vs2"]:
        return bool(cand["meets_min_vs2"])
    if cand["has_positive_nash"] != incumbent["has_positive_nash"]:
        return bool(cand["has_positive_nash"])

    if cand["has_positive_nash"]:
        if cand["nash_vendi_obj_frac"] != incumbent["nash_vendi_obj_frac"]:
            return cand["nash_vendi_obj_frac"] > incumbent["nash_vendi_obj_frac"]
        if cand["leximin_sorted"] != incumbent["leximin_sorted"]:
            return cand["leximin_sorted"] > incumbent["leximin_sorted"]
        if cand["sum_net_frac"] != incumbent["sum_net_frac"]:
            return cand["sum_net_frac"] > incumbent["sum_net_frac"]
    else:
        if cand["leximin_sorted"] != incumbent["leximin_sorted"]:
            return cand["leximin_sorted"] > incumbent["leximin_sorted"]
        if cand["eff_div_gain_frac"] != incumbent["eff_div_gain_frac"]:
            return cand["eff_div_gain_frac"] > incumbent["eff_div_gain_frac"]
        if cand["sum_net_frac"] != incumbent["sum_net_frac"]:
            return cand["sum_net_frac"] > incumbent["sum_net_frac"]

    if cand["cost_dec"] != incumbent["cost_dec"]:
        return cand["cost_dec"] < incumbent["cost_dec"]
    return cand["sorted_ids"] < incumbent["sorted_ids"]


def _is_better_utilitarian(cand: dict[str, Any], incumbent: dict[str, Any] | None) -> bool:
    if incumbent is None:
        return True
    if cand["sum_raw_u_frac"] != incumbent["sum_raw_u_frac"]:
        return cand["sum_raw_u_frac"] > incumbent["sum_raw_u_frac"]
    if cand["eff_div_gain_frac"] != incumbent["eff_div_gain_frac"]:
        return cand["eff_div_gain_frac"] > incumbent["eff_div_gain_frac"]
    if cand["cost_dec"] != incumbent["cost_dec"]:
        return cand["cost_dec"] < incumbent["cost_dec"]
    return cand["sorted_ids"] < incumbent["sorted_ids"]


def _run_greedy_pass(
    eligible: Sequence[dict[str, Any]],
    guests: Sequence[dict[str, Any]],
    max_budget_dec: Decimal,
    min_items: int,
    max_items: int,
    lam_frac: Fraction,
    dispersion_tau: float,
    *,
    density_mode: bool,
    min_damped_vs2: float | None = None,
    initial_seed: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    selected: list[dict[str, Any]] = list(initial_seed) if initial_seed is not None else []
    selected_idx = {c["_idx"] for c in selected}
    spent = sum((c["price_dec"] for c in selected), Decimal("0"))
    if spent > max_budget_dec or len(selected) > max_items:
        return None

    remaining = [c for c in eligible if c["_idx"] not in selected_idx]
    best_valid: dict[str, Any] | None = None
    cur_eval: dict[str, Any] | None = None
    if selected:
        cur_eval = _evaluate_menu_slate(selected, guests, lam_frac, dispersion_tau, min_damped_vs2)
        if len(selected) >= min_items:
            best_valid = cur_eval

    cost_floor = Fraction(1, 100)
    while remaining and len(selected) < max_items:
        feasible = [c for c in remaining if spent + c["price_dec"] <= max_budget_dec]
        if not feasible:
            break

        best_step_eval: dict[str, Any] | None = None
        best_step_cand: dict[str, Any] | None = None
        best_density_score: Fraction | None = None

        for cand in feasible:
            trial = selected + [cand]
            trial_eval = _evaluate_menu_slate(trial, guests, lam_frac, dispersion_tau, min_damped_vs2)

            if density_mode and trial_eval["has_positive_nash"]:
                prev_obj = (
                    cur_eval["nash_vendi_obj_frac"]
                    if (cur_eval and cur_eval["has_positive_nash"])
                    else Fraction(0, 1)
                )
                gain = trial_eval["nash_vendi_obj_frac"] - prev_obj
                price_frac = Fraction(cand["price_dec"])
                denom = price_frac if price_frac >= cost_floor else cost_floor
                dens = gain / denom
                if best_step_eval is None:
                    best_step_eval = trial_eval
                    best_step_cand = cand
                    best_density_score = dens
                elif trial_eval["meets_min_vs2"] != best_step_eval["meets_min_vs2"]:
                    if trial_eval["meets_min_vs2"]:
                        best_step_eval = trial_eval
                        best_step_cand = cand
                        best_density_score = dens
                elif best_density_score is not None and dens != best_density_score:
                    if dens > best_density_score:
                        best_step_eval = trial_eval
                        best_step_cand = cand
                        best_density_score = dens
                elif _is_better_slate(trial_eval, best_step_eval):
                    best_step_eval = trial_eval
                    best_step_cand = cand
                    best_density_score = dens
            else:
                if _is_better_slate(trial_eval, best_step_eval):
                    best_step_eval = trial_eval
                    best_step_cand = cand

        if best_step_cand is None or best_step_eval is None:
            break

        if (
            len(selected) >= min_items
            and best_valid is not None
            and not _is_better_slate(best_step_eval, best_valid)
        ):
            if not density_mode:
                break

        selected.append(best_step_cand)
        spent += best_step_cand["price_dec"]
        cur_eval = best_step_eval
        remaining = [c for c in remaining if c["_idx"] != best_step_cand["_idx"]]

        if len(selected) >= min_items and _is_better_slate(cur_eval, best_valid):
            best_valid = cur_eval

    return best_valid


def _polish_local_search(
    start_eval: dict[str, Any],
    eligible: Sequence[dict[str, Any]],
    guests: Sequence[dict[str, Any]],
    max_budget_dec: Decimal,
    min_items: int,
    max_items: int,
    lam_frac: Fraction,
    dispersion_tau: float,
    min_damped_vs2: float | None = None,
) -> tuple[dict[str, Any], int]:
    cur = start_eval
    improvements = 0
    for _ in range(32):
        cur_combo = cur["combo"]
        cur_indices = {c["_idx"] for c in cur_combo}
        cur_cost = cur["cost_dec"]
        best_neighbor = cur

        for pos in range(len(cur_combo)):
            removed = cur_combo[pos]
            base_cost = cur_cost - removed["price_dec"]
            for cand in eligible:
                if cand["_idx"] in cur_indices:
                    continue
                if base_cost + cand["price_dec"] > max_budget_dec:
                    continue
                trial = cur_combo[:pos] + [cand] + cur_combo[pos + 1 :]
                ev = _evaluate_menu_slate(trial, guests, lam_frac, dispersion_tau, min_damped_vs2)
                if _is_better_slate(ev, best_neighbor):
                    best_neighbor = ev

        if len(cur_combo) < max_items:
            for cand in eligible:
                if cand["_idx"] in cur_indices:
                    continue
                if cur_cost + cand["price_dec"] > max_budget_dec:
                    continue
                trial = cur_combo + [cand]
                ev = _evaluate_menu_slate(trial, guests, lam_frac, dispersion_tau, min_damped_vs2)
                if _is_better_slate(ev, best_neighbor):
                    best_neighbor = ev

        if len(cur_combo) > min_items:
            for pos in range(len(cur_combo)):
                trial = cur_combo[:pos] + cur_combo[pos + 1 :]
                ev = _evaluate_menu_slate(trial, guests, lam_frac, dispersion_tau, min_damped_vs2)
                if _is_better_slate(ev, best_neighbor):
                    best_neighbor = ev

        if best_neighbor is cur:
            break
        cur = best_neighbor
        improvements += 1

    return cur, improvements


def optimize_group_nash_menu(
    guests: Sequence[Mapping[str, Any]],
    catalog: Sequence[Mapping[str, Any]],
    max_total_budget_usd: float | int | str | Decimal,
    *,
    min_items: int = 1,
    max_items: int = 3,
    diversity_lambda: float | int | str | Decimal | Fraction = Fraction(35, 100),
    affinity_mode: str = "cosine",
    exclude_allergens: Sequence[str] | None = None,
    exclude_tags: Sequence[str] | None = None,
    required_tags: Sequence[str] | None = None,
    strict_allergens: bool = True,
    max_item_price_usd: float | int | str | Decimal | None = None,
    dispersion_tau: float = DEFAULT_DISPERSION_TAU,
    min_damped_vs2: float | None = None,
    exact_audit_max_pool: int = DEFAULT_EXACT_AUDIT_MAX_POOL,
    include_receipt: bool = True,
    schema_version: str = SCHEMA_VERSION,
    tool_version: str = TOOL_VERSION,
) -> dict[str, Any]:
    """Optimize a group menu/tasting bundle under EU-14 union veto, Decimal USD cap, and Nash+Vendi."""
    if not isinstance(guests, (list, tuple)):
        raise ValueError("guests must be a list or tuple of guest dicts")
    if len(guests) < MIN_GUESTS or len(guests) > MAX_GUESTS:
        raise ValueError(f"guests count must be in [{MIN_GUESTS}, {MAX_GUESTS}], got {len(guests)}")
    if not isinstance(catalog, (list, tuple)) or len(catalog) == 0:
        raise ValueError("catalog must be a non-empty list or tuple of item dicts")
    if isinstance(min_items, bool) or not isinstance(min_items, int) or min_items < 1:
        raise ValueError("min_items must be a positive integer")
    if isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < min_items:
        raise ValueError("max_items must be an integer >= min_items")
    if not isinstance(strict_allergens, bool):
        raise ValueError("strict_allergens must be a bool")
    if not isinstance(include_receipt, bool):
        raise ValueError("include_receipt must be a bool")
    if (
        isinstance(exact_audit_max_pool, bool)
        or not isinstance(exact_audit_max_pool, int)
        or exact_audit_max_pool < 0
        or exact_audit_max_pool > MAX_GROUP_EXACT_AUDIT_POOL
    ):
        raise ValueError(f"exact_audit_max_pool must be an integer in [0, {MAX_GROUP_EXACT_AUDIT_POOL}]")

    if not isinstance(affinity_mode, str) or affinity_mode not in ("cosine", "dot"):
        raise ValueError("affinity_mode must be 'cosine' or 'dot'")
    _validate_clean_identifier(schema_version, "schema_version")
    _validate_clean_identifier(tool_version, "tool_version")

    max_budget_dec = _to_nonneg_usd_decimal(max_total_budget_usd, "max_total_budget_usd")
    max_item_dec: Decimal | None = None
    if max_item_price_usd is not None:
        max_item_dec = _to_nonneg_usd_decimal(max_item_price_usd, "max_item_price_usd")

    lam_frac = _to_exact_fraction(diversity_lambda, "diversity_lambda")
    if lam_frac < 0 or lam_frac > 1:
        raise ValueError("diversity_lambda must be in [0, 1]")

    tau_val = _to_finite_float(dispersion_tau, "dispersion_tau")
    if tau_val < 0.0:
        raise ValueError("dispersion_tau must be non-negative")
    if min_damped_vs2 is not None:
        min_damped_vs2 = _to_finite_float(min_damped_vs2, "min_damped_vs2")
        if min_damped_vs2 < 0.0:
            raise ValueError("min_damped_vs2 must be non-negative")

    union_excl_allergens = _validate_string_list_strict(
        exclude_allergens, "exclude_allergens", canonicalize_as_allergens=True
    )
    union_excl_tags = _validate_string_list_strict(exclude_tags, "exclude_tags")
    union_req_tags = _validate_string_list_strict(required_tags, "required_tags")

    parsed_guests: list[dict[str, Any]] = []
    seen_guest_ids: set[str] = set()
    expected_dim: int | None = None

    for g_idx, raw_g in enumerate(guests):
        if not isinstance(raw_g, Mapping):
            raise ValueError(f"guests[{g_idx}] must be an object")
        g_id = _validate_clean_identifier(raw_g.get("id"), f"guests[{g_idx}].id")
        if g_id in seen_guest_ids:
            raise ValueError(f"DUPLICATE_GUEST_ID:{g_id}")
        seen_guest_ids.add(g_id)
        raw_g_name = raw_g.get("name")
        g_name = g_id if raw_g_name is None else _validate_clean_identifier(raw_g_name, f"guests[{g_idx}].name")

        raw_vec = raw_g.get("vec")
        g_vec = _validate_vector(raw_vec, expected_dim=expected_dim, label=f"guests[{g_idx}].vec")
        _, g_norm = _unit_normalize_safe(g_vec)
        if g_norm <= 0.0:
            raise ValueError(f"ZERO_NORM_GUEST_VECTOR:{g_id}")
        if expected_dim is None:
            expected_dim = len(g_vec)
        if affinity_mode == "dot":
            g_vec_frac = tuple(_to_exact_fraction(x, f"guests[{g_idx}].vec") for x in raw_vec)  # type: ignore[union-attr]
        else:
            g_vec_frac = ()

        d_raw = raw_g.get("disagreement_utility", 0)
        d_frac = _to_exact_fraction(d_raw, f"guests[{g_idx}].disagreement_utility")

        scale_raw = raw_g.get("utility_scale", 1)
        scale_frac = _to_exact_fraction(scale_raw, f"guests[{g_idx}].utility_scale")
        if scale_frac <= 0:
            raise ValueError(f"guests[{g_idx}].utility_scale must be strictly positive")

        g_allergens = _validate_string_list_strict(
            raw_g.get("exclude_allergens"),
            f"guests[{g_idx}].exclude_allergens",
            canonicalize_as_allergens=True,
        )
        g_excl_tags = _validate_string_list_strict(
            raw_g.get("exclude_tags"),
            f"guests[{g_idx}].exclude_tags",
        )
        if "forbidden_tags" in raw_g and raw_g.get("forbidden_tags") is not None:
            g_excl_tags |= _validate_string_list_strict(
                raw_g.get("forbidden_tags"),
                f"guests[{g_idx}].forbidden_tags",
            )
        g_req_tags = _validate_string_list_strict(
            raw_g.get("required_tags"),
            f"guests[{g_idx}].required_tags",
        )

        union_excl_allergens |= g_allergens
        union_excl_tags |= g_excl_tags
        union_req_tags |= g_req_tags

        parsed_guests.append(
            {
                "id": g_id,
                "name": g_name,
                "vec": g_vec,
                "vec_frac": g_vec_frac,
                "d_frac": d_frac,
                "scale_frac": scale_frac,
                "exclude_allergens": sorted(g_allergens),
                "exclude_tags": sorted(g_excl_tags),
                "required_tags": sorted(g_req_tags),
            }
        )

    eligible: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []
    seen_item_ids: set[str] = set()

    for idx, item in enumerate(catalog):
        if not isinstance(item, Mapping):
            raise ValueError(f"catalog[{idx}] must be an object")
        if "id" not in item or "name" not in item or "vec" not in item:
            raise ValueError(f"catalog[{idx}] missing required keys 'id', 'name', or 'vec'")
        item_id = _validate_clean_identifier(item.get("id"), f"catalog[{idx}].id")
        item_name = _validate_clean_identifier(item.get("name"), f"catalog[{idx}].name")
        if item_id in seen_item_ids:
            raise ValueError(f"DUPLICATE_CATALOG_ITEM_ID:{item_id}")
        seen_item_ids.add(item_id)

        if "currency" in item and item["currency"] is not None:
            cur_tok = _validate_clean_identifier(item["currency"], f"catalog[{idx}].currency")
            if cur_tok != "USD":
                raise ValueError(f"UNSUPPORTED_CURRENCY:{cur_tok}")

        if "price_usd" not in item or item["price_usd"] is None:
            raise ValueError(f"MISSING_PRICE_USD:{item_id}")
        price_dec = _to_nonneg_usd_decimal(item["price_usd"], f"catalog[{idx}].price_usd")

        raw_item_vec = item["vec"]
        vec = _validate_vector(raw_item_vec, expected_dim=expected_dim, label=f"catalog[{idx}].vec")
        _, item_norm = _unit_normalize_safe(vec)
        if item_norm <= 0.0:
            raise ValueError(f"ZERO_NORM_ITEM_VECTOR:{item_id}")
        if affinity_mode == "dot":
            vec_frac = tuple(_to_exact_fraction(x, f"catalog[{idx}].vec") for x in raw_item_vec)
        else:
            vec_frac = ()

        reasons: list[str] = []
        if max_item_dec is not None and price_dec > max_item_dec:
            reasons.append("OVER_MAX_ITEM_PRICE_USD")
        if price_dec > max_budget_dec:
            reasons.append("EXCEEDS_TOTAL_BUDGET_USD")

        raw_allergens = item.get("allergens")
        allergens_ok, allergens_err = _validate_allergen_field_schema(raw_allergens, "allergens")
        if not allergens_ok and allergens_err is not None:
            reasons.append(allergens_err)
            direct_set: set[str] = set()
        elif isinstance(raw_allergens, list):
            for a_idx, a_tok in enumerate(raw_allergens):
                _reject_forbidden_text(a_tok, f"catalog[{idx}].allergens[{a_idx}]")
            direct_set = _normalize_allergen_set(raw_allergens)
            for hit in sorted(direct_set & union_excl_allergens):
                reasons.append(f"ALLERGEN_DIRECT:{hit}")
        elif strict_allergens and raw_allergens is None:
            reasons.append("ALLERGEN_UNDECLARED")
            direct_set = set()
        else:
            direct_set = set()

        raw_trace = item.get("may_contain")
        trace_ok, trace_err = _validate_allergen_field_schema(raw_trace, "may_contain")
        if not trace_ok and trace_err is not None:
            reasons.append(trace_err)
            trace_set: set[str] = set()
        elif isinstance(raw_trace, list):
            for t_idx, t_tok in enumerate(raw_trace):
                _reject_forbidden_text(t_tok, f"catalog[{idx}].may_contain[{t_idx}]")
            trace_set = _normalize_allergen_set(raw_trace)
            for hit in sorted(trace_set & union_excl_allergens):
                reasons.append(f"ALLERGEN_TRACE:{hit}")
        else:
            trace_set = set()

        raw_tags = item.get("tags")
        if raw_tags is not None:
            if not isinstance(raw_tags, list) or not all(isinstance(t, str) for t in raw_tags):
                reasons.append("TAGS_MALFORMED")
                item_tags: set[str] = set()
            else:
                tag_bad = False
                for tg_idx, tg_tok in enumerate(raw_tags):
                    _reject_forbidden_text(tg_tok, f"catalog[{idx}].tags[{tg_idx}]")
                    vis_tg = _strip_invisible_and_nfkc(tg_tok).strip(" \t\r\n.,;:!?()[]{}\"'`")
                    if not vis_tg:
                        tag_bad = True
                if tag_bad:
                    reasons.append("TAGS_MALFORMED")
                    item_tags = set()
                else:
                    item_tags = _normalize_token_set(raw_tags)
        else:
            item_tags = set()

        for f_tag in sorted(item_tags & union_excl_tags):
            reasons.append(f"FORBIDDEN_TAG:{f_tag}")
        for r_tag in sorted(union_req_tags - item_tags):
            reasons.append(f"MISSING_REQUIRED_TAG:{r_tag}")

        if reasons:
            filtered_out.append({"id": item_id, "name": item_name, "reasons": reasons})
            continue

        guest_aff_frac: list[Fraction] = []
        for g in parsed_guests:
            if affinity_mode == "cosine":
                cos_val = cosine_sim(g["vec"], vec)
                base_frac = Fraction(int(round(cos_val * UTILITY_SCALE)), UTILITY_SCALE)
            else:
                base_frac = sum((gx * vx for gx, vx in zip(g["vec_frac"], vec_frac)), Fraction(0, 1))
            guest_aff_frac.append(base_frac * g["scale_frac"])

        eligible.append(
            {
                "_idx": idx,
                "id": item_id,
                "name": item_name,
                "vec": vec,
                "price_dec": price_dec,
                "guest_aff_frac": tuple(guest_aff_frac),
                "direct_allergens": direct_set,
                "trace_allergens": trace_set,
                "tags": item_tags,
            }
        )

    filtered_out.sort(key=lambda x: (x["id"], x["name"]))

    best_eval: dict[str, Any] | None = None
    winning_strategy = "none"
    local_swaps = 0

    if len(eligible) >= min_items:
        unit_eval = _run_greedy_pass(
            eligible, parsed_guests, max_budget_dec, min_items, max_items,
            lam_frac, tau_val, density_mode=False, min_damped_vs2=min_damped_vs2,
        )
        dens_eval = _run_greedy_pass(
            eligible, parsed_guests, max_budget_dec, min_items, max_items,
            lam_frac, tau_val, density_mode=True, min_damped_vs2=min_damped_vs2,
        )

        candidates_with_names: list[tuple[str, dict[str, Any]]] = []
        if unit_eval is not None:
            candidates_with_names.append(("unit_gain_greedy", unit_eval))
        if dens_eval is not None:
            candidates_with_names.append(("cost_density_greedy", dens_eval))

        cheapest_seed = sorted(eligible, key=lambda c: (c["price_dec"], c["id"]))[:min_items]
        if sum((c["price_dec"] for c in cheapest_seed), Decimal("0")) <= max_budget_dec:
            cheap_eval = _run_greedy_pass(
                eligible, parsed_guests, max_budget_dec, min_items, max_items,
                lam_frac, tau_val, density_mode=False, min_damped_vs2=min_damped_vs2,
                initial_seed=cheapest_seed,
            )
            if cheap_eval is not None:
                candidates_with_names.append(("cheapest_feasible_seed", cheap_eval))

        if max_items >= 2 and len(eligible) <= 28:
            best_pair_seed: dict[str, Any] | None = None
            for c1, c2 in itertools.combinations(eligible, 2):
                if c1["price_dec"] + c2["price_dec"] > max_budget_dec:
                    continue
                seeded = _run_greedy_pass(
                    eligible, parsed_guests, max_budget_dec, min_items, max_items,
                    lam_frac, tau_val, density_mode=False, min_damped_vs2=min_damped_vs2,
                    initial_seed=[c1, c2],
                )
                if seeded is not None and _is_better_slate(seeded, best_pair_seed):
                    best_pair_seed = seeded
            if best_pair_seed is not None:
                candidates_with_names.append(("pair_seeded_greedy", best_pair_seed))

        for strat_name, cand_ev in candidates_with_names:
            polished, steps = _polish_local_search(
                cand_ev, eligible, parsed_guests, max_budget_dec, min_items, max_items,
                lam_frac, tau_val, min_damped_vs2=min_damped_vs2,
            )
            if _is_better_slate(polished, best_eval):
                best_eval = polished
                winning_strategy = strat_name if steps == 0 else f"{strat_name}+1swap"
                local_swaps = steps

    exact_audit: dict[str, Any] = {"computed": False}
    utilitarian_best: dict[str, Any] | None = None

    if len(eligible) >= min_items and len(eligible) <= exact_audit_max_pool and max_items <= MAX_EXACT_AUDIT_ITEMS:
        exact_best: dict[str, Any] | None = None
        feasible_combos_checked = 0
        upper_k = min(max_items, len(eligible))
        for k_size in range(min_items, upper_k + 1):
            for combo in itertools.combinations(eligible, k_size):
                c_cost = sum((c["price_dec"] for c in combo), Decimal("0"))
                if c_cost > max_budget_dec:
                    continue
                feasible_combos_checked += 1
                ev = _evaluate_menu_slate(combo, parsed_guests, lam_frac, tau_val, min_damped_vs2)
                if _is_better_slate(ev, exact_best):
                    exact_best = ev
                if _is_better_utilitarian(ev, utilitarian_best):
                    utilitarian_best = ev

        if exact_best is not None and best_eval is None:
            best_eval = exact_best
            winning_strategy = "exact_combinatorial_fallback"
            local_swaps = 0

        if exact_best is not None and best_eval is not None:
            exact_regime = "nash_bargaining" if exact_best["has_positive_nash"] else "rawlsian_leximin_fallback"
            matches_exact = (
                best_eval["meets_min_vs2"] == exact_best["meets_min_vs2"]
                and best_eval["has_positive_nash"] == exact_best["has_positive_nash"]
                and best_eval["nash_vendi_obj_frac"] == exact_best["nash_vendi_obj_frac"]
                and best_eval["leximin_sorted"] == exact_best["leximin_sorted"]
            )
            if exact_best["nash_vendi_obj_frac"] > 0:
                ratio_float = min(1.0, max(0.0, float(best_eval["nash_vendi_obj_frac"] / exact_best["nash_vendi_obj_frac"])))
            else:
                ratio_float = 1.0 if matches_exact else 0.0

            exact_audit = {
                "computed": True,
                "pool_size": len(eligible),
                "min_items": min_items,
                "max_items": max_items,
                "feasible_combinations_checked": feasible_combos_checked,
                "exact_regime": exact_regime,
                "greedy_bundle_ids": [c["id"] for c in best_eval["combo"]],
                "exact_bundle_ids": list(exact_best["sorted_ids"]),
                "exact_total_cost_usd": f"{exact_best['cost_dec']:.4f}",
                "greedy_objective": round(float(best_eval["nash_vendi_obj_frac"]), 8),
                "exact_objective": round(float(exact_best["nash_vendi_obj_frac"]), 8),
                "greedy_objective_rational": _fraction_to_str(best_eval["nash_vendi_obj_frac"]),
                "exact_objective_rational": _fraction_to_str(exact_best["nash_vendi_obj_frac"]),
                "greedy_to_exact_ratio": round(ratio_float, 6),
                "greedy_matches_exact": matches_exact,
            }

    if utilitarian_best is None and len(eligible) >= min_items:
        rem_u = list(eligible)
        sel_u: list[dict[str, Any]] = []
        spent_u = Decimal("0")
        while rem_u and len(sel_u) < max_items:
            feas_u = [c for c in rem_u if spent_u + c["price_dec"] <= max_budget_dec]
            if not feas_u:
                break
            nxt_u = max(feas_u, key=lambda c: (sum(c["guest_aff_frac"], Fraction(0, 1)), -c["price_dec"]))
            if len(sel_u) >= min_items and sum(nxt_u["guest_aff_frac"], Fraction(0, 1)) <= 0:
                break
            sel_u.append(nxt_u)
            spent_u += nxt_u["price_dec"]
            rem_u = [c for c in rem_u if c["_idx"] != nxt_u["_idx"]]
        if len(sel_u) >= min_items:
            utilitarian_best = _evaluate_menu_slate(sel_u, parsed_guests, lam_frac, tau_val, min_damped_vs2)

    selected_entries = best_eval["combo"] if best_eval is not None else []

    total_cost_dec = Decimal("0")
    allergen_leak_ids: list[str] = []
    tag_leak_ids: list[str] = []
    for entry in selected_entries:
        total_cost_dec += entry["price_dec"]
        if (entry["direct_allergens"] | entry["trace_allergens"]) & union_excl_allergens:
            allergen_leak_ids.append(entry["id"])
        if (entry["tags"] & union_excl_tags) or not union_req_tags.issubset(entry["tags"]):
            tag_leak_ids.append(entry["id"])

    if allergen_leak_ids:
        raise RuntimeError(f"POSTCONDITION_ALLERGEN_LEAK:{','.join(allergen_leak_ids)}")
    if tag_leak_ids:
        raise RuntimeError(f"POSTCONDITION_TAG_VIOLATION:{','.join(tag_leak_ids)}")
    if total_cost_dec > max_budget_dec:
        raise RuntimeError("POSTCONDITION_BUDGET_EXCEEDED")

    if best_eval is not None:
        regime = "nash_bargaining" if best_eval["has_positive_nash"] else "rawlsian_leximin_fallback"
        div_metrics = best_eval["div_metrics"]
        nash_raw_frac = best_eval["nash_raw_frac"]
        nash_scaled_int = best_eval["nash_scaled_int"]
        nash_vendi_frac = best_eval["nash_vendi_obj_frac"]
        leximin_sorted = best_eval["leximin_sorted"]
        guest_breakdown = [
            {
                "id": g["id"],
                "name": g["name"],
                "utility": round(float(best_eval["guest_utilities_frac"][i]), 6),
                "utility_rational": _fraction_to_str(best_eval["guest_utilities_frac"][i]),
                "disagreement_utility": round(float(g["d_frac"]), 6),
                "net_utility": round(float(best_eval["guest_net_utilities_frac"][i]), 6),
                "net_utility_rational": _fraction_to_str(best_eval["guest_net_utilities_frac"][i]),
                "nash_surplus": round(float(best_eval["guest_surpluses_frac"][i]), 6),
            }
            for i, g in enumerate(parsed_guests)
        ]
    else:
        regime = "infeasible"
        div_metrics = centered_vendi_score_order2([], dispersion_tau=tau_val)
        nash_raw_frac = Fraction(0, 1)
        nash_scaled_int = 0
        nash_vendi_frac = Fraction(0, 1)
        leximin_sorted = ()
        guest_breakdown = []

    menu_items = [
        {
            "id": entry["id"],
            "name": entry["name"],
            "price_usd": f"{entry['price_dec']:.4f}",
            "guest_affinities": {
                parsed_guests[g_i]["id"]: round(float(entry["guest_aff_frac"][g_i]), 6)
                for g_i in range(len(parsed_guests))
            },
        }
        for entry in selected_entries
    ]

    utilitarian_comparison: dict[str, Any] = {"computed": False}
    if best_eval is not None and utilitarian_best is not None:
        g_count = Fraction(len(parsed_guests), 1)
        nash_min_u = min(best_eval["guest_utilities_frac"])
        util_min_u = min(utilitarian_best["guest_utilities_frac"])
        nash_mean_u = best_eval["sum_raw_u_frac"] / g_count
        util_mean_u = utilitarian_best["sum_raw_u_frac"] / g_count
        utilitarian_comparison = {
            "computed": True,
            "arithmetic_mean_bundle_ids": list(utilitarian_best["sorted_ids"]),
            "nash_bundle_ids": list(best_eval["sorted_ids"]),
            "arithmetic_mean_avg_utility": round(float(util_mean_u), 6),
            "nash_avg_utility": round(float(nash_mean_u), 6),
            "arithmetic_mean_min_guest_utility": round(float(util_min_u), 6),
            "nash_min_guest_utility": round(float(nash_min_u), 6),
            "minority_gain_over_arithmetic_mean": round(float(nash_min_u - util_min_u), 6),
            "avoids_minority_crush": nash_min_u > util_min_u,
        }

    findings: list[dict[str, Any]] = []
    reason: str | None = None
    budget_respected = total_cost_dec <= max_budget_dec
    min_items_met = len(selected_entries) >= min_items
    max_items_respected = len(selected_entries) <= max_items
    budget_only_codes = {"EXCEEDS_TOTAL_BUDGET_USD", "OVER_MAX_ITEM_PRICE_USD"}
    safety_clean_count = len(eligible) + sum(
        1 for f in filtered_out if f["reasons"] and all(r in budget_only_codes for r in f["reasons"])
    )

    if safety_clean_count < min_items:
        ok = False
        reason = "NO_ELIGIBLE_GROUP_MENU"
        findings.append({"rule_id": RULE_ID_TT011, "code": reason})
    elif not selected_entries or not min_items_met:
        ok = False
        reason = "BUDGET_INFEASIBLE"
        findings.append({"rule_id": RULE_ID_TT011, "code": reason})
    elif min_damped_vs2 is not None and div_metrics["damped_vs2"] < min_damped_vs2:
        ok = False
        reason = "CLONE_MIRAGE_DISPERSION_COLLAPSE"
        findings.append(
            {
                "rule_id": RULE_ID_TT011,
                "code": reason,
                "observed_damped_vs2": div_metrics["damped_vs2"],
                "min_damped_vs2": round(min_damped_vs2, 6),
            }
        )
    else:
        ok = True

    result: dict[str, Any] = {
        "ok": ok,
        "rule_id": RULE_ID_TT011,
        "method_transfer_id": "IS-GUNDEM-08:MT-K9-DEC09-01",
        "regime": regime,
        "menu": menu_items,
        "guest_breakdown": guest_breakdown,
        "filtered_out": filtered_out,
        "nash_welfare": {
            "log_free": True,
            "scale_invariant": True,
            "affinity_mode": affinity_mode,
            "nash_product": round(float(nash_raw_frac), 8),
            "nash_product_rational": _fraction_to_str(nash_raw_frac),
            "nash_product_scaled_int": str(nash_scaled_int),
            "nash_vendi_objective": round(float(nash_vendi_frac), 8),
            "nash_vendi_objective_rational": _fraction_to_str(nash_vendi_frac),
            "leximin_net_profile": [round(float(x), 6) for x in leximin_sorted],
            "leximin_net_profile_rational": [_fraction_to_str(x) for x in leximin_sorted],
        },
        "diversity_metrics": div_metrics,
        "budget_proof": {
            "max_total_budget_usd": f"{max_budget_dec:.4f}",
            "total_cost_usd": f"{total_cost_dec:.4f}",
            "remaining_budget_usd": f"{(max_budget_dec - total_cost_dec):.4f}",
            "budget_respected": budget_respected,
            "min_items_met": min_items_met,
            "max_items_respected": max_items_respected,
            "currency": "USD",
        },
        "safety_proof": {
            "zero_allergen_leaks": len(allergen_leak_ids) == 0,
            "zero_tag_violations": len(tag_leak_ids) == 0,
            "union_excluded_allergens": sorted(union_excl_allergens),
            "eu14_recognized": sorted(union_excl_allergens & EU14_ALLERGENS),
            "union_excluded_tags": sorted(union_excl_tags),
            "union_required_tags": sorted(union_req_tags),
            "strict_allergens": strict_allergens,
        },
        "utilitarian_comparison": utilitarian_comparison,
        "exact_audit": exact_audit,
        "findings": findings,
        "summary": {
            "guest_count": len(parsed_guests),
            "catalog_count": len(catalog),
            "eligible_count": len(eligible),
            "filtered_count": len(filtered_out),
            "returned_count": len(menu_items),
            "winning_strategy": winning_strategy,
            "local_search_improvements": local_swaps,
            "diversity_lambda": round(float(lam_frac), 6),
            "total_cost_usd": f"{total_cost_dec:.4f}",
            "currency": "USD",
        },
    }
    if reason is not None:
        result["reason"] = reason

    canonical_body = rfc8785_jcs(
        {
            "schema_version": schema_version,
            "tool_version": tool_version,
            "rule_id": RULE_ID_TT011,
            "result": result,
        }
    )
    _reject_forbidden_text(canonical_body, "jcs_canonical_output")

    if include_receipt:
        sha256_hex = hashlib.sha256(canonical_body.encode("utf-8")).hexdigest()
        result["schema_version"] = schema_version
        result["receipt_id"] = f"TT011-{sha256_hex[:12].upper()}"
        result["receipt_sha256"] = sha256_hex

    return result


optimize_group_menu = optimize_group_nash_menu


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="tastetwin-group-nash-menu",
        description="TT011 Multi-Guest Allergen-Safe Nash Bargaining Menu Optimizer (USD-only)",
    )
    ap.add_argument("--input", type=pathlib.Path, default=None)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--max-budget-usd", type=str, default=None)
    ap.add_argument("--min-items", type=int, default=None)
    ap.add_argument("--max-items", type=int, default=None)
    ap.add_argument("--diversity-lambda", type=str, default=None)
    ap.add_argument("--affinity-mode", choices=["cosine", "dot"], default=None)
    ap.add_argument("--non-strict-allergens", action="store_true")
    ap.add_argument("--no-receipt", action="store_true")
    ap.add_argument("--anchor", type=pathlib.Path, default=None)

    args = ap.parse_args(list(argv) if argv is not None else None)
    try:
        if (args.input is not None) == bool(args.demo):
            raise ValueError("Provide exactly one of --input or --demo")
        payload = build_demo_group_menu_payload() if args.demo else load_group_menu_file_strict(args.input, anchor=args.anchor)
        if not isinstance(payload, dict) or "guests" not in payload or "catalog" not in payload:
            raise ValueError("Input JSON must be an object containing 'guests' and 'catalog'")
        budget_arg = args.max_budget_usd if args.max_budget_usd is not None else payload.get("max_total_budget_usd")
        if budget_arg is None:
            raise ValueError("max_total_budget_usd must be provided in JSON or via --max-budget-usd")
        raw_strict = payload.get("strict_allergens", True)
        if not isinstance(raw_strict, bool):
            raise ValueError("strict_allergens must be a bool")

        res = optimize_group_menu(
            payload["guests"],
            payload["catalog"],
            budget_arg,
            min_items=args.min_items if args.min_items is not None else payload.get("min_items", 1),
            max_items=args.max_items if args.max_items is not None else payload.get("max_items", 3),
            diversity_lambda=(
                args.diversity_lambda if args.diversity_lambda is not None else payload.get("diversity_lambda", "0.35")
            ),
            affinity_mode=(
                args.affinity_mode if args.affinity_mode is not None else payload.get("affinity_mode", "cosine")
            ),
            exclude_allergens=payload.get("exclude_allergens"),
            exclude_tags=payload.get("exclude_tags"),
            required_tags=payload.get("required_tags"),
            strict_allergens=(not args.non_strict_allergens) and raw_strict,
            max_item_price_usd=payload.get("max_item_price_usd"),
            dispersion_tau=payload.get("dispersion_tau", DEFAULT_DISPERSION_TAU),
            min_damped_vs2=payload.get("min_damped_vs2"),
            exact_audit_max_pool=payload.get("exact_audit_max_pool", DEFAULT_EXACT_AUDIT_MAX_POOL),
            include_receipt=not args.no_receipt,
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError, OSError) as exc:
        clean_err = "".join("<CP36>" if ord(ch) == FORBIDDEN_CURRENCY_CODEPOINT else ch for ch in str(exc))
        print(json.dumps({"ok": False, "error": clean_err}, ensure_ascii=False, allow_nan=False))
        return 1

    print(json.dumps(res, ensure_ascii=False, allow_nan=False))
    return 0 if res["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
