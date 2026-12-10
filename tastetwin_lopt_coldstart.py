"""TasteTwin MV3 L-Optimal Cold-Start Anchor Selector & TT010 Suboptimality Auditor (v0.9.3-hardened).

Promotes IS-BLG-FBC6017A / STRAT-70B0138735 closed-form L-optimal squared-resolvent
trace objective:
    Phi_L(S) = tr((X^T X) (X_S^T X_S + lambda * I_d)^{-2})
    RMS_iso(S) = sqrt((lambda^2 / (n * d)) * Phi_L(S))
directly into the public TasteTwin repository with zero external runtime dependencies:
- Self-contained EU Regulation 1169/2011 Annex II allergen canonicalization & RFC 8785
  Section 3.2.2.3 ECMAScript JCS SHA-256 receipts (TTLOPT-...).
- MASA-4 COI=0 Dec 09 hardenings (CE-LOPT-1..6):
  * CE-LOPT-1: Vector/feature magnitude dynamic-range bounds (1e-9 / 1e-50 to 1e50) with
    max_abs pre-scaled norm validation preventing float64 square overflow to inf/NaN.
  * CE-LOPT-2: Full finite, symmetric, non-negative-diagonal, PSD-trace validation on
    caller-supplied xtx matrices in evaluate_l_optimal_subset.
  * CE-LOPT-3: Strict Unicode Cc/Cf/Cs/Zl/Zp control, zero-width, BiDi override, and
    surrogate rejection on item IDs, names, and initial_ids (blocking Sybil clone IDs).
  * CE-LOPT-4: Fail-closed validation of exclude_allergens and required_tags rejecting
    non-sequence, non-string, and empty/invisible stub elements.
  * CE-LOPT-5: Sanitized _safe_err_token error formatting guaranteeing zero ASCII-0x24
    leakage across all ValueError exceptions.
  * CE-LOPT-6: Safe regularization bounds (1e-12 <= lam <= 1e12), non-zero feature matrix
    enforcement, and finite metric verification preventing 1e-300 NaN/inf TT010 bypass.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import unicodedata
from typing import Any, Mapping, Sequence

MAX_EXACT_AUDIT_LIMIT = 50_000
MIN_SAFE_LAM = 1e-12
MAX_SAFE_LAM = 1e12
MAX_SAFE_COORD_ABS = 1e50
MIN_VECTOR_NORM_SQ = 1e-18
_FORBIDDEN_CURRENCY_CP: int = 0x24
_FORBIDDEN_TEXT_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
_ALLERGEN_COMPOUND_SPLIT_RE = re.compile(r"[,;/()\[\]&+|]+")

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


def _is_forbidden_char(ch: str) -> bool:
    code = ord(ch)
    if code < 32 or code == 127 or (0xD800 <= code <= 0xDFFF):
        return True
    return unicodedata.category(ch) in _FORBIDDEN_TEXT_CATEGORIES


def _safe_err_token(val: Any, max_len: int = 80) -> str:
    raw = str(val)
    cleaned = "".join(
        ch for ch in raw if not _is_forbidden_char(ch) and ord(ch) != _FORBIDDEN_CURRENCY_CP
    )
    if len(cleaned) > max_len:
        return cleaned[:max_len] + "..."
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
            p
            for p in _ALLERGEN_COMPOUND_SPLIT_RE.split(cleaned)
            if p.strip(" \t\r\n.,;:!?\"'`")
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


def _format_rfc8785_es6_number(val: int | float) -> str:
    if isinstance(val, bool):
        raise ValueError("RFC8785_BOOL_NOT_NUMBER")
    if isinstance(val, int):
        if abs(val) > (1 << 53) - 1:
            raise ValueError("RFC8785_SAFE_INT_OVERFLOW")
        return str(val)
    if not isinstance(val, float) or not math.isfinite(val):
        raise ValueError("RFC8785_NON_FINITE")
    if val == 0.0:
        return "0"
    sign = "-" if val < 0.0 else ""
    text = repr(abs(val))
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


def rfc8785_jcs(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return _format_rfc8785_es6_number(val)
    if isinstance(val, str):
        for ch in val:
            cp = ord(ch)
            if 0xD800 <= cp <= 0xDFFF:
                raise ValueError("RFC8785_LONE_SURROGATE")
        return json.dumps(val, ensure_ascii=False, allow_nan=False)
    if isinstance(val, (list, tuple)):
        return "[" + ",".join(rfc8785_jcs(x) for x in val) + "]"
    if isinstance(val, Mapping):
        items: list[tuple[str, Any]] = []
        for k, v in val.items():
            if not isinstance(k, str):
                raise ValueError("RFC8785_KEY_MUST_BE_STR")
            for ch in k:
                if 0xD800 <= ord(ch) <= 0xDFFF:
                    raise ValueError("RFC8785_LONE_SURROGATE_KEY")
            items.append((k, v))
        items.sort(key=lambda kv: kv[0].encode("utf-16-be"))
        return "{" + ",".join(
            f"{json.dumps(k, ensure_ascii=False)}:{rfc8785_jcs(v)}" for k, v in items
        ) + "}"
    raise ValueError(f"UNSUPPORTED_JCS_TYPE:{type(val).__name__}")


def _require_finite_float(val: Any, field: str) -> float:
    safe_field = _safe_err_token(field)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"INVALID_NUMERIC_FIELD:{safe_field}")
    try:
        f = float(val)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"NON_FINITE_NUMERIC_FIELD:{safe_field}") from exc
    if not math.isfinite(f):
        raise ValueError(f"NON_FINITE_NUMERIC_FIELD:{safe_field}")
    return f


def _validate_safe_lam(lam: Any) -> float:
    lam_f = _require_finite_float(lam, "lam")
    if lam_f <= 0.0:
        raise ValueError("LAM_MUST_BE_POSITIVE")
    if lam_f < MIN_SAFE_LAM or lam_f > MAX_SAFE_LAM:
        raise ValueError("LAM_OUT_OF_SAFE_RANGE")
    return lam_f


def _validate_flavor_vec(vec: Any, item_id: str) -> tuple[float, ...]:
    safe_id = _safe_err_token(item_id)
    if not isinstance(vec, Sequence) or isinstance(vec, (str, bytes)) or len(vec) == 0:
        raise ValueError(f"INVALID_VECTOR:{safe_id}")
    nums = tuple(_require_finite_float(x, f"vec[{safe_id}]") for x in vec)
    max_abs = max(abs(x) for x in nums)
    if max_abs > MAX_SAFE_COORD_ABS:
        raise ValueError(f"VECTOR_MAGNITUDE_OUT_OF_RANGE:{safe_id}")
    if max_abs <= 0.0:
        raise ValueError(f"ZERO_NORM_VECTOR:{safe_id}")
    scaled = [x / max_abs for x in nums]
    scaled_sq = sum(s * s for s in scaled)
    norm_sq = (max_abs * max_abs) * scaled_sq
    if norm_sq <= MIN_VECTOR_NORM_SQ:
        raise ValueError(f"ZERO_NORM_VECTOR:{safe_id}")
    return nums


def _validate_feature_matrix(x_rows: Any) -> list[tuple[float, ...]]:
    if not isinstance(x_rows, Sequence) or isinstance(x_rows, (str, bytes)) or len(x_rows) == 0:
        raise ValueError("EMPTY_FEATURE_MATRIX")
    validated: list[tuple[float, ...]] = []
    dim: int | None = None
    global_max_abs = 0.0
    for idx, row in enumerate(x_rows):
        if not isinstance(row, Sequence) or isinstance(row, (str, bytes)) or len(row) == 0:
            raise ValueError(f"INVALID_FEATURE_ROW:{idx}")
        nums = tuple(_require_finite_float(x, f"x_rows[{idx}]") for x in row)
        row_max = max(abs(x) for x in nums)
        if row_max > MAX_SAFE_COORD_ABS:
            raise ValueError(f"FEATURE_MAGNITUDE_OUT_OF_RANGE:{idx}")
        if row_max > global_max_abs:
            global_max_abs = row_max
        if dim is None:
            dim = len(nums)
        elif len(nums) != dim:
            raise ValueError(f"NON_RECTANGULAR_FEATURE_MATRIX:{idx}")
        validated.append(nums)
    if global_max_abs <= 1e-50:
        raise ValueError("ZERO_FEATURE_MATRIX")
    return validated


def _validate_xtx_matrix(xtx: Any, d: int) -> list[list[float]]:
    if not isinstance(xtx, Sequence) or isinstance(xtx, (str, bytes)) or len(xtx) != d:
        raise ValueError("INVALID_XTX_DIMENSION")
    mat: list[list[float]] = []
    for i, row in enumerate(xtx):
        if not isinstance(row, Sequence) or isinstance(row, (str, bytes)) or len(row) != d:
            raise ValueError("INVALID_XTX_DIMENSION")
        clean_row: list[float] = []
        for j, val in enumerate(row):
            fval = _require_finite_float(val, f"xtx[{i}][{j}]")
            if abs(fval) > 1e105:
                raise ValueError("XTX_MAGNITUDE_OUT_OF_RANGE")
            clean_row.append(fval)
        mat.append(clean_row)
    for i in range(d):
        if mat[i][i] < 0.0:
            raise ValueError(f"NEGATIVE_XTX_DIAGONAL_AT_{i}")
        for j in range(i + 1, d):
            scale = max(1.0, abs(mat[i][j]), abs(mat[j][i]))
            if abs(mat[i][j] - mat[j][i]) > 1e-9 * scale:
                raise ValueError(f"NON_SYMMETRIC_XTX:{i}:{j}")
    tr_val = sum(mat[i][i] for i in range(d))
    eps = 1e-12 * max(1.0, tr_val)
    for i in range(d):
        for j in range(i + 1, d):
            cs_bound = math.sqrt(mat[i][i]) * math.sqrt(mat[j][j])
            if abs(mat[i][j]) > cs_bound + 1e-9 * max(1.0, cs_bound):
                raise ValueError("XTX_NOT_PSD")
    jittered = [[mat[i][j] + (eps if i == j else 0.0) for j in range(d)] for i in range(d)]
    try:
        _cholesky_spd(jittered)
    except ValueError as exc:
        raise ValueError("XTX_NOT_PSD") from exc
    return mat


def _validate_subset_indices(subset: Any, n: int) -> list[int]:
    if not isinstance(subset, Sequence) or isinstance(subset, (str, bytes)) or len(subset) == 0:
        raise ValueError("SUBSET_MUST_BE_NONEMPTY_SEQUENCE")
    out: list[int] = []
    seen: set[int] = set()
    for idx in subset:
        if isinstance(idx, bool) or not isinstance(idx, int):
            raise ValueError(f"INVALID_SUBSET_INDEX_TYPE:{type(idx).__name__}")
        if idx < 0 or idx >= n:
            raise ValueError(f"SUBSET_INDEX_OUT_OF_RANGE:{idx}")
        if idx in seen:
            raise ValueError(f"DUPLICATE_SUBSET_INDEX:{idx}")
        seen.add(idx)
        out.append(idx)
    return out


def _assert_zero_chr36_jcs(payload: Mapping[str, Any]) -> str:
    canonical = rfc8785_jcs(dict(payload))
    if any(ord(ch) == _FORBIDDEN_CURRENCY_CP for ch in canonical):
        raise ValueError("FORBIDDEN_CHR36_IN_LOPT_OUTPUT")
    return canonical


def _validate_clean_label(raw: Any, field: str) -> str:
    safe_field = _safe_err_token(field).upper()
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"INVALID_{safe_field}")
    for ch in raw:
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            raise ValueError(f"SURROGATE_IN_{safe_field}")
        if cp == _FORBIDDEN_CURRENCY_CP:
            raise ValueError(f"FORBIDDEN_CHR36_IN_{safe_field}")
        if _is_forbidden_char(ch):
            raise ValueError(f"CONTROL_OR_FORMAT_CHAR_IN_{safe_field}")
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError(f"INVALID_{safe_field}")
    return cleaned


def _info_matrix(
    x_rows: Sequence[Sequence[float]],
    subset: Sequence[int],
    lam: float,
) -> list[list[float]]:
    d = len(x_rows[0])
    mat = [[lam if i == j else 0.0 for j in range(d)] for i in range(d)]
    for idx in subset:
        row = x_rows[idx]
        for i in range(d):
            ri = row[i]
            if ri == 0.0:
                continue
            for j in range(d):
                mat[i][j] += ri * row[j]
    return mat


def _cholesky_spd(mat: Sequence[Sequence[float]]) -> list[list[float]]:
    d = len(mat)
    chol = [[0.0] * d for _ in range(d)]
    for i in range(d):
        for j in range(i + 1):
            val = mat[i][j] - sum(chol[i][q] * chol[j][q] for q in range(j))
            if not math.isfinite(val):
                raise ValueError(f"NON_FINITE_CHOLESKY_AT_{i}_{j}")
            if i == j:
                if val <= 0.0:
                    raise ValueError(f"MATRIX_NOT_SPD_AT_{i}")
                chol[i][j] = math.sqrt(val)
            else:
                chol[i][j] = val / chol[j][j]
    return chol


def _solve_spd_from_chol(chol: Sequence[Sequence[float]], rhs: Sequence[float]) -> list[float]:
    d = len(chol)
    y = [0.0] * d
    for i in range(d):
        y[i] = (rhs[i] - sum(chol[i][j] * y[j] for j in range(i))) / chol[i][i]
    x = [0.0] * d
    for i in range(d - 1, -1, -1):
        x[i] = (y[i] - sum(chol[j][i] * x[j] for j in range(i + 1, d))) / chol[i][i]
    return x


def _invert_spd_from_chol(chol: Sequence[Sequence[float]]) -> list[list[float]]:
    d = len(chol)
    cols: list[list[float]] = []
    for j in range(d):
        basis = [1.0 if i == j else 0.0 for i in range(d)]
        cols.append(_solve_spd_from_chol(chol, basis))
    return [[cols[j][i] for j in range(d)] for i in range(d)]


def _mat_mul(m1: Sequence[Sequence[float]], m2: Sequence[Sequence[float]]) -> list[list[float]]:
    d = len(m1)
    return [[sum(m1[i][q] * m2[q][j] for q in range(d)) for j in range(d)] for i in range(d)]


def _trace(mat: Sequence[Sequence[float]]) -> float:
    return sum(mat[i][i] for i in range(len(mat)))


def evaluate_l_optimal_subset(
    x_rows: Sequence[Sequence[float]],
    subset: Sequence[int],
    *,
    lam: float = 0.05,
    xtx: Sequence[Sequence[float]] | None = None,
) -> dict[str, float]:
    """Evaluate exact L-optimal trace tr((X^T X) A_S^{-2}), D-opt logdet, and A-opt tr(A_S^{-1})."""
    rows = _validate_feature_matrix(x_rows)
    lam_f = _validate_safe_lam(lam)
    n = len(rows)
    d = len(rows[0])
    valid_subset = _validate_subset_indices(subset, n)
    if xtx is not None:
        gram_all = _validate_xtx_matrix(xtx, d)
    else:
        gram_all = _info_matrix(rows, range(n), 0.0)
    a_mat = _info_matrix(rows, valid_subset, lam_f)
    chol = _cholesky_spd(a_mat)
    logdet = 2.0 * sum(math.log(chol[i][i]) for i in range(d))
    a_inv = _invert_spd_from_chol(chol)
    a_inv2 = _mat_mul(a_inv, a_inv)
    tr_a_inv = _trace(a_inv)
    raw_tr_xtx_a_inv2 = _trace(_mat_mul(gram_all, a_inv2))
    if not math.isfinite(raw_tr_xtx_a_inv2) or not math.isfinite(tr_a_inv) or not math.isfinite(logdet):
        raise ValueError("NON_FINITE_RESOLVENT_TRACE")
    tol_psd = 1e-9 * max(1.0, abs(tr_a_inv))
    if raw_tr_xtx_a_inv2 < -tol_psd:
        raise ValueError("XTX_NOT_PSD")
    tr_xtx_a_inv2 = 0.0 if raw_tr_xtx_a_inv2 < 0.0 else raw_tr_xtx_a_inv2
    rms_iso = math.sqrt((lam_f * lam_f / (n * d)) * tr_xtx_a_inv2)
    if not math.isfinite(rms_iso):
        raise ValueError("NON_FINITE_ISOTROPIC_RMS")
    return {
        "logdet": logdet,
        "tr_A_inv": tr_a_inv,
        "tr_XtX_A_inv2": tr_xtx_a_inv2,
        "analytical_isotropic_rms": rms_iso,
    }


def repair_cold_start_coverage_1swap(
    x_rows: Sequence[Sequence[float]],
    k: int = 3,
    *,
    tol: float = 1e-12,
) -> dict[str, Any]:
    """Greedy + 1-swap repair for normalized max-coverage across sensory dimensions (MT-04)."""
    rows = _validate_feature_matrix(x_rows)
    tol_f = _require_finite_float(tol, "tol")
    if tol_f < 0.0:
        raise ValueError("INVALID_TOL")
    if isinstance(k, bool) or not isinstance(k, int) or k < 1 or k > len(rows):
        raise ValueError("INVALID_K_FOR_COVERAGE")
    n = len(rows)
    d = len(rows[0])
    col_max = [max(abs(rows[i][j]) for i in range(n)) for j in range(d)]

    def _cov(sub: Sequence[int]) -> float:
        if not sub:
            return 0.0
        acc = 0.0
        for j in range(d):
            if col_max[j] <= 1e-18:
                acc += 1.0
            else:
                acc += max(abs(rows[i][j]) for i in sub) / col_max[j]
        return acc / d

    sel: list[int] = []
    while len(sel) < k:
        nxt = max((i for i in range(n) if i not in sel), key=lambda i: (_cov(sel + [i]), -i))
        sel.append(nxt)
    greedy_sub = tuple(sorted(sel))
    greedy_cov = _cov(greedy_sub)

    cur = list(greedy_sub)
    cur_cov = greedy_cov
    swaps = 0
    while True:
        best_cov = cur_cov
        best_cand: list[int] | None = None
        for pos in range(k):
            for cand in range(n):
                if cand in cur:
                    continue
                trial = sorted(cur[:pos] + [cand] + cur[pos + 1 :])
                val = _cov(trial)
                if val > best_cov + tol_f:
                    best_cov = val
                    best_cand = trial
        if best_cand is None:
            break
        cur = best_cand
        cur_cov = best_cov
        swaps += 1

    return {
        "greedy_subset": list(greedy_sub),
        "greedy_coverage": round(greedy_cov, 10),
        "repaired_subset": cur,
        "repaired_coverage": round(cur_cov, 10),
        "swaps": swaps,
        "coverage_gain": round(cur_cov - greedy_cov, 10),
    }


def select_l_optimal_cold_start(
    catalog: Sequence[Mapping[str, Any]],
    *,
    k: int = 3,
    lam: float = 0.05,
    exclude_allergens: Sequence[str] | None = None,
    strict_allergens: bool = True,
    required_tags: Sequence[str] | None = None,
    initial_ids: Sequence[str] | None = None,
    suboptimality_ratio_threshold: float = 1.01,
    exact_audit_limit: int = 5000,
    include_receipt: bool = True,
    tool_version: str = "0.9.3",
    schema_version: str = "tastetwin-v0.9.3",
) -> dict[str, Any]:
    """Select k cold-start anchor items minimizing tr((X^T X) (X_S^T X_S + lam I)^{-2})."""
    if not isinstance(catalog, Sequence) or isinstance(catalog, (str, bytes)) or len(catalog) == 0:
        raise ValueError("CATALOG_MUST_BE_NONEMPTY_LIST")
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("INVALID_ANCHOR_COUNT_K")
    if not isinstance(strict_allergens, bool):
        raise ValueError("STRICT_ALLERGENS_MUST_BE_BOOL")
    if not isinstance(include_receipt, bool):
        raise ValueError("INCLUDE_RECEIPT_MUST_BE_BOOL")
    if (
        isinstance(exact_audit_limit, bool)
        or not isinstance(exact_audit_limit, int)
        or exact_audit_limit < 0
        or exact_audit_limit > MAX_EXACT_AUDIT_LIMIT
    ):
        raise ValueError(
            f"EXACT_AUDIT_LIMIT_OUT_OF_RANGE: must be int in [0, {MAX_EXACT_AUDIT_LIMIT}]"
        )
    lam_f = _validate_safe_lam(lam)
    thr = _require_finite_float(suboptimality_ratio_threshold, "suboptimality_ratio_threshold")
    if thr < 1.0:
        raise ValueError("SUBOPTIMALITY_THRESHOLD_MUST_BE_GE_1")

    if exclude_allergens is not None:
        if isinstance(exclude_allergens, (str, bytes)) or not isinstance(exclude_allergens, Sequence):
            raise ValueError("EXCLUDE_ALLERGENS_MUST_BE_SEQUENCE")
        for elem in exclude_allergens:
            if not isinstance(elem, str):
                raise ValueError("INVALID_EXCLUDE_ALLERGEN_ELEMENT")
            if not _normalize_allergen_set([elem]):
                raise ValueError("EMPTY_EXCLUDE_ALLERGEN_ELEMENT")

    if required_tags is not None:
        if isinstance(required_tags, (str, bytes)) or not isinstance(required_tags, Sequence):
            raise ValueError("REQUIRED_TAGS_MUST_BE_SEQUENCE")
        for elem in required_tags:
            if not isinstance(elem, str):
                raise ValueError("INVALID_REQUIRED_TAG_ELEMENT")
            if not _normalize_token_set([elem]):
                raise ValueError("EMPTY_REQUIRED_TAG_ELEMENT")

    clean_initial_ids: list[str] | None = None
    if initial_ids is not None:
        if not isinstance(initial_ids, Sequence) or isinstance(initial_ids, (str, bytes)):
            raise ValueError("INITIAL_IDS_MUST_BE_SEQUENCE_OF_STR")
        if not all(isinstance(x, str) and x.strip() for x in initial_ids):
            raise ValueError("INITIAL_IDS_MUST_BE_NONEMPTY_STRINGS")
        clean_initial_ids = [
            _validate_clean_label(x, f"initial_id_at_{idx}") for idx, x in enumerate(initial_ids)
        ]
        if len(clean_initial_ids) != k or len(set(clean_initial_ids)) != k:
            raise ValueError("INVALID_INITIAL_IDS_LENGTH_OR_DUPLICATES")

    excluded_norm = _normalize_allergen_set(exclude_allergens)
    req_tags = _normalize_token_set(required_tags)

    eligible: list[dict[str, Any]] = []
    excluded_items: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    dim: int | None = None

    for idx, raw in enumerate(catalog):
        if not isinstance(raw, Mapping):
            raise ValueError(f"CATALOG_ITEM_NOT_OBJECT_AT_{idx}")
        item_id = _validate_clean_label(raw.get("id"), f"item_id_at_{idx}")
        safe_item_id = _safe_err_token(item_id)
        if item_id in seen_ids:
            raise ValueError(f"DUPLICATE_ITEM_ID:{safe_item_id}")
        seen_ids.add(item_id)
        raw_name = raw.get("name")
        item_name = item_id if raw_name is None else _validate_clean_label(raw_name, f"item_name_at_{idx}")

        vec = _validate_flavor_vec(raw.get("vec"), safe_item_id)
        if dim is None:
            dim = len(vec)
        elif len(vec) != dim:
            raise ValueError(f"DIMENSION_MISMATCH:{safe_item_id}")

        allergen_raw = raw.get("allergens")
        may_raw = raw.get("may_contain")
        allergens_ok, _ = _validate_allergen_field_schema(allergen_raw, "allergens")
        if allergen_raw is None:
            if strict_allergens:
                excluded_items.append({"id": item_id, "reason": "UNDECLARED_ALLERGENS_STRICT"})
                continue
            item_allergens: set[str] = set()
        elif not allergens_ok:
            excluded_items.append({"id": item_id, "reason": "MALFORMED_ALLERGENS"})
            continue
        else:
            item_allergens = _normalize_allergen_set(allergen_raw)

        may_ok, _ = _validate_allergen_field_schema(may_raw, "may_contain")
        if may_raw is not None:
            if not may_ok:
                excluded_items.append({"id": item_id, "reason": "MALFORMED_MAY_CONTAIN"})
                continue
            item_allergens |= _normalize_allergen_set(may_raw)

        if excluded_norm and (item_allergens & excluded_norm):
            excluded_items.append({"id": item_id, "reason": "EXCLUDED_ALLERGEN"})
            continue

        raw_tags = raw.get("tags")
        if raw_tags is not None:
            if not isinstance(raw_tags, list) or not all(isinstance(t, str) for t in raw_tags):
                excluded_items.append({"id": item_id, "reason": "MALFORMED_TAGS"})
                continue
            item_tags = _normalize_token_set(raw_tags)
        else:
            item_tags = set()
        if req_tags and not req_tags.issubset(item_tags):
            excluded_items.append({"id": item_id, "reason": "MISSING_REQUIRED_TAG"})
            continue

        eligible.append(
            {
                "id": item_id,
                "name": item_name,
                "vec": vec,
            }
        )

    if len(eligible) < k:
        fail_res: dict[str, Any] = {
            "ok": False,
            "schema_version": schema_version,
            "tool_version": tool_version,
            "currency_policy": "USD_ONLY_ZERO_CHR36",
            "reason": "INSUFFICIENT_ELIGIBLE_ITEMS_FOR_K",
            "requested_k": k,
            "eligible_count": len(eligible),
            "excluded_count": len(excluded_items),
            "excluded_items": excluded_items,
            "findings": [],
        }
        _assert_zero_chr36_jcs(fail_res)
        return fail_res

    n = len(eligible)
    x_rows = [it["vec"] for it in eligible]
    ids = [it["id"] for it in eligible]
    id_to_idx = {item_id: i for i, item_id in enumerate(ids)}
    xtx = _info_matrix(x_rows, range(n), 0.0)

    def _eval(sub: Sequence[int]) -> dict[str, float]:
        return evaluate_l_optimal_subset(x_rows, sub, lam=lam_f, xtx=xtx)

    def _run_1swap(start: Sequence[int], tol: float = 1e-12) -> tuple[tuple[int, ...], int]:
        cur = sorted(start)
        swaps = 0
        while True:
            cur_tr = _eval(cur)["tr_XtX_A_inv2"]
            best_tr = cur_tr
            best_cand: list[int] | None = None
            for pos in range(k):
                for cand in range(n):
                    if cand in cur:
                        continue
                    trial = sorted(cur[:pos] + [cand] + cur[pos + 1 :])
                    tr_val = _eval(trial)["tr_XtX_A_inv2"]
                    if tr_val < best_tr - tol:
                        best_tr = tr_val
                        best_cand = trial
            if best_cand is None:
                break
            cur = best_cand
            swaps += 1
        return tuple(cur), swaps

    greedy_sel: list[int] = []
    while len(greedy_sel) < k:
        nxt = min(
            (i for i in range(n) if i not in greedy_sel),
            key=lambda i: (_eval(greedy_sel + [i])["tr_XtX_A_inv2"], i),
        )
        greedy_sel.append(nxt)
    greedy_tuple = tuple(sorted(greedy_sel))
    greedy_metrics = _eval(greedy_tuple)

    opt_tuple, opt_swaps = _run_1swap(greedy_tuple)
    opt_metrics = _eval(opt_tuple)

    findings: list[dict[str, Any]] = []
    initial_audit: dict[str, Any] | None = None
    if clean_initial_ids is not None:
        missing = [_safe_err_token(x) for x in clean_initial_ids if x not in id_to_idx]
        if missing:
            raise ValueError(f"INITIAL_IDS_NOT_ELIGIBLE:{','.join(missing)}")
        init_tuple = tuple(sorted(id_to_idx[x] for x in clean_initial_ids))
        init_metrics = _eval(init_tuple)
        repaired_from_init, swaps_from_init = _run_1swap(init_tuple)
        repaired_metrics = _eval(repaired_from_init)
        if repaired_metrics["tr_XtX_A_inv2"] < opt_metrics["tr_XtX_A_inv2"] - 1e-12:
            opt_tuple = repaired_from_init
            opt_metrics = repaired_metrics
            opt_swaps = swaps_from_init
        opt_tr_val = opt_metrics["tr_XtX_A_inv2"]
        init_tr_val = init_metrics["tr_XtX_A_inv2"]
        if opt_tr_val <= 0.0:
            ratio = 1.0 if init_tr_val <= 0.0 else 1e300
        else:
            ratio = init_tr_val / opt_tr_val
        tt010_triggered = ratio > thr
        initial_audit = {
            "initial_subset": list(init_tuple),
            "initial_ids": [ids[i] for i in init_tuple],
            "initial_tr_XtX_A_inv2": round(init_tr_val, 10),
            "initial_analytical_isotropic_rms": round(init_metrics["analytical_isotropic_rms"], 10),
            "repaired_subset": list(repaired_from_init),
            "repaired_ids": [ids[i] for i in repaired_from_init],
            "repaired_swaps": swaps_from_init,
            "trace_ratio_over_optimal": round(ratio, 10),
            "suboptimality_ratio_threshold": round(thr, 6),
            "tt010_suboptimality_triggered": tt010_triggered,
        }
        if tt010_triggered:
            findings.append(
                {
                    "rule_id": "TT010",
                    "details": {
                        "initial_ids": initial_audit["initial_ids"],
                        "initial_tr_XtX_A_inv2": initial_audit["initial_tr_XtX_A_inv2"],
                        "optimal_ids": [ids[i] for i in opt_tuple],
                        "optimal_tr_XtX_A_inv2": round(opt_tr_val, 10),
                        "trace_ratio_over_optimal": initial_audit["trace_ratio_over_optimal"],
                        "threshold": initial_audit["suboptimality_ratio_threshold"],
                    },
                }
            )

    exact_audit: dict[str, Any] | None = None
    total_combos = math.comb(n, k)
    if exact_audit_limit > 0 and total_combos <= exact_audit_limit:
        global_opt = min(
            itertools.combinations(range(n), k),
            key=lambda s: (_eval(s)["tr_XtX_A_inv2"], s),
        )
        global_metrics = _eval(global_opt)
        exact_audit = {
            "combinations_checked": total_combos,
            "global_optimal_subset": list(global_opt),
            "global_optimal_ids": [ids[i] for i in global_opt],
            "global_tr_XtX_A_inv2": round(global_metrics["tr_XtX_A_inv2"], 10),
            "optimality_gap": round(
                opt_metrics["tr_XtX_A_inv2"] - global_metrics["tr_XtX_A_inv2"], 10
            ),
            "matches_global_optimum": list(opt_tuple) == list(global_opt),
        }

    selected_anchors = [
        {
            "index": idx,
            "id": eligible[idx]["id"],
            "name": eligible[idx]["name"],
        }
        for idx in opt_tuple
    ]

    res: dict[str, Any] = {
        "ok": True,
        "schema_version": schema_version,
        "tool_version": tool_version,
        "currency_policy": "USD_ONLY_ZERO_CHR36",
        "k": k,
        "lam": lam_f,
        "eligible_count": n,
        "excluded_count": len(excluded_items),
        "excluded_items": excluded_items,
        "greedy_initial_subset": list(greedy_tuple),
        "greedy_initial_tr_XtX_A_inv2": round(greedy_metrics["tr_XtX_A_inv2"], 10),
        "selected_subset": list(opt_tuple),
        "selected_ids": [ids[i] for i in opt_tuple],
        "selected_anchors": selected_anchors,
        "swaps_from_greedy": opt_swaps,
        "tr_XtX_A_inv2": round(opt_metrics["tr_XtX_A_inv2"], 10),
        "analytical_isotropic_rms": round(opt_metrics["analytical_isotropic_rms"], 10),
        "logdet": round(opt_metrics["logdet"], 10),
        "tr_A_inv": round(opt_metrics["tr_A_inv"], 10),
        "initial_audit": initial_audit,
        "exact_audit": exact_audit,
        "findings": findings,
    }

    canonical = _assert_zero_chr36_jcs(res)
    if include_receipt:
        sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        res["receipt"] = {
            "receipt_id": f"TTLOPT-{sha[:12].upper()}",
            "sha256": sha,
            "schema_version": schema_version,
            "tool_version": tool_version,
        }
    return res
