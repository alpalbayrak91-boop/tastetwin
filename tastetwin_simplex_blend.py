"""TasteTwin v0.9.2 Self-Contained Simplex-Weighted Order-2 Vendi Blend Optimizer & TT009 Auditor.

Promotes BLG-F9AC31A3 / BLG-67E03B57 Simplex-Weighted Order-2 Vendi Score
  VS_2(p, K) = 1 / (p^T (K o K) p)
directly into the public TasteTwin repository with zero external runtime dependencies:
- Self-contained EU Regulation 1169/2011 Annex II allergen canonicalization & Unicode
  NFKC/NFD invisible-character stripping (no external `tastetwin` module dependency).
- Exact box-constrained (min_share <= p_i <= max_share) & 64-digit exact-Decimal USD unit-cost
  budget-constrained (sum_i p_i * c_i <= max_cost_per_unit_usd) Pairwise Frank-Wolfe
  optimization over the probability simplex.
- Exact-Decimal Budget-Preserving Simplex Quantization & Discrete Cost-Repair
  with fail-closed discrete 0.0001-grid box & discrete cost-cap feasibility verification.
- Overflow/underflow-safe unit-vector normalization preventing clone-to-orthogonal
  collapse on extreme magnitudes (1e-149 to 1e308).
- Strict Unicode C0/C1 control (Cc), zero-width/bidi format (Cf), surrogate (Cs), and
  line/paragraph separator (Zl/Zp) guards on id/name/keys.
- Strict USD-only policy (zero ASCII-0x24 bytes) and zero ast.Assert statements.
"""

from __future__ import annotations

from decimal import (
    Decimal,
    InvalidOperation,
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_UP,
    localcontext,
)
import hashlib
import json
import math
import re
from typing import Any, Mapping, Sequence
import unicodedata

_FORBIDDEN_CURRENCY_CP: int = 0x24
QUANT_4 = Decimal("0.0001")
QUANT_2 = Decimal("0.01")
UNIT_SUM = Decimal("1.0000")
ZERO_4 = Decimal("0.0000")
MAX_PRICE_USD_DECIMAL = Decimal("1000000000.00")
MIN_DECIMAL_EXPONENT = -18
EXACT_COST_DECIMAL_PREC = 64
MAX_DECIMAL_TEXT_LEN = 128
_FORBIDDEN_TEXT_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
_ALLERGEN_COMPOUND_SPLIT_RE = re.compile(r"[,;/()\[\]&+|]+")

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


def _strip_invisible_and_nfkc(token: str) -> str:
    nfkc = unicodedata.normalize("NFKC", token)
    nfd = unicodedata.normalize("NFD", nfkc)
    cleaned = "".join(
        ch for ch in nfd if unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Mn")
    )
    return unicodedata.normalize("NFC", cleaned)


def _normalize_token_set(values: Sequence[str] | None) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, (str, bytes)):
        raise ValueError("TOKEN_COLLECTION_MUST_BE_SEQUENCE")
    if not isinstance(values, (list, tuple, set, frozenset)):
        raise ValueError("TOKEN_COLLECTION_MUST_BE_SEQUENCE")
    out: set[str] = set()
    for v in values:
        if not isinstance(v, str):
            raise ValueError("TOKEN_ELEMENT_MUST_BE_STR")
        cleaned = _strip_invisible_and_nfkc(v).strip().lower()
        if cleaned:
            out.add(cleaned)
    return out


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


