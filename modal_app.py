"""TasteTwin Serverless API v1.5.0 (Modal + FastAPI + Deepgram Nova-2 + Lock-80 + Aitchison CLR + Simplex-Blend + L-Opt Cold-Start + Group-Nash Menu).

Closes:
  1. BLG-67E03B57 & CE-TT1 Order-2 Vendi Score HHI & 5x2 multi-cluster near-clone
     detection via Hadamard-squared cosine Gram kernel VS_2(p, K) = 1 / (p^T (K o K) p)
     plus unit-sphere nearest-neighbor chord & antipodal collinearity telemetry (CE-MOD-06).
  2. IS-AWEBGEM-7ED1C5 Modal serverless ASGI deployment + Deepgram Nova-2 voice-to-taste
     endpoint (/api/v1/voice/deepgram-transcribe) with integer micro-USD Lock-80 credit shield
     (5 * post_rem_uusd >= ini_uusd, HTTP 429 fail-closed, 0.0000 USD cash outflow) and
     bounded audio_base64 / strict language guards (CE-MOD-07).
  3. TT-MOD-01 & TT-MOD-02 exact RFC 8785 Section 3.2.2.3 ECMAScript Number::toString
     canonicalization and lone UTF-16 surrogate / Unicode Cc-Cf-Zl-Zp Sybil-ID rejection
     (CE-MOD-05) for cross-language JCS + RFC 6962 2-leaf Merkle receipts (TTMOD1-* / TTCLR1-*).
  4. IS-GUNDEM-08 (MT-K9-03 / MT-K9-DEC09-05) Aitchison Centered Log-Ratio (CLR) compositional
     simplex matcher (/api/v1/taste/aitchison-clr-match).
  5. BLG-F9AC31A3 / FLEX-202612081955-B3D50B self-contained Simplex-Blend Vendi optimizer
     endpoint (/api/v1/taste/simplex-blend) plus TT-MOD-03 & TT-MOD-04 scaling guards.
  6. SAAT-dorg5525-202612091435 & SAAT-dorg5525-202612092150 self-contained L-Optimal Cold-Start
     endpoint (/api/v1/taste/lopt-coldstart) and IS-GUNDEM-08 (MT-K9-DEC09-01) Multi-Guest
     EU-14 Allergen-Safe Group-Nash Menu Bargaining endpoint (/api/v1/taste/group-nash-menu).
Enforces strict KURAL-3 zero ASCII-0x24 USD-only policy and zero ast.Assert.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import re
import sys
from typing import Any, Mapping, Sequence
import unicodedata
import urllib.error
import urllib.request

_REPO_ROOT = pathlib.Path(__file__).resolve().parent


def _load_sibling_module(mod_name: str) -> Any:
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    mod_path = _REPO_ROOT / f"{mod_name}.py"
    spec = importlib.util.spec_from_file_location(mod_name, mod_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"SIBLING_MODULE_NOT_FOUND:{mod_name}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


optimize_simplex_blend = _load_sibling_module("tastetwin_simplex_blend").optimize_simplex_blend
select_l_optimal_cold_start = _load_sibling_module("tastetwin_lopt_coldstart").select_l_optimal_cold_start
optimize_group_nash_menu = _load_sibling_module("tastetwin_group_nash_menu").optimize_group_nash_menu

try:
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel, Field

    _FASTAPI_AVAILABLE = True
except ImportError:  # pragma: no cover - pure stdlib fallback for python:3.11-slim
    _FASTAPI_AVAILABLE = False

    class HTTPException(Exception):  # type: ignore[no-redef]
        def __init__(self, status_code: int, detail: str = "") -> None:
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    def Field(default: Any = None, **_kwargs: Any) -> Any:  # type: ignore[no-redef]
        return default

    class BaseModel:  # type: ignore[no-redef]
        def __init__(self, **kwargs: Any) -> None:
            for cls_k in dir(self.__class__):
                if not cls_k.startswith("_"):
                    setattr(self, cls_k, getattr(self.__class__, cls_k))
            for k, v in kwargs.items():
                setattr(self, k, v)

    class FastAPI:  # type: ignore[no-redef]
        def __init__(self, **kwargs: Any) -> None:
            self.meta = kwargs

        def get(self, _path: str) -> Any:
            return lambda fn: fn

        def post(self, _path: str) -> Any:
            return lambda fn: fn

try:
    import modal
except ImportError:  # pragma: no cover - local CI without modal SDK installed
    modal = None

_FORBIDDEN_CURRENCY_CP: int = 0x24
_FORBIDDEN_ID_CATEGORIES: frozenset[str] = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
_FORBIDDEN_TEXT_CATEGORIES: frozenset[str] = frozenset({"Cf", "Cs", "Zl", "Zp"})
_ALLOWED_LANGUAGES: frozenset[str] = frozenset({"en", "tr"})
MAX_AUDIO_BASE64_CHARS: int = 16 * 1024 * 1024
MAX_TRANSCRIPT_CHARS: int = 65_536
UUSD: int = 1_000_000
DEFAULT_INITIAL_CREDIT_UUSD: int = 200 * UUSD
LOCK80_THRESHOLD_BPS: int = 8000
DEEPGRAM_NOVA2_UUSD_PER_MIN: int = 4_300
MODAL_CPU_UUSD_PER_SEC: int = 18
NEAR_CLONE_CHORD_THRESHOLD: float = 0.01 * math.sqrt(2.0)
ANTIPODAL_COSINE_THRESHOLD: float = -0.9999
RECEIPT_PREFIX: str = "TTMOD1-"
CLR_RECEIPT_PREFIX: str = "TTCLR1-"
FORMAT_TAG: str = "TASTETWIN-MODAL-DEEPGRAM-LOCK80-V1"
CLR_FORMAT_TAG: str = "TASTETWIN-AITCHISON-CLR-V1"

TASTE_AXES: tuple[str, ...] = (
    "auteur_drama",
    "cerebral_scifi",
    "visceral_thriller",
    "melancholic_arthouse",
    "kinetic_comedy",
    "documentary_realism",
)

_AXIS_LEXICON: dict[str, frozenset[str]] = {
    "auteur_drama": frozenset({
        "auteur", "character", "drama", "intimate", "chamber", "portrait",
        "bergman", "tarkovsky", "cassavetes", "ozu", "family", "quiet",
    }),
    "cerebral_scifi": frozenset({
        "scifi", "cyberpunk", "cosmos", "paradox", "quantum", "dystopia",
        "solaris", "kubrick", "villeneuve", "futuristic", "speculative", "orbital",
    }),
    "visceral_thriller": frozenset({
        "thriller", "noir", "heist", "suspense", "tense", "crime",
        "fincher", "park", "bong", "mystery", "neon", "pulse",
    }),
    "melancholic_arthouse": frozenset({
        "arthouse", "poetic", "melancholy", "slow", "contemplative", "memory",
        "wong", "kiarostami", "varda", "dreamlike", "longing", "nostalgia",
    }),
    "kinetic_comedy": frozenset({
        "comedy", "satire", "screwball", "witty", "absurd", "playful",
        "wilder", "anderson", "coen", "farce", "banter", "ensemble",
    }),
    "documentary_realism": frozenset({
        "documentary", "verite", "archive", "realist", "journalism", "history",
        "wiseman", "herzog", "essay", "nonfiction", "witness", "field",
    }),
}

_WORD_RE = re.compile(r"[a-z0-9]+")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}\Z")

web_app = FastAPI(title="TasteTwin Serverless API", version="1.5.0")


class MatchRequest(BaseModel):
    weights: list[float]
    vectors: list[list[float]] | None = None
    transcript_excerpt: str = ""


class AitchisonClrMatchRequest(BaseModel):
    query_composition: list[float]
    candidate_compositions: list[list[float]]
    candidate_ids: list[str] | None = None
    top_k: int = Field(default=3, ge=1, le=50)
    pseudo_count: float = Field(default=1e-6, gt=0.0, le=1.0)


class SimplexBlendRequest(BaseModel):
    catalog: list[dict[str, Any]]
    max_cost_per_unit_usd: str | float | int | None = None
    exclude_allergens: list[str] | None = None
    strict_allergens: bool = True
    required_tags: list[str] | None = None
    initial_weights: dict[str, float] | None = None
    dilution_ratio_threshold: float = 0.75
    min_vs2: float = 1.0
    max_iter: int = 300


class LOptColdStartRequest(BaseModel):
    catalog: list[dict[str, Any]]
    k: int = Field(default=3, ge=1, le=50)
    lam: float = Field(default=0.05, gt=0.0)
    exclude_allergens: list[str] | None = None
    strict_allergens: bool = True
    required_tags: list[str] | None = None
    initial_ids: list[str] | None = None
    suboptimality_ratio_threshold: float = 1.01
    exact_audit_limit: int = 5000


class GroupNashMenuRequest(BaseModel):
    guests: list[dict[str, Any]]
    catalog: list[dict[str, Any]]
    max_total_budget_usd: str | float | int
    min_items: int = Field(default=1, ge=1, le=20)
    max_items: int = Field(default=3, ge=1, le=20)
    diversity_lambda: str | float = "0.35"
    affinity_mode: str = "cosine"
    exclude_allergens: list[str] | None = None
    exclude_tags: list[str] | None = None
    required_tags: list[str] | None = None
    strict_allergens: bool = True
    max_item_price_usd: str | float | int | None = None
    dispersion_tau: float = 0.25
    min_damped_vs2: float | None = None
    exact_audit_max_pool: int = 14


class VoiceTranscribeMatchRequest(BaseModel):
    audio_duration_ms: int = Field(ge=1, le=3_600_000)
    compute_ms: int = Field(default=250, ge=1, le=300_000)
    transcript_override: str | None = None
    audio_base64: str | None = None
    audio_sha256_hex: str | None = None
    candidate_vectors: list[list[float]] | None = None
    candidate_weights: list[float] | None = None
    initial_credit_uusd: int = DEFAULT_INITIAL_CREDIT_UUSD
    remaining_credit_uusd: int = DEFAULT_INITIAL_CREDIT_UUSD
    bill_credit_simulation: bool = True
    live_deepgram: bool = False
    language: str = "en"


def _has_forbidden_cp(text: str) -> bool:
    return any(ord(ch) == _FORBIDDEN_CURRENCY_CP for ch in text)


def _assert_valid_unicode_text(text: str, label: str, *, allow_whitespace_controls: bool = True) -> None:
    for ch in text:
        cp = ord(ch)
        if cp == _FORBIDDEN_CURRENCY_CP:
            raise ValueError(f"FORBIDDEN_CURRENCY_CP_IN_{label}")
        if 0xD800 <= cp <= 0xDFFF:
            raise ValueError(f"RFC8785_LONE_SURROGATE_IN_{label}")
        cat = unicodedata.category(ch)
        if cat in _FORBIDDEN_TEXT_CATEGORIES:
            raise ValueError(f"FORBIDDEN_FORMAT_OR_SEPARATOR_IN_{label}")
        if cat == "Cc":
            if not (allow_whitespace_controls and ch in ("\t", "\n", "\r")):
                raise ValueError(f"FORBIDDEN_CONTROL_CHAR_IN_{label}")


def _canonical_sybil_id_key(identifier: str) -> str:
    nfkc = unicodedata.normalize("NFKC", identifier)
    cleaned = "".join(
        ch for ch in nfkc if unicodedata.category(ch) not in _FORBIDDEN_ID_CATEGORIES
    )
    return cleaned.strip()


def _require_strict_int(val: Any, field: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"INVALID_INT_FIELD:{field}")
    return val


def _require_finite_nonneg(val: Any, field: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"INVALID_NUMERIC_FIELD:{field}")
    f = float(val)
    if not math.isfinite(f) or f < 0.0:
        raise ValueError(f"NEGATIVE_OR_NONFINITE:{field}")
    return f


def _require_finite_pos(val: Any, field: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"INVALID_NUMERIC_FIELD:{field}")
    f = float(val)
    if not math.isfinite(f) or f <= 0.0:
        raise ValueError(f"NONPOSITIVE_OR_NONFINITE:{field}")
    return f


def _unit_normalize(vec: Sequence[Any], idx: int) -> tuple[float, ...]:
    """Overflow- and underflow-safe L2 normalization via max_abs pre-scaling (TT-MOD-03)."""
    if not isinstance(vec, Sequence) or isinstance(vec, (str, bytes)) or len(vec) == 0:
        raise ValueError(f"INVALID_VECTOR_AT_{idx}")
    nums: list[float] = []
    for c_idx, x in enumerate(vec):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError(f"INVALID_VECTOR_COORD:{idx}:{c_idx}")
        fx = float(x)
        if not math.isfinite(fx):
            raise ValueError(f"NON_FINITE_VECTOR_COORD:{idx}:{c_idx}")
        nums.append(fx)
    max_abs = max(abs(x) for x in nums)
    if max_abs <= 1e-150:
        raise ValueError(f"ZERO_NORM_VECTOR_AT_{idx}")
    scaled = [x / max_abs for x in nums]
    norm = math.sqrt(sum(s * s for s in scaled))
    return tuple(s / norm for s in scaled)


def _utf16be_sort_key(s: str) -> bytes:
    return s.encode("utf-16-be")


def format_rfc8785_es6_number(val: int | float) -> str:
    """Format finite number per RFC 8785 Section 3.2.2.3 (ECMAScript Number::toString)."""
    if isinstance(val, bool):
        raise ValueError("RFC8785_BOOL_NOT_NUMBER")
    if isinstance(val, int):
        if abs(val) > (1 << 53) - 1:
            raise ValueError("RFC8785_SAFE_INT_OVERFLOW")
        return str(val)
    if not isinstance(val, float):
        raise ValueError(f"UNSUPPORTED_JCS_NUMBER:{type(val).__name__}")
    if not math.isfinite(val):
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


def _jcs_serialize(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return format_rfc8785_es6_number(val)
    if isinstance(val, str):
        _assert_valid_unicode_text(val, "JCS", allow_whitespace_controls=True)
        return json.dumps(val, ensure_ascii=False, allow_nan=False)
    if isinstance(val, (list, tuple)):
        return "[" + ",".join(_jcs_serialize(x) for x in val) + "]"
    if isinstance(val, Mapping):
        items: list[tuple[str, Any]] = []
        for k, v in val.items():
            if not isinstance(k, str):
                raise ValueError("RFC8785_KEY_MUST_BE_STR")
            _assert_valid_unicode_text(k, "KEY", allow_whitespace_controls=False)
            items.append((k, v))
        items.sort(key=lambda kv: _utf16be_sort_key(kv[0]))
        return "{" + ",".join(f"{json.dumps(k, ensure_ascii=False)}:{_jcs_serialize(v)}" for k, v in items) + "}"
    raise ValueError(f"UNSUPPORTED_JCS_TYPE:{type(val).__name__}")


def build_rfc6962_two_leaf_receipt(
    leaf0_obj: Mapping[str, Any],
    leaf1_obj: Mapping[str, Any],
    *,
    prefix: str = RECEIPT_PREFIX,
    format_tag: str = FORMAT_TAG,
) -> dict[str, str]:
    jcs0 = _jcs_serialize(leaf0_obj).encode("utf-8")
    jcs1 = _jcs_serialize(leaf1_obj).encode("utf-8")
    h0 = hashlib.sha256(b"\x00" + jcs0).digest()
    h1 = hashlib.sha256(b"\x00" + jcs1).digest()
    root = hashlib.sha256(b"\x01" + h0 + h1).hexdigest()
    return {
        "format": format_tag,
        "receipt_id": prefix + root[:12].upper(),
        "merkle_root": root,
        "leaf0_hash": h0.hex(),
        "leaf1_hash": h1.hex(),
    }


def compute_lock80_metering(
    audio_duration_ms: Any,
    compute_ms: Any,
    initial_credit_uusd: Any = DEFAULT_INITIAL_CREDIT_UUSD,
    remaining_credit_uusd: Any = DEFAULT_INITIAL_CREDIT_UUSD,
    bill_credit: bool = True,
) -> dict[str, Any]:
    dur_ms = _require_strict_int(audio_duration_ms, "audio_duration_ms")
    cmp_ms = _require_strict_int(compute_ms, "compute_ms")
    ini_uusd = _require_strict_int(initial_credit_uusd, "initial_credit_uusd")
    rem_uusd = _require_strict_int(remaining_credit_uusd, "remaining_credit_uusd")
    if not isinstance(bill_credit, bool):
        raise ValueError("INVALID_BOOL_FIELD:bill_credit")
    if dur_ms <= 0 or dur_ms > 3_600_000:
        raise ValueError("AUDIO_DURATION_OUT_OF_RANGE")
    if cmp_ms <= 0 or cmp_ms > 300_000:
        raise ValueError("COMPUTE_MS_OUT_OF_RANGE")
    if ini_uusd <= 0 or rem_uusd < 0 or rem_uusd > ini_uusd:
        raise ValueError("INVALID_CREDIT_ENVELOPE")

    deepgram_uusd = (dur_ms * DEEPGRAM_NOVA2_UUSD_PER_MIN + 59_999) // 60_000
    modal_uusd = (cmp_ms * MODAL_CPU_UUSD_PER_SEC + 999) // 1_000
    est_total_uusd = (deepgram_uusd + modal_uusd) if bill_credit else 0
    post_rem_uusd = rem_uusd - est_total_uusd
    floor_uusd = (ini_uusd + 4) // 5
    lock80_triggered = (post_rem_uusd < 0) or (5 * post_rem_uusd < ini_uusd)
    consumed_after_uusd = ini_uusd - max(0, post_rem_uusd)
    consumed_bps = (consumed_after_uusd * 10_000) // ini_uusd

    return {
        "initial_credit_uusd": ini_uusd,
        "remaining_before_uusd": rem_uusd,
        "deepgram_cost_uusd": deepgram_uusd if bill_credit else 0,
        "modal_cpu_cost_uusd": modal_uusd if bill_credit else 0,
        "billed_total_uusd": 0 if lock80_triggered else est_total_uusd,
        "attempted_cost_uusd": est_total_uusd,
        "remaining_after_uusd": rem_uusd if lock80_triggered else post_rem_uusd,
        "shield_floor_uusd": floor_uusd,
        "consumed_bps": consumed_bps,
        "lock80_threshold_bps": LOCK80_THRESHOLD_BPS,
        "lock80_triggered": lock80_triggered,
        "cash_outflow_usd": "0.0000 USD",
        "currency": "USD",
    }


def extract_taste_vector_from_transcript(transcript: str) -> tuple[float, ...]:
    if not isinstance(transcript, str):
        raise ValueError("TRANSCRIPT_MUST_BE_STR")
    if len(transcript) > MAX_TRANSCRIPT_CHARS:
        raise ValueError("TRANSCRIPT_EXCEEDS_MAX_LENGTH")
    _assert_valid_unicode_text(transcript, "TRANSCRIPT", allow_whitespace_controls=True)
    cleaned = transcript.strip()
    if not cleaned:
        raise ValueError("EMPTY_TRANSCRIPT")

    tokens = _WORD_RE.findall(cleaned.lower())
    if not tokens:
        raise ValueError("NO_LEXICAL_TOKENS_IN_TRANSCRIPT")

    raw_scores: list[float] = []
    for axis in TASTE_AXES:
        lex = _AXIS_LEXICON[axis]
        hits = sum(1 for tok in tokens if tok in lex)
        raw_scores.append(float(hits))

    if sum(raw_scores) == 0.0:
        digest = hashlib.sha256(cleaned.lower().encode("utf-8")).digest()
        raw_scores = [float(digest[i] + 1) for i in range(len(TASTE_AXES))]

    return _unit_normalize(raw_scores, 0)


def _transcribe_via_deepgram_live(audio_bytes: bytes, language: str) -> str:
    api_key = os.environ.get("DEEPGRAM_API_KEY", "").strip()
    if not api_key:
        raise ValueError("DEEPGRAM_API_KEY_NOT_CONFIGURED")
    if language not in _ALLOWED_LANGUAGES:
        raise ValueError("UNSUPPORTED_LANGUAGE")
    url = f"https://api.deepgram.com/v1/listen?model=nova-2&smart_format=true&language={language}"
    req = urllib.request.Request(
        url,
        data=audio_bytes,
        method="POST",
        headers={
            "Authorization": f"Token {api_key}",
            "Content-Type": "audio/wav",
            "User-Agent": "TasteTwin-Modal-Serverless/1.5",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ValueError(f"DEEPGRAM_UPSTREAM_ERROR:{type(exc).__name__}") from exc

    channels = body.get("results", {}).get("channels", [])
    alts = channels[0].get("alternatives", []) if channels else []
    transcript = str(alts[0].get("transcript", "")).strip() if alts else ""
    transcript = "".join("USD " if ord(ch) == _FORBIDDEN_CURRENCY_CP else ch for ch in transcript)
    if not transcript:
        raise ValueError("DEEPGRAM_EMPTY_TRANSCRIPT")
    return transcript


def compute_vendi_score_payload(
    weights: Sequence[Any],
    vectors: Sequence[Sequence[Any]] | None = None,
    transcript_excerpt: str = "",
) -> dict[str, Any]:
    """Evaluate Order-2 Vendi Score with flavor-vector Gram kernel and near-clone vs antipodal audit."""
    if not isinstance(transcript_excerpt, str):
        raise ValueError("TRANSCRIPT_EXCERPT_MUST_BE_STR")
    if len(transcript_excerpt) > MAX_TRANSCRIPT_CHARS:
        raise ValueError("TRANSCRIPT_EXCERPT_EXCEEDS_MAX_LENGTH")
    _assert_valid_unicode_text(transcript_excerpt, "TRANSCRIPT", allow_whitespace_controls=True)
    if not isinstance(weights, Sequence) or isinstance(weights, (str, bytes)) or len(weights) == 0:
        raise ValueError("WEIGHTS_MUST_BE_NONEMPTY_LIST")

    clean_w = [_require_finite_nonneg(x, f"weights[{i}]") for i, x in enumerate(weights)]
    max_w = max(clean_w)
    if max_w <= 0.0:
        raise ValueError("ZERO_SUM_WEIGHTS")

    scaled_w = [x / max_w for x in clean_w]
    total = sum(scaled_w)
    p = [x / total for x in scaled_w]
    k = len(p)
    hhi = sum(x * x for x in p)
    hhi_inverse = 1.0 / hhi
    p_max = max(p)
    collapse_upper_bound = 1.0 / (p_max * p_max)

    if vectors is None:
        return {
            "vs2": round(hhi_inverse, 6),
            "hhi_inverse": round(hhi_inverse, 6),
            "kernel_mode": "orthogonal_identity_hhi_only",
            "clone_collapse_detected": False,
            "near_clone_detected": False,
            "near_clone_pair_count": 0,
            "antipodal_pair_count": 0,
            "collinear_antipodal_only": False,
            "min_nn_chord_distance": 0.0,
            "warning": "NO_VECTORS_SUPPLIED_ASSUMES_ORTHOGONAL_KERNEL_USE_VECTORS_FOR_TRUE_VS2",
            "currency": "USD",
        }

    if not isinstance(vectors, Sequence) or isinstance(vectors, (str, bytes)) or len(vectors) != k:
        raise ValueError("VECTORS_LENGTH_MISMATCH")
    unit_vecs = [_unit_normalize(v, i) for i, v in enumerate(vectors)]
    dim = len(unit_vecs[0])
    for i, uv in enumerate(unit_vecs):
        if len(uv) != dim:
            raise ValueError(f"VECTOR_DIMENSION_MISMATCH_AT_{i}")

    quad_p = 0.0
    quad_unif = 0.0
    unif_w = 1.0 / k
    min_chord = math.inf if k >= 2 else 0.0
    near_clone_pairs = 0
    antipodal_pairs = 0

    for i in range(k):
        vi = unit_vecs[i]
        quad_p += p[i] * p[i]
        quad_unif += unif_w * unif_w
        for j in range(i + 1, k):
            vj = unit_vecs[j]
            dot = sum(a * b for a, b in zip(vi, vj))
            if dot > 1.0:
                dot = 1.0
            elif dot < -1.0:
                dot = -1.0
            h_ij = dot * dot
            quad_p += 2.0 * p[i] * p[j] * h_ij
            quad_unif += 2.0 * unif_w * unif_w * h_ij
            chord = math.hypot(*(a - b for a, b in zip(vi, vj)))
            if chord < min_chord:
                min_chord = chord
            if chord < NEAR_CLONE_CHORD_THRESHOLD:
                near_clone_pairs += 1
            if dot <= ANTIPODAL_COSINE_THRESHOLD:
                antipodal_pairs += 1

    vs2 = 1.0 / quad_p
    uniform_vs2 = 1.0 / quad_unif
    clone_mirage_gap = max(0.0, hhi_inverse - vs2)
    clone_collapse_detected = clone_mirage_gap > 1e-3
    collinear_antipodal_only = bool(
        clone_collapse_detected and near_clone_pairs == 0 and antipodal_pairs > 0
    )

    return {
        "vs2": round(vs2, 6),
        "uniform_vs2": round(uniform_vs2, 6),
        "dilution_ratio": round(vs2 / uniform_vs2, 6),
        "hhi_inverse": round(hhi_inverse, 6),
        "clone_mirage_gap": round(clone_mirage_gap, 6),
        "clone_collapse_detected": clone_collapse_detected,
        "near_clone_detected": near_clone_pairs > 0,
        "near_clone_pair_count": near_clone_pairs,
        "antipodal_pair_count": antipodal_pairs,
        "collinear_antipodal_only": collinear_antipodal_only,
        "min_nn_chord_distance": round(min_chord if math.isfinite(min_chord) else 0.0, 9),
        "p_max": round(p_max, 6),
        "collapse_upper_bound": round(collapse_upper_bound, 6),
        "kernel_mode": "hadamard_cosine_gram",
        "currency": "USD",
    }


def aitchison_clr_transform(
    composition: Sequence[Any],
    pseudo_count: float = 1e-6,
) -> tuple[float, ...]:
    """Scale-invariant Aitchison Centered Log-Ratio (CLR) map from simplex R_+^d to zero-sum hyperplane."""
    if not isinstance(composition, Sequence) or isinstance(composition, (str, bytes)) or len(composition) < 2:
        raise ValueError("COMPOSITION_MUST_HAVE_AT_LEAST_2_PARTS")
    eps = _require_finite_pos(pseudo_count, "pseudo_count")
    if eps > 1.0:
        raise ValueError("PSEUDO_COUNT_OUT_OF_RANGE")
    vals = [_require_finite_nonneg(x, f"composition[{i}]") for i, x in enumerate(composition)]
    max_val = max(vals)
    if max_val <= 0.0:
        raise ValueError("ZERO_SUM_COMPOSITION")
    scaled_vals = [x / max_val for x in vals]
    total = sum(scaled_vals)
    d = len(vals)
    denom = 1.0 + d * eps
    closed = [((x / total) + eps) / denom for x in scaled_vals]
    logs = [math.log(p) for p in closed]
    mean_log = sum(logs) / d
    return tuple(lg - mean_log for lg in logs)


def aitchison_distance(
    comp_a: Sequence[Any],
    comp_b: Sequence[Any],
    pseudo_count: float = 1e-6,
) -> float:
    """Exact Aitchison compositional metric ||clr(a) - clr(b)||_2 on the simplex."""
    clr_a = aitchison_clr_transform(comp_a, pseudo_count=pseudo_count)
    clr_b = aitchison_clr_transform(comp_b, pseudo_count=pseudo_count)
    if len(clr_a) != len(clr_b):
        raise ValueError("COMPOSITION_DIMENSION_MISMATCH")
    return math.hypot(*(a - b for a, b in zip(clr_a, clr_b)))


def compute_aitchison_clr_match(
    query_composition: Sequence[Any],
    candidate_compositions: Sequence[Sequence[Any]],
    candidate_ids: Sequence[str] | None = None,
    *,
    top_k: int = 3,
    pseudo_count: float = 1e-6,
) -> dict[str, Any]:
    """Rank compositional taste profiles by Aitchison CLR metric with Vendi diversity & RFC 6962 receipt."""
    top_k_int = _require_strict_int(top_k, "top_k")
    if top_k_int < 1 or top_k_int > 50:
        raise ValueError("TOP_K_OUT_OF_RANGE")
    if (
        not isinstance(candidate_compositions, Sequence)
        or isinstance(candidate_compositions, (str, bytes))
        or len(candidate_compositions) == 0
    ):
        raise ValueError("CANDIDATE_COMPOSITIONS_MUST_BE_NONEMPTY")

    q_clr = aitchison_clr_transform(query_composition, pseudo_count=pseudo_count)
    dim = len(q_clr)
    n_cands = len(candidate_compositions)

    if candidate_ids is not None:
        if not isinstance(candidate_ids, Sequence) or isinstance(candidate_ids, (str, bytes)) or len(candidate_ids) != n_cands:
            raise ValueError("CANDIDATE_IDS_LENGTH_MISMATCH")
        clean_ids: list[str] = []
        seen_ids: set[str] = set()
        seen_sybil_keys: set[str] = set()
        for idx, cid in enumerate(candidate_ids):
            if not isinstance(cid, str) or not cid.strip():
                raise ValueError(f"INVALID_CANDIDATE_ID_AT_{idx}")
            _assert_valid_unicode_text(cid, f"CANDIDATE_ID_{idx}", allow_whitespace_controls=False)
            s_id = cid.strip()
            sybil_key = _canonical_sybil_id_key(s_id)
            if not sybil_key:
                raise ValueError(f"EMPTY_CANONICAL_CANDIDATE_ID_AT_{idx}")
            if s_id in seen_ids or sybil_key in seen_sybil_keys:
                raise ValueError(f"DUPLICATE_CANDIDATE_ID:{sybil_key}")
            seen_ids.add(s_id)
            seen_sybil_keys.add(sybil_key)
            clean_ids.append(s_id)
    else:
        clean_ids = [f"cand_{i + 1:03d}" for i in range(n_cands)]

    scored: list[dict[str, Any]] = []
    for idx, comp in enumerate(candidate_compositions):
        c_clr = aitchison_clr_transform(comp, pseudo_count=pseudo_count)
        if len(c_clr) != dim:
            raise ValueError(f"CANDIDATE_DIMENSION_MISMATCH_AT_{idx}")
        dist = math.hypot(*(a - b for a, b in zip(q_clr, c_clr)))
        affinity = math.exp(-0.5 * dist * dist)
        scored.append(
            {
                "id": clean_ids[idx],
                "aitchison_distance": dist,
                "aitchison_affinity": affinity,
                "clr_vector": c_clr,
            }
        )

    scored.sort(key=lambda item: (item["aitchison_distance"], item["id"]))
    selected = scored[: min(top_k_int, len(scored))]

    non_zero_clr = [
        list(item["clr_vector"])
        for item in selected
        if math.hypot(*item["clr_vector"]) > 1e-9
    ]
    if len(non_zero_clr) >= 2:
        vendi_summary = compute_vendi_score_payload(
            weights=[1.0] * len(non_zero_clr),
            vectors=non_zero_clr,
        )
        selected_vs2 = vendi_summary["vs2"]
        near_clone_flag = vendi_summary["near_clone_detected"]
    else:
        selected_vs2 = 1.0
        near_clone_flag = False

    matches_out = [
        {
            "id": item["id"],
            "aitchison_distance": round(item["aitchison_distance"], 6),
            "aitchison_affinity": round(item["aitchison_affinity"], 6),
            "clr_vector": [round(v, 6) for v in item["clr_vector"]],
        }
        for item in selected
    ]
    rounded_q_clr = [round(v, 6) for v in q_clr]

    leaf0 = {
        "candidate_count": n_cands,
        "dimension": dim,
        "pseudo_count": pseudo_count,
        "query_clr": rounded_q_clr,
        "top_k": len(matches_out),
    }
    leaf1 = {
        "cash_outflow_usd": "0.0000 USD",
        "near_clone_detected": near_clone_flag,
        "selected_clr_vs2": selected_vs2,
        "top_match_ids": [m["id"] for m in matches_out],
        "top_match_distances": [m["aitchison_distance"] for m in matches_out],
    }
    receipt = build_rfc6962_two_leaf_receipt(
        leaf0,
        leaf1,
        prefix=CLR_RECEIPT_PREFIX,
        format_tag=CLR_FORMAT_TAG,
    )

    return {
        "method_transfer_id": "IS-GUNDEM-08:MT-K9-03",
        "dimension": dim,
        "query_clr": rounded_q_clr,
        "query_clr_zero_sum_residual": round(abs(sum(q_clr)), 12),
        "matches": matches_out,
        "selected_clr_vs2": selected_vs2,
        "near_clone_detected": near_clone_flag,
        "receipt": receipt,
        "cash_outflow_usd": "0.0000 USD",
        "currency": "USD",
    }


def process_voice_transcribe_match(req: VoiceTranscribeMatchRequest) -> dict[str, Any]:
    if not isinstance(req.language, str) or req.language not in _ALLOWED_LANGUAGES:
        raise ValueError("UNSUPPORTED_LANGUAGE")

    metering = compute_lock80_metering(
        audio_duration_ms=req.audio_duration_ms,
        compute_ms=req.compute_ms,
        initial_credit_uusd=req.initial_credit_uusd,
        remaining_credit_uusd=req.remaining_credit_uusd,
        bill_credit=req.bill_credit_simulation or req.live_deepgram,
    )
    if metering["lock80_triggered"]:
        raise PermissionError("LOCK80_CREDIT_SHIELD_ACTIVE")

    if req.live_deepgram:
        if not req.audio_base64 or not isinstance(req.audio_base64, str):
            raise ValueError("AUDIO_BASE64_REQUIRED_FOR_LIVE_DEEPGRAM")
        if len(req.audio_base64) > MAX_AUDIO_BASE64_CHARS:
            raise ValueError("AUDIO_BASE64_EXCEEDS_MAX_LENGTH")
        try:
            audio_bytes = base64.b64decode(req.audio_base64, validate=True)
        except Exception as exc:
            raise ValueError("INVALID_AUDIO_BASE64") from exc
        if len(audio_bytes) == 0:
            raise ValueError("EMPTY_AUDIO_BYTES")
        audio_sha = hashlib.sha256(audio_bytes).hexdigest()
        transcript = _transcribe_via_deepgram_live(audio_bytes, req.language)
        provider_mode = "deepgram_nova2_live"
    elif req.transcript_override is not None:
        if not isinstance(req.transcript_override, str):
            raise ValueError("TRANSCRIPT_MUST_BE_STR")
        if len(req.transcript_override) > MAX_TRANSCRIPT_CHARS:
            raise ValueError("TRANSCRIPT_EXCEEDS_MAX_LENGTH")
        transcript = req.transcript_override
        _assert_valid_unicode_text(transcript, "TRANSCRIPT", allow_whitespace_controls=True)
        audio_sha = (
            req.audio_sha256_hex.lower()
            if req.audio_sha256_hex and _HEX64_RE.match(req.audio_sha256_hex.lower())
            else hashlib.sha256(transcript.encode("utf-8")).hexdigest()
        )
        provider_mode = "local_deterministic_transcript"
    elif req.audio_sha256_hex is not None:
        sha_clean = req.audio_sha256_hex.strip().lower()
        if not _HEX64_RE.match(sha_clean):
            raise ValueError("INVALID_AUDIO_SHA256_HEX")
        audio_sha = sha_clean
        idx_a = int(sha_clean[0:2], 16) % len(TASTE_AXES)
        idx_b = int(sha_clean[2:4], 16) % len(TASTE_AXES)
        kw_a = sorted(_AXIS_LEXICON[TASTE_AXES[idx_a]])[0]
        kw_b = sorted(_AXIS_LEXICON[TASTE_AXES[idx_b]])[1]
        transcript = f"voice note {kw_a} {kw_b}"
        provider_mode = "local_deterministic_audio_sha256"
    else:
        raise ValueError("TRANSCRIPT_OR_AUDIO_REQUIRED")

    voice_vec = list(extract_taste_vector_from_transcript(transcript))

    if req.candidate_vectors is not None and len(req.candidate_vectors) > 0:
        all_vecs = [voice_vec] + [list(v) for v in req.candidate_vectors]
        if req.candidate_weights is not None:
            if len(req.candidate_weights) != len(req.candidate_vectors):
                raise ValueError("CANDIDATE_WEIGHTS_LENGTH_MISMATCH")
            all_weights = [1.0] + list(req.candidate_weights)
        else:
            all_weights = [1.0] * len(all_vecs)
    else:
        all_vecs = [voice_vec]
        all_weights = [1.0]

    vendi_res = compute_vendi_score_payload(
        weights=all_weights,
        vectors=all_vecs,
        transcript_excerpt=transcript,
    )

    rounded_voice_vec = [round(x, 6) for x in voice_vec]
    leaf0 = {
        "audio_duration_ms": req.audio_duration_ms,
        "audio_sha256": audio_sha,
        "compute_ms": req.compute_ms,
        "language": req.language,
        "provider_mode": provider_mode,
    }
    leaf1 = {
        "billed_total_uusd": metering["billed_total_uusd"],
        "cash_outflow_usd": metering["cash_outflow_usd"],
        "clone_collapse_detected": vendi_res["clone_collapse_detected"],
        "remaining_after_uusd": metering["remaining_after_uusd"],
        "voice_vector_6d": rounded_voice_vec,
        "vs2": vendi_res["vs2"],
    }
    receipt = build_rfc6962_two_leaf_receipt(leaf0, leaf1)

    return {
        "provider_mode": provider_mode,
        "audio_sha256": audio_sha,
        "transcript": transcript,
        "taste_axes": list(TASTE_AXES),
        "voice_vector_6d": rounded_voice_vec,
        "vendi": vendi_res,
        "metering": metering,
        "receipt": receipt,
        "currency": "USD",
    }


@web_app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "tastetwin-modal-deepgram-v1",
        "version": "1.5.0",
        "modal_sdk_available": "true" if modal is not None else "false",
        "fastapi_available": "true" if _FASTAPI_AVAILABLE else "false",
        "currency": "USD",
    }


@web_app.get("/api/v1/credit/lock80-status")
async def lock80_status(
    initial_credit_uusd: int = DEFAULT_INITIAL_CREDIT_UUSD,
    remaining_credit_uusd: int = DEFAULT_INITIAL_CREDIT_UUSD,
) -> dict[str, Any]:
    try:
        return compute_lock80_metering(
            audio_duration_ms=1_000,
            compute_ms=100,
            initial_credit_uusd=initial_credit_uusd,
            remaining_credit_uusd=remaining_credit_uusd,
            bill_credit=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@web_app.post("/api/v1/taste/vendi-score")
async def vendi_score(req: MatchRequest) -> dict[str, Any]:
    try:
        return compute_vendi_score_payload(
            weights=req.weights,
            vectors=req.vectors,
            transcript_excerpt=req.transcript_excerpt,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@web_app.post("/api/v1/taste/aitchison-clr-match")
async def aitchison_clr_match_endpoint(req: AitchisonClrMatchRequest) -> dict[str, Any]:
    try:
        return compute_aitchison_clr_match(
            query_composition=req.query_composition,
            candidate_compositions=req.candidate_compositions,
            candidate_ids=req.candidate_ids,
            top_k=req.top_k,
            pseudo_count=req.pseudo_count,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@web_app.post("/api/v1/taste/simplex-blend")
async def simplex_blend_endpoint(req: SimplexBlendRequest) -> dict[str, Any]:
    try:
        return optimize_simplex_blend(
            req.catalog,
            max_cost_per_unit_usd=req.max_cost_per_unit_usd,
            exclude_allergens=req.exclude_allergens,
            strict_allergens=req.strict_allergens,
            required_tags=req.required_tags,
            initial_weights=req.initial_weights,
            dilution_ratio_threshold=req.dilution_ratio_threshold,
            min_vs2=req.min_vs2,
            max_iter=req.max_iter,
            include_receipt=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@web_app.post("/api/v1/taste/lopt-coldstart")
async def lopt_coldstart_endpoint(req: LOptColdStartRequest) -> dict[str, Any]:
    try:
        return select_l_optimal_cold_start(
            req.catalog,
            k=req.k,
            lam=req.lam,
            exclude_allergens=req.exclude_allergens,
            strict_allergens=req.strict_allergens,
            required_tags=req.required_tags,
            initial_ids=req.initial_ids,
            suboptimality_ratio_threshold=req.suboptimality_ratio_threshold,
            exact_audit_limit=req.exact_audit_limit,
            include_receipt=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@web_app.post("/api/v1/taste/group-nash-menu")
async def group_nash_menu_endpoint(req: GroupNashMenuRequest) -> dict[str, Any]:
    try:
        return optimize_group_nash_menu(
            req.guests,
            req.catalog,
            req.max_total_budget_usd,
            min_items=req.min_items,
            max_items=req.max_items,
            diversity_lambda=req.diversity_lambda,
            affinity_mode=req.affinity_mode,
            exclude_allergens=req.exclude_allergens,
            exclude_tags=req.exclude_tags,
            required_tags=req.required_tags,
            strict_allergens=req.strict_allergens,
            max_item_price_usd=req.max_item_price_usd,
            dispersion_tau=req.dispersion_tau,
            min_damped_vs2=req.min_damped_vs2,
            exact_audit_max_pool=req.exact_audit_max_pool,
            include_receipt=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@web_app.post("/api/v1/voice/deepgram-transcribe")
async def voice_deepgram_transcribe(req: VoiceTranscribeMatchRequest) -> dict[str, Any]:
    try:
        return process_voice_transcribe_match(req)
    except PermissionError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


if modal is not None:
    app = modal.App("tastetwin-vendi-deepgram-mvp")
    image = modal.Image.debian_slim(python_version="3.11").pip_install(
        "fastapi>=0.110.0",
        "uvicorn>=0.29.0",
        "pydantic>=2.6.0",
    )
    if hasattr(image, "add_local_python_source"):
        image = image.add_local_python_source(
            "tastetwin_simplex_blend",
            "tastetwin_lopt_coldstart",
            "tastetwin_group_nash_menu",
        )

    @app.function(image=image, cpu=1.0, memory=512, timeout=30)
    @modal.asgi_app()
    def fastapi_app():
        return web_app