def _q4(val: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = EXACT_COST_DECIMAL_PREC
        return val.quantize(QUANT_4, rounding=ROUND_HALF_UP)


def _q2(val: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = EXACT_COST_DECIMAL_PREC
        return val.quantize(QUANT_2, rounding=ROUND_HALF_UP)


def _exact_dot_decimal(weights: Sequence[Decimal], prices: Sequence[Decimal]) -> Decimal:
    if len(weights) != len(prices):
        raise ValueError("QUANTIZE_PRICES_LENGTH_MISMATCH")
    with localcontext() as ctx:
        ctx.prec = EXACT_COST_DECIMAL_PREC
        acc = Decimal("0")
        for w, pr in zip(weights, prices):
            acc += w * pr
        return +acc


def _require_clean_text(val: Any, field: str) -> str:
    safe_field = _safe_err_token(field)
    if not isinstance(val, str):
        raise ValueError(f"INVALID_TEXT_FIELD:{safe_field}")
    for ch in val:
        if _is_forbidden_char(ch):
            raise ValueError(f"CONTROL_OR_SURROGATE_CHAR:{safe_field}")
    cleaned = val.strip()
    if not cleaned:
        raise ValueError(f"EMPTY_TEXT_FIELD:{safe_field}")
    return cleaned


def _require_finite_float(val: Any, field: str) -> float:
    safe_field = _safe_err_token(field)
    if isinstance(val, bool) or not isinstance(val, (int, float, Decimal)):
        raise ValueError(f"INVALID_NUMERIC_FIELD:{safe_field}")
    f = float(val)
    if not math.isfinite(f):
        raise ValueError(f"NON_FINITE_NUMERIC_FIELD:{safe_field}")
    return f


def _require_nonneg_decimal(
    val: Any,
    field: str,
    *,
    max_val: Decimal | None = MAX_PRICE_USD_DECIMAL,
) -> Decimal:
    safe_field = _safe_err_token(field)
    if isinstance(val, bool) or val is None:
        raise ValueError(f"BOOL_NOT_ALLOWED:{safe_field}")
    if not isinstance(val, (int, float, str, Decimal)):
        raise ValueError(f"INVALID_DECIMAL_FIELD:{safe_field}")
    if isinstance(val, float) and not math.isfinite(val):
        raise ValueError(f"NEGATIVE_OR_NONFINITE_DECIMAL:{safe_field}")
    raw_str = str(val).strip()
    if not raw_str or len(raw_str) > MAX_DECIMAL_TEXT_LEN:
        raise ValueError(f"INVALID_DECIMAL_FIELD:{safe_field}")
    with localcontext() as ctx:
        ctx.prec = EXACT_COST_DECIMAL_PREC
        try:
            d = Decimal(raw_str)
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError(f"INVALID_DECIMAL_FIELD:{safe_field}") from exc
        if not d.is_finite() or d < Decimal("0"):
            raise ValueError(f"NEGATIVE_OR_NONFINITE_DECIMAL:{safe_field}")
        if max_val is not None and d > max_val:
            raise ValueError(f"DECIMAL_OUT_OF_RANGE:{safe_field}")
        if d != Decimal("0") and d.adjusted() < MIN_DECIMAL_EXPONENT:
            raise ValueError(f"DECIMAL_EXPONENT_TOO_SMALL:{safe_field}")
        return +d


def _assert_zero_forbidden_cp(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    if any(ord(ch) == _FORBIDDEN_CURRENCY_CP for ch in canonical):
        raise ValueError("FORBIDDEN_CURRENCY_CP_IN_BLEND_OUTPUT")
    return canonical


def _unit_normalize(vec: Sequence[Any], item_id: str) -> tuple[float, ...]:
    safe_id = _safe_err_token(item_id)
    if not isinstance(vec, Sequence) or isinstance(vec, (str, bytes)) or len(vec) == 0:
        raise ValueError(f"INVALID_VECTOR:{safe_id}")
    nums = [_require_finite_float(x, f"vec[{safe_id}]") for x in vec]
    max_abs = max(abs(x) for x in nums)
    if max_abs <= 1e-150:
        raise ValueError(f"ZERO_NORM_VECTOR:{safe_id}")
    scaled = [x / max_abs for x in nums]
    norm = math.sqrt(sum(s * s for s in scaled))
    return tuple(s / norm for s in scaled)


def build_hadamard_cosine_gram(unit_vecs: Sequence[tuple[float, ...]]) -> list[list[float]]:
    k = len(unit_vecs)
    if k == 0:
        raise ValueError("EMPTY_VECTOR_SET")
    dim = len(unit_vecs[0])
    for idx, v in enumerate(unit_vecs):
        if len(v) != dim:
            raise ValueError(f"DIMENSION_MISMATCH_AT_{idx}")
    mat = [[0.0] * k for _ in range(k)]
    for i in range(k):
        mat[i][i] = 1.0
        vi = unit_vecs[i]
        for j in range(i + 1, k):
            vj = unit_vecs[j]
            dot = sum(a * b for a, b in zip(vi, vj))
            if dot > 1.0:
                dot = 1.0
            elif dot < -1.0:
                dot = -1.0
            c2 = dot * dot
            mat[i][j] = c2
            mat[j][i] = c2
    return mat


def hadamard_quad_form(mat: Sequence[Sequence[float]], w: Sequence[float]) -> float:
    total = 0.0
    for i, wi in enumerate(w):
        if wi == 0.0:
            continue
        row = mat[i]
        acc = 0.0
        for j, wj in enumerate(w):
            if wj != 0.0:
                acc += row[j] * wj
        total += wi * acc
    return total


def _mat_vec(mat: Sequence[Sequence[float]], w: Sequence[float]) -> list[float]:
    return [sum(row[j] * w[j] for j in range(len(w))) for row in mat]


def simplex_weighted_vendi_score_order2(
    weights: Sequence[float | int | Decimal],
    vectors: Sequence[Sequence[float | int]],
) -> dict[str, float]:
    if len(weights) == 0 or len(weights) != len(vectors):
        raise ValueError("WEIGHTS_AND_VECTORS_LENGTH_MISMATCH")
    raw_w = [_require_finite_float(x, f"weight[{i}]") for i, x in enumerate(weights)]
    if any(x < 0.0 for x in raw_w):
        raise ValueError("NEGATIVE_SIMPLEX_WEIGHT")
    max_w = max(raw_w)
    if max_w <= 0.0:
        raise ValueError("ZERO_SUM_SIMPLEX_WEIGHTS")
    scaled_w = [x / max_w for x in raw_w]
    total_w = sum(scaled_w)
    p = [x / total_w for x in scaled_w]
    unit_vecs = [_unit_normalize(v, str(i)) for i, v in enumerate(vectors)]
    mat = build_hadamard_cosine_gram(unit_vecs)
    k = len(p)
    unif = [1.0 / k] * k
    q_p = hadamard_quad_form(mat, p)
    q_unif = hadamard_quad_form(mat, unif)
    vs2_p = 1.0 / q_p
    vs2_unif = 1.0 / q_unif
    p_max = max(p)
    hhi = sum(x * x for x in p)
    collapse_upper_bound = 1.0 / (p_max * p_max)
    return {
        "k": float(k),
        "quad_form": q_p,
        "weighted_vs2": vs2_p,
        "uniform_vs2": vs2_unif,
        "dilution_ratio": vs2_p / vs2_unif,
        "p_max": p_max,
        "hhi": hhi,
        "collapse_upper_bound": collapse_upper_bound,
    }


def _solve_box_simplex_lmo(
    grad: Sequence[float],
    lowers: Sequence[float],
    uppers: Sequence[float],
) -> list[float]:
    s = list(lowers)
    rem = 1.0 - sum(s)
    if rem < -1e-12:
        raise ValueError("INFEASIBLE_LOWER_SHARE_SUM_GT_1")
    if rem <= 1e-15:
        return s
    order = sorted(range(len(grad)), key=lambda i: (grad[i], i))
    for idx in order:
        cap = uppers[idx] - s[idx]
        if cap <= 0.0:
            continue
        add = cap if cap < rem else rem
        s[idx] += add
        rem -= add
        if rem <= 1e-15:
            break
    if rem > 1e-9:
        raise ValueError("INFEASIBLE_UPPER_SHARE_SUM_LT_1")
    return s


def _cost_float_tol(max_cost: float, costs: Sequence[float]) -> float:
    max_abs_c = max((abs(c) for c in costs), default=0.0)
    scale = max(1.0, abs(max_cost), max_abs_c)
    return max(1e-12, 1e-11 * scale)


def _solve_budgeted_box_simplex_lmo(
    grad: Sequence[float],
    costs: Sequence[float],
    lowers: Sequence[float],
    uppers: Sequence[float],
    max_cost: float | None,
) -> list[float]:
    s_free = _solve_box_simplex_lmo(grad, lowers, uppers)
    if max_cost is None:
        return s_free
    tol = _cost_float_tol(max_cost, costs)
    c_free = sum(ci * si for ci, si in zip(costs, s_free))
    if c_free <= max_cost + tol:
        return s_free

    s_min_cost = _solve_box_simplex_lmo(costs, lowers, uppers)
    c_min = sum(ci * si for ci, si in zip(costs, s_min_cost))
    hard_tol = max(1e-9, 1e-9 * max(1.0, abs(max_cost), max((abs(c) for c in costs), default=0.0)))
    if c_min > max_cost + hard_tol:
        raise ValueError("INFEASIBLE_COST_CAP_USD")
    if c_min >= max_cost - tol:
        return s_min_cost

    min_c = min(costs) if costs else 0.0
    pos_gaps = [c - min_c for c in costs if (c - min_c) > 0.0]
    g_span = (max(grad) - min(grad)) if grad else 0.0
    lo = 0.0
    hi = 1.0
    if pos_gaps and g_span > 0.0:
        min_gap = min(pos_gaps)
        ratio = g_span / min_gap
        if math.isfinite(ratio) and ratio > 1.0:
            hi = ratio

    for _ in range(64):
        comb = [g + hi * c for g, c in zip(grad, costs)]
        s_hi = _solve_box_simplex_lmo(comb, lowers, uppers)
        if sum(ci * si for ci, si in zip(costs, s_hi)) <= max_cost + tol:
            break
        if hi > 1e300:
            return s_min_cost
        hi *= 2.0
    else:
        return s_min_cost

    best_s = s_min_cost
    for _ in range(64):
        mid = 0.5 * (lo + hi)
        comb = [g + mid * c for g, c in zip(grad, costs)]
        s_mid = _solve_box_simplex_lmo(comb, lowers, uppers)
        c_mid = sum(ci * si for ci, si in zip(costs, s_mid))
        if c_mid <= max_cost + tol:
            best_s = s_mid
            hi = mid
        else:
            lo = mid
    s_lo = _solve_box_simplex_lmo([g + lo * c for g, c in zip(grad, costs)], lowers, uppers)
    c_lo = sum(ci * si for ci, si in zip(costs, s_lo))
    c_hi = sum(ci * si for ci, si in zip(costs, best_s))
    if c_lo > max_cost and c_hi < max_cost and (c_lo - c_hi) > 1e-30:
        t = (max_cost - c_hi) / (c_lo - c_hi)
        t = max(0.0, min(1.0, t))
        return [t * a + (1.0 - t) * b for a, b in zip(s_lo, best_s)]
    return best_s


def _discrete_box_bounds(
    lowers: Sequence[float],
    uppers: Sequence[float],
) -> tuple[list[Decimal], list[Decimal], str | None]:
    if len(lowers) == 0 or len(lowers) != len(uppers):
        raise ValueError("SHARE_BOUNDS_LENGTH_MISMATCH")
    lo_ds: list[Decimal] = []
    hi_ds: list[Decimal] = []
    for idx, (lo_raw, hi_raw) in enumerate(zip(lowers, uppers)):
        lo_f = _require_finite_float(lo_raw, f"lowers[{idx}]")
        hi_f = _require_finite_float(hi_raw, f"uppers[{idx}]")
        if lo_f < 0.0 or hi_f > 1.0 or lo_f > hi_f:
            raise ValueError(f"INVALID_SHARE_BOUNDS:{idx}:{lo_f}:{hi_f}")
        lo_ds.append(Decimal(str(lo_f)).quantize(QUANT_4, rounding=ROUND_CEILING))
        hi_ds.append(Decimal(str(hi_f)).quantize(QUANT_4, rounding=ROUND_FLOOR))
    for i in range(len(lo_ds)):
        if lo_ds[i] > hi_ds[i]:
            return lo_ds, hi_ds, f"EMPTY_DISCRETE_BOX_INTERVAL_AT_{i}"
    if sum(lo_ds, ZERO_4) > UNIT_SUM:
        return lo_ds, hi_ds, "DISCRETE_LOWER_SUM_GT_1"
    if sum(hi_ds, ZERO_4) < UNIT_SUM:
        return lo_ds, hi_ds, "DISCRETE_UPPER_SUM_LT_1"
    return lo_ds, hi_ds, None


def _min_continuous_box_cost_decimal(
    lowers: Sequence[float],
    uppers: Sequence[float],
    prices: Sequence[Decimal],
) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = EXACT_COST_DECIMAL_PREC
        lo_d = [Decimal(str(lo)) for lo in lowers]
        hi_d = [Decimal(str(hi)) for hi in uppers]
        w = list(lo_d)
        rem = Decimal("1") - sum(w, Decimal("0"))
        if rem > Decimal("0"):
            order = sorted(range(len(prices)), key=lambda i: (prices[i], i))
            for idx in order:
                cap = hi_d[idx] - w[idx]
                if cap <= Decimal("0"):
                    continue
                add = cap if cap < rem else rem
                w[idx] += add
                rem -= add
                if rem <= Decimal("0"):
                    break
        return +sum((wi * pr for wi, pr in zip(w, prices)), Decimal("0"))


def _min_discrete_box_cost_decimal(
    lo_ds: Sequence[Decimal],
    hi_ds: Sequence[Decimal],
    prices: Sequence[Decimal],
) -> Decimal:
    w = list(lo_ds)
    rem = UNIT_SUM - sum(w, ZERO_4)
    if rem > ZERO_4:
        order = sorted(range(len(prices)), key=lambda i: (prices[i], i))
        for idx in order:
            cap = hi_ds[idx] - w[idx]
            if cap <= ZERO_4:
                continue
            add = cap if cap < rem else rem
            w[idx] += add
            rem -= add
            if rem <= ZERO_4:
                break
    return _exact_dot_decimal(w, prices)


def _quantize_and_repair_simplex_decimal(
    weights: Sequence[float],
    lowers: Sequence[float],
    uppers: Sequence[float],
    prices: Sequence[Decimal] | None = None,
    max_cost_dec: Decimal | None = None,
) -> tuple[list[Decimal], int]:
    if len(weights) == 0 or len(weights) != len(lowers) or len(lowers) != len(uppers):
        raise ValueError("QUANTIZE_LENGTH_MISMATCH")
    if max_cost_dec is not None and prices is None:
        raise ValueError("PRICES_REQUIRED_FOR_MAX_COST_CAP")

    validated_prices: list[Decimal] | None = None
    if prices is not None:
        if len(prices) != len(weights):
            raise ValueError("QUANTIZE_PRICES_LENGTH_MISMATCH")
        validated_prices = [
            _require_nonneg_decimal(pr, f"prices[{i}]") for i, pr in enumerate(prices)
        ]

    validated_cap: Decimal | None = None
    if max_cost_dec is not None:
        validated_cap = _require_nonneg_decimal(max_cost_dec, "max_cost_dec")

    clean_weights = [_require_finite_float(w, f"weights[{i}]") for i, w in enumerate(weights)]

    step = QUANT_4
    lo_ds, hi_ds, discrete_err = _discrete_box_bounds(lowers, uppers)
    if discrete_err is not None:
        raise ValueError(f"INFEASIBLE_DISCRETE_SHARE_BOUNDS:{discrete_err}")

    dec_w = [
        max(lo_ds[i], min(hi_ds[i], _q4(Decimal(str(w)))))
        for i, w in enumerate(clean_weights)
    ]
    diff = UNIT_SUM - sum(dec_w, ZERO_4)
    budget_aware = validated_cap is not None and validated_prices is not None

    if diff != ZERO_4:
        steps = int(abs(diff) / step)
        sign = step if diff > 0 else -step
        for _ in range(steps):
            candidates: list[tuple[Any, int]] = []
            for i, val in enumerate(dec_w):
                slack = (hi_ds[i] - val) if sign > 0 else (val - lo_ds[i])
                if slack >= step:
                    if budget_aware and validated_prices is not None:
                        price_key = validated_prices[i] if sign > 0 else -validated_prices[i]
                        candidates.append(((price_key, -slack, i), i))
                    else:
                        candidates.append(((-slack, i), i))
            if not candidates:
                raise ValueError("INFEASIBLE_DISCRETE_SHARE_BOUNDS:QUANT_STALL")
            candidates.sort(key=lambda item: item[0])
            best_idx = candidates[0][1]
            dec_w[best_idx] += sign

    repair_steps = 0
    if budget_aware and validated_prices is not None and validated_cap is not None:
        exact_cost = _exact_dot_decimal(dec_w, validated_prices)
        while exact_cost > validated_cap and repair_steps < 10000:
            donors = [
                ((-validated_prices[i], -(dec_w[i] - lo_ds[i]), i), i)
                for i in range(len(dec_w))
                if (dec_w[i] - lo_ds[i]) >= step
            ]
            if not donors:
                break
            donors.sort(key=lambda item: item[0])
            donor_idx = donors[0][1]
            donor_price = validated_prices[donor_idx]

            receivers = [
                ((validated_prices[j], -(hi_ds[j] - dec_w[j]), j), j)
                for j in range(len(dec_w))
                if j != donor_idx
                and (hi_ds[j] - dec_w[j]) >= step
                and validated_prices[j] < donor_price
            ]
            if not receivers:
                break
            receivers.sort(key=lambda item: item[0])
            recv_idx = receivers[0][1]

            dec_w[donor_idx] -= step
            dec_w[recv_idx] += step
            repair_steps += 1
            exact_cost = _exact_dot_decimal(dec_w, validated_prices)

        if exact_cost > validated_cap:
            raise ValueError("INFEASIBLE_DISCRETE_COST_CAP_USD")

    if sum(dec_w, ZERO_4) != UNIT_SUM:
        raise ValueError("INTERNAL_QUANTIZATION_SUM_INVARIANT_VIOLATION")
    for i, w_val in enumerate(dec_w):
        if w_val < lo_ds[i] or w_val > hi_ds[i]:
            raise ValueError(f"INTERNAL_QUANTIZATION_BOX_INVARIANT_VIOLATION:{i}")

    return dec_w, repair_steps


def optimize_simplex_blend(
    catalog: Sequence[Mapping[str, Any]],
    *,
    max_cost_per_unit_usd: Decimal | float | int | str | None = None,
    exclude_allergens: Sequence[str] | None = None,
    strict_allergens: bool = True,
    required_tags: Sequence[str] | None = None,
    initial_weights: Mapping[str, float | int | Decimal] | None = None,
    dilution_ratio_threshold: float = 0.75,
    min_vs2: float = 1.0,
    max_iter: int = 300,
    tol: float = 1e-10,
    include_receipt: bool = True,
    tool_version: str = "0.9.2",
    schema_version: str = "tastetwin-v0.9.2",
) -> dict[str, Any]:
    """Optimize aroma/flavor simplex blend weights to maximize VS_2(p, K) = 1 / (p^T (K o K) p)."""
    if not isinstance(catalog, Sequence) or isinstance(catalog, (str, bytes)) or len(catalog) == 0:
        raise ValueError("CATALOG_MUST_BE_NONEMPTY_LIST")
    if isinstance(max_iter, bool) or not isinstance(max_iter, int) or max_iter < 1 or max_iter > 5000:
        raise ValueError("INVALID_MAX_ITER")
    tol_f = _require_finite_float(tol, "tol")
    if tol_f < 0.0:
        raise ValueError("INVALID_TOL")
    if not isinstance(strict_allergens, bool):
        raise ValueError("STRICT_ALLERGENS_MUST_BE_BOOL")
    if not isinstance(include_receipt, bool):
        raise ValueError("INCLUDE_RECEIPT_MUST_BE_BOOL")
    min_vs2_f = _require_finite_float(min_vs2, "min_vs2")
    if min_vs2_f < 1.0:
        raise ValueError("MIN_VS2_MUST_BE_GE_1")
    dil_thr = _require_finite_float(dilution_ratio_threshold, "dilution_ratio_threshold")
    if not (0.0 < dil_thr <= 1.0):
        raise ValueError("DILUTION_RATIO_THRESHOLD_OUT_OF_RANGE")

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

    cost_cap_dec: Decimal | None = None
    if max_cost_per_unit_usd is not None:
        cost_cap_dec = _require_nonneg_decimal(max_cost_per_unit_usd, "max_cost_per_unit_usd")

    excluded_norm = _normalize_allergen_set(exclude_allergens)
    req_tags = _normalize_token_set(required_tags)

    eligible: list[dict[str, Any]] = []
    excluded_items: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for idx, raw in enumerate(catalog):
        if not isinstance(raw, Mapping):
            raise ValueError(f"CATALOG_ITEM_NOT_OBJECT_AT_{idx}")
        item_id = _require_clean_text(raw.get("id"), f"id[{idx}]")
        safe_item_id = _safe_err_token(item_id)
        if item_id in seen_ids:
            raise ValueError(f"DUPLICATE_ITEM_ID:{safe_item_id}")
        seen_ids.add(item_id)
        raw_name = raw.get("name", item_id)
        item_name = _require_clean_text(raw_name, f"name[{safe_item_id}]")

        allergen_raw = raw.get("allergens")
        may_raw = raw.get("may_contain", [])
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

        uvec = _unit_normalize(raw.get("vec"), safe_item_id)
        price_dec = _require_nonneg_decimal(raw.get("price_usd", "0.00"), f"price_usd[{safe_item_id}]")
        lo = _require_finite_float(raw.get("min_share", 0.0), f"min_share[{safe_item_id}]")
        hi = _require_finite_float(raw.get("max_share", 1.0), f"max_share[{safe_item_id}]")
        if lo < 0.0 or hi > 1.0 or lo > hi:
            raise ValueError(f"INVALID_SHARE_BOUNDS:{safe_item_id}:{lo}:{hi}")

        eligible.append(
            {
                "id": item_id,
                "name": item_name,
                "unit_vec": uvec,
                "price_dec": price_dec,
                "price_float": float(price_dec),
                "min_share": lo,
                "max_share": hi,
            }
        )

    if not eligible:
        fail_res: dict[str, Any] = {
            "ok": False,
            "schema_version": schema_version,
            "tool_version": tool_version,
            "currency_policy": "USD_ONLY_ZERO_CHR36",
            "reason": "NO_ELIGIBLE_ITEMS_AFTER_FILTERING",
            "eligible_count": 0,
            "excluded_count": len(excluded_items),
            "excluded_items": excluded_items,
            "findings": [],
        }
        _assert_zero_forbidden_cp(fail_res)
        return fail_res

    lowers = [it["min_share"] for it in eligible]
    uppers = [it["max_share"] for it in eligible]
    costs = [it["price_float"] for it in eligible]
    price_decs = [it["price_dec"] for it in eligible]
    unit_vecs = [it["unit_vec"] for it in eligible]

    if sum(lowers) > 1.0 + 1e-9 or sum(uppers) < 1.0 - 1e-9:
        fail_res = {
            "ok": False,
            "schema_version": schema_version,
            "tool_version": tool_version,
            "currency_policy": "USD_ONLY_ZERO_CHR36",
            "reason": "INFEASIBLE_SHARE_BOUNDS",
            "eligible_count": len(eligible),
            "excluded_count": len(excluded_items),
            "findings": [],
        }
        _assert_zero_forbidden_cp(fail_res)
        return fail_res

    lo_ds, hi_ds, discrete_err = _discrete_box_bounds(lowers, uppers)
    if discrete_err is not None:
        fail_res = {
            "ok": False,
            "schema_version": schema_version,
            "tool_version": tool_version,
            "currency_policy": "USD_ONLY_ZERO_CHR36",
            "reason": "INFEASIBLE_DISCRETE_SHARE_BOUNDS",
            "discrete_bound_detail": discrete_err,
            "sum_lo_grid": str(sum(lo_ds, ZERO_4)),
            "sum_hi_grid": str(sum(hi_ds, ZERO_4)),
            "eligible_count": len(eligible),
            "excluded_count": len(excluded_items),
            "findings": [],
        }
        _assert_zero_forbidden_cp(fail_res)
        return fail_res

    cost_cap_float = float(cost_cap_dec) if cost_cap_dec is not None else None
    if cost_cap_dec is not None:
        min_cont_cost_dec = _min_continuous_box_cost_decimal(lowers, uppers, price_decs)
        if min_cont_cost_dec > cost_cap_dec:
            fail_res = {
                "ok": False,
                "schema_version": schema_version,
                "tool_version": tool_version,
                "currency_policy": "USD_ONLY_ZERO_CHR36",
                "reason": "INFEASIBLE_COST_CAP_USD",
                "max_cost_per_unit_usd": f"{str(_q2(cost_cap_dec))} USD",
                "exact_max_cost_per_unit_usd": f"{str(_q4(cost_cap_dec))} USD",
                "min_feasible_cost_per_unit_usd": f"{str(_q2(min_cont_cost_dec))} USD",
                "eligible_count": len(eligible),
                "excluded_count": len(excluded_items),
                "findings": [],
            }
            _assert_zero_forbidden_cp(fail_res)
            return fail_res

        min_discrete_cost_dec = _min_discrete_box_cost_decimal(lo_ds, hi_ds, price_decs)
        if min_discrete_cost_dec > cost_cap_dec:
            fail_res = {
                "ok": False,
                "schema_version": schema_version,
                "tool_version": tool_version,
                "currency_policy": "USD_ONLY_ZERO_CHR36",
                "reason": "INFEASIBLE_DISCRETE_COST_CAP_USD",
                "max_cost_per_unit_usd": f"{str(_q2(cost_cap_dec))} USD",
                "exact_max_cost_per_unit_usd": f"{str(_q4(cost_cap_dec))} USD",
                "min_feasible_cost_per_unit_usd": f"{str(_q4(min_discrete_cost_dec))} USD",
                "eligible_count": len(eligible),
                "excluded_count": len(excluded_items),
                "findings": [],
            }
            _assert_zero_forbidden_cp(fail_res)
            return fail_res

    p = _solve_box_simplex_lmo(costs, lowers, uppers)
    k = len(eligible)
    unif = [1.0 / k] * k
    unif_tol = _cost_float_tol(cost_cap_float, costs) if cost_cap_float is not None else 1e-12
    unif_feasible = all(lo <= 1.0 / k <= hi for lo, hi in zip(lowers, uppers)) and (
        cost_cap_float is None or sum(ci * ui for ci, ui in zip(costs, unif)) <= cost_cap_float + unif_tol
    )
    if unif_feasible:
        p = list(unif)

    mat = build_hadamard_cosine_gram(unit_vecs)
    q_unif = hadamard_quad_form(mat, unif)
    vs2_unif = 1.0 / q_unif

    iters_run = 0
    for it_idx in range(1, max_iter + 1):
        iters_run = it_idx
        hp = _mat_vec(mat, p)
        grad = [2.0 * x for x in hp]
        s = _solve_budgeted_box_simplex_lmo(grad, costs, lowers, uppers, cost_cap_float)
        d = [si - pi for si, pi in zip(s, p)]
        dir_deriv = 2.0 * sum(di * hpi for di, hpi in zip(d, hp))
        if dir_deriv >= -tol_f:
            break
        hd = _mat_vec(mat, d)
        denom = sum(di * hdi for di, hdi in zip(d, hd))
        if denom <= 1e-18:
            alpha = 1.0
        else:
            alpha = -sum(di * hpi for di, hpi in zip(d, hp)) / denom
            alpha = max(0.0, min(1.0, alpha))
        p = [pi + alpha * di for pi, di in zip(p, d)]

    dec_weights, repair_steps = _quantize_and_repair_simplex_decimal(
        p, lowers, uppers, prices=price_decs, max_cost_dec=cost_cap_dec
    )
    weight_sum_dec = sum(dec_weights, ZERO_4)
    bounds_ok = all(lo_ds[i] <= dec_weights[i] <= hi_ds[i] for i in range(k))
    p_quant = [float(w) for w in dec_weights]
    q_opt = hadamard_quad_form(mat, p_quant)
    vs2_opt = 1.0 / q_opt
    p_opt_max = max(p_quant)
    exact_cost_dec = _exact_dot_decimal(dec_weights, price_decs)
    opt_cost_dec = _q4(exact_cost_dec)
    opt_cost_q2 = _q2(exact_cost_dec)

    findings: list[dict[str, Any]] = []
    initial_audit: dict[str, Any] | None = None
    if initial_weights is not None:
        if not isinstance(initial_weights, Mapping):
            raise ValueError("INITIAL_WEIGHTS_MUST_BE_MAPPING")
        validated_init: dict[str, float] = {}
        for raw_k, raw_v in initial_weights.items():
            norm_k = _require_clean_text(raw_k, "initial_weights_key")
            safe_norm_k = _safe_err_token(norm_k)
            if norm_k in validated_init:
                raise ValueError(f"DUPLICATE_INITIAL_WEIGHT_KEY:{safe_norm_k}")
            wf = _require_finite_float(raw_v, f"initial_weights[{safe_norm_k}]")
            if wf < 0.0:
                raise ValueError(f"NEGATIVE_INITIAL_WEIGHT:{safe_norm_k}")
            validated_init[norm_k] = wf

        if not validated_init:
            raise ValueError("ZERO_SUM_SIMPLEX_WEIGHTS")
        max_init = max(validated_init.values())
        if max_init <= 0.0:
            raise ValueError("ZERO_SUM_SIMPLEX_WEIGHTS")
        scaled_init = {kid: wf / max_init for kid, wf in validated_init.items()}
        total_raw_init = sum(scaled_init.values())

        eligible_id_set = {it["id"] for it in eligible}
        excluded_id_set = {e["id"] for e in excluded_items}
        elig_mass = sum(w for kid, w in scaled_init.items() if kid in eligible_id_set)
        excl_init_ids = sorted(kid for kid, w in scaled_init.items() if kid in excluded_id_set and w > 0.0)
        excl_mass = sum(scaled_init[kid] for kid in excl_init_ids)
        unk_init_ids = sorted(
            kid for kid, w in scaled_init.items()
            if kid not in eligible_id_set and kid not in excluded_id_set and w > 0.0
        )
        unk_mass = sum(scaled_init[kid] for kid in unk_init_ids)

        elig_share = elig_mass / total_raw_init
        excl_share = excl_mass / total_raw_init
        unk_share = unk_mass / total_raw_init

        if excl_init_ids:
            findings.append(
                {
                    "rule_id": "TT005",
                    "details": {
                        "reason": "INITIAL_WEIGHTS_INCLUDE_EXCLUDED_ITEMS",
                        "excluded_ids": excl_init_ids,
                        "excluded_weight_share": round(excl_share, 6),
                    },
                }
            )

        if elig_mass <= 0.0:
            initial_audit = {
                "initial_weighted_vs2": 0.0,
                "uniform_vs2": round(vs2_unif, 6),
                "dilution_ratio": 0.0,
                "effective_eligible_dilution_ratio": 0.0,
                "dilution_ratio_threshold": round(dil_thr, 6),
                "initial_p_max": 0.0,
                "collapse_upper_bound": 0.0,
                "eligible_weight_share": 0.0,
                "excluded_weight_share": round(excl_share, 6),
                "unknown_weight_share": round(unk_share, 6),
                "excluded_initial_ids": excl_init_ids,
                "unknown_initial_ids": unk_init_ids,
                "tt009_dilution_mirage_triggered": True,
            }
            findings.append(
                {
                    "rule_id": "TT009",
                    "details": {
                        "reason": "ZERO_ELIGIBLE_MASS_IN_INITIAL_WEIGHTS",
                        "initial_weighted_vs2": 0.0,
                        "uniform_vs2": initial_audit["uniform_vs2"],
                        "dilution_ratio": 0.0,
                        "threshold": initial_audit["dilution_ratio_threshold"],
                        "optimal_weighted_vs2": round(vs2_opt, 6),
                    },
                }
            )
        else:
            init_vec = [scaled_init.get(it["id"], 0.0) for it in eligible]
            init_metrics = simplex_weighted_vendi_score_order2(init_vec, unit_vecs)
            eff_dil_ratio = init_metrics["dilution_ratio"] * elig_share
            tt009_triggered = (init_metrics["dilution_ratio"] < dil_thr) or (eff_dil_ratio < dil_thr)
            initial_audit = {
                "initial_weighted_vs2": round(init_metrics["weighted_vs2"], 6),
                "uniform_vs2": round(init_metrics["uniform_vs2"], 6),
                "dilution_ratio": round(init_metrics["dilution_ratio"], 6),
                "effective_eligible_dilution_ratio": round(eff_dil_ratio, 6),
                "dilution_ratio_threshold": round(dil_thr, 6),
                "initial_p_max": round(init_metrics["p_max"], 6),
                "collapse_upper_bound": round(init_metrics["collapse_upper_bound"], 6),
                "eligible_weight_share": round(elig_share, 6),
                "excluded_weight_share": round(excl_share, 6),
                "unknown_weight_share": round(unk_share, 6),
                "excluded_initial_ids": excl_init_ids,
                "unknown_initial_ids": unk_init_ids,
                "tt009_dilution_mirage_triggered": tt009_triggered,
            }
            if tt009_triggered:
                findings.append(
                    {
                        "rule_id": "TT009",
                        "details": {
                            "initial_weighted_vs2": initial_audit["initial_weighted_vs2"],
                            "uniform_vs2": initial_audit["uniform_vs2"],
                            "dilution_ratio": initial_audit["dilution_ratio"],
                            "effective_eligible_dilution_ratio": initial_audit["effective_eligible_dilution_ratio"],
                            "threshold": initial_audit["dilution_ratio_threshold"],
                            "optimal_weighted_vs2": round(vs2_opt, 6),
                        },
                    }
                )

    if vs2_opt + 1e-9 < min_vs2_f:
        findings.append(
            {
                "rule_id": "TT006",
                "details": {
                    "optimal_weighted_vs2": round(vs2_opt, 6),
                    "min_vs2": round(min_vs2_f, 6),
                },
            }
        )

    allocations = [
        {
            "id": it["id"],
            "name": it["name"],
            "weight": str(w),
            "weight_pct": f"{str(_q2(w * Decimal('100')))}%",
            "price_usd": f"{str(_q2(it['price_dec']))} USD",
            "contribution_usd": f"{str(_q4(_exact_dot_decimal([w], [it['price_dec']])))} USD",
            "min_share": it["min_share"],
            "max_share": it["max_share"],
        }
        for it, w in zip(eligible, dec_weights)
    ]

    ok = (
        weight_sum_dec == UNIT_SUM
        and bounds_ok
        and (vs2_opt + 1e-9 >= min_vs2_f)
        and (cost_cap_dec is None or exact_cost_dec <= cost_cap_dec)
    )

    res: dict[str, Any] = {
        "ok": ok,
        "schema_version": schema_version,
        "tool_version": tool_version,
        "currency_policy": "USD_ONLY_ZERO_CHR36",
        "eligible_count": k,
        "excluded_count": len(excluded_items),
        "excluded_items": excluded_items,
        "iterations": iters_run,
        "budget_repair_steps": repair_steps,
        "uniform_vs2": round(vs2_unif, 6),
        "optimal_weighted_vs2": round(vs2_opt, 6),
        "vs2_lift_over_uniform": round(vs2_opt - vs2_unif, 6),
        "optimal_quad_form": round(q_opt, 8),
        "optimal_p_max": round(p_opt_max, 6),
        "collapse_upper_bound": round(1.0 / (p_opt_max * p_opt_max), 6),
        "optimal_cost_per_unit_usd": f"{str(opt_cost_q2)} USD",
        "exact_cost_per_unit_usd": f"{str(opt_cost_dec)} USD",
        "max_cost_per_unit_usd": f"{str(_q2(cost_cap_dec))} USD" if cost_cap_dec is not None else None,
        "exact_max_cost_per_unit_usd": f"{str(_q4(cost_cap_dec))} USD" if cost_cap_dec is not None else None,
        "weight_sum": str(weight_sum_dec),
        "initial_audit": initial_audit,
        "allocations": allocations,
        "findings": findings,
    }

    canonical = _assert_zero_forbidden_cp(res)
    if include_receipt:
        sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        res["receipt"] = {
            "receipt_id": f"TTBLND-{sha[:12].upper()}",
            "sha256": sha,
            "schema_version": schema_version,
            "tool_version": tool_version,
        }
    return res
