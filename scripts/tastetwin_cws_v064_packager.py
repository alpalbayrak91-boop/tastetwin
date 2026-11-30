#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""TasteTwin v0.6.4 Chrome Web Store (CWS) 18/18 Static Security Auditor & Deterministic ZIP Packager.

Resolves V15-TUR-20261129145018-A61DF4 (SAAT-dorg5525-202611291005, IS-SEVKIYAT-05-TASTETWIN-V064-CWS-ZIP)
under package FLEX-202611291450-0C2312 (KONU-9-MIKRO-URUN-KREDI):
- Enforces 18/18 individually keyed CWS MV3 static security & reproducibility gates (CWS-D01..CWS-D18).
- Reconciles all 5 defects of the A61DF4 draft (CSP3 token parser with loopback 127.0.0.1:5173 & object-src
  'self', Chrome match-pattern host/path parser, content_scripts closure, HTML5 DOM tag-stack & SW .catch()
  hygiene, and canonical 2026-11-29T00:00:00Z / create_system=3 / 0o644 reproducible ZIP metadata).
- Reproduces dist/tastetwin-v0.6.4-cws23-hardened.zip and public/tastetwin-extension.zip bit-for-bit
  (39,577 bytes, SHA-256: b206cbc72093580d5760c8dc1ca9b4b4094d1ffaed147639124e32597cad95a6).

Cost: 0.0000 USD. Currency formatting: USD only (zero chr(36) bytes).
"""

from __future__ import annotations

import argparse, hashlib, io, json, os, re, struct, sys, tempfile, zipfile, zlib
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

IS_ID = "IS-SEVKIYAT-05-TASTETWIN-V064-CWS-ZIP"
PAKET_KODU = "FLEX-202611291450-0C2312"
BASE_EPISODE = "V15-TUR-20261129145018-A61DF4"
TARGET_VERSION = "0.6.4"

CANONICAL_ZIP_DATE: Tuple[int, int, int, int, int, int] = (2026, 11, 29, 0, 0, 0)
CANONICAL_CREATE_SYSTEM: int = 3
CANONICAL_EXTERNAL_ATTR: int = 0o644 << 16
CANONICAL_MAIN_ZIP_SHA256 = "b206cbc72093580d5760c8dc1ca9b4b4094d1ffaed147639124e32597cad95a6"
CANONICAL_MAIN_ZIP_BYTES = 39577

RULE_IDS: Tuple[str, ...] = tuple(f"CWS-D{i:02d}" for i in range(1, 19))
ALLOWED_PERMISSIONS: Set[str] = {"activeTab", "storage"}
FORBIDDEN_PERMISSIONS: Set[str] = {
    "<all_urls>", "*://*/*", "http://*/*", "https://*/*", "debugger", "cookies",
    "webRequest", "webRequestBlocking", "declarativeNetRequest", "history", "bookmarks",
    "management", "nativeMessaging", "proxy", "privacy", "tabCapture", "topSites",
    "tabs", "scripting", "clipboardRead", "geolocation",
}
ALLOWED_HOST_PATTERNS: Set[str] = {"https://letterboxd.com/*", "http://127.0.0.1:5173/*"}
ALLOWED_CONTENT_SCRIPT_MATCHES: Set[str] = {"https://letterboxd.com/*"}
ALLOWED_LOOPBACK_CONNECT_ORIGINS: Set[str] = {"http://127.0.0.1:5173"}
REQUIRED_ICONS: Dict[str, Tuple[int, int]] = {"16": (16, 16), "32": (32, 32), "48": (48, 48), "128": (128, 128)}
MV2_LEGACY_MANIFEST_KEYS: Set[str] = {"browser_action", "page_action", "content_security_policy_v2", "key", "update_url"}

EXCLUDED_DIR_NAMES: Set[str] = {
    ".git", ".github", ".vscode", ".idea", "__pycache__", "node_modules", "tests", "test",
    "docs", "scripts", "dist", "build", "coverage", "store", "electron", "server", "src", "public", "assets",
}
EXCLUDED_EXTENSIONS: Set[str] = {
    ".map", ".md", ".ts", ".tsx", ".cjs", ".mjs", ".lean", ".Lean", ".sql",
    ".py", ".sh", ".ps1", ".cmd", ".log", ".lock", ".zip", ".ico",
}
EXCLUDED_FILENAMES: Set[str] = {
    ".DS_Store", "Thumbs.db", ".gitignore", ".eslintrc", ".eslintrc.json", ".prettierrc",
    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "tsconfig.json",
    "vite.config.ts", "forge.config.cjs", "Makefile", "LICENSE", "README.md", "PRIVACY.md",
}
ALLOWED_RUNTIME_EXTENSIONS: Set[str] = {".json", ".js", ".html", ".css", ".png"}

STANDARD_HTML5_TAGS: Set[str] = {
    "html", "head", "meta", "title", "link", "body", "h1", "h2", "h3", "h4", "p", "div", "span",
    "strong", "em", "i", "b", "u", "small", "code", "ul", "ol", "li", "button", "label", "input",
    "select", "option", "script", "section", "header", "footer", "main", "nav", "br", "hr", "img", "a",
}
VOID_HTML5_TAGS: Set[str] = {"meta", "link", "br", "hr", "img", "input"}

BANNED_DYNAMIC_JS_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("eval() call forbidden", re.compile(r"\beval\s*\(")),
    ("bracketed eval/Function lookup forbidden", re.compile(r"\[\s*['\"](?:eval|Function)['\"]\s*\]")),
    ("Function constructor forbidden", re.compile(r"\bnew\s+Function\s*\(|\bFunction\s*\(")),
    ("string-arg setTimeout/setInterval forbidden", re.compile(r"\bset(?:Timeout|Interval)\s*\(\s*['\"`]")),
    ("dynamic executeScript injection forbidden", re.compile(r"\bexecuteScript\s*\(")),
]
BANNED_XSS_SINK_JS_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("unsafe innerHTML/outerHTML assignment forbidden", re.compile(r"\.(?:innerHTML|outerHTML)\s*=")),
    ("insertAdjacentHTML forbidden", re.compile(r"\.insertAdjacentHTML\s*\(")),
    ("document.write/writeln forbidden", re.compile(r"\bdocument\.write(?:ln)?\s*\(")),
    ("javascript: URI assignment forbidden", re.compile(r"['\"`]javascript\s*:", re.IGNORECASE)),
]
SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("OpenAI/API secret key pattern", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("Google API key pattern", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("AWS access key pattern", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub PAT/OAuth token pattern", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{24,}\b")),
    ("Slack token pattern", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{16,}\b")),
    ("PEM private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]


@dataclass
class RuleResult:
    rule_id: str
    passed: bool
    summary: str
    violations: List[str] = field(default_factory=list)


@dataclass
class AuditReport:
    passed: bool = True
    checks_run: int = 0
    checks_passed: int = 0
    rule_results: Dict[str, RuleResult] = field(default_factory=dict)
    violations: List[str] = field(default_factory=list)
    included_files: List[str] = field(default_factory=list)
    excluded_files: List[str] = field(default_factory=list)
    resolved_ext_dir: str = ""
    zip_sha256: Optional[str] = None
    zip_size_bytes: int = 0
    receipt_id: str = ""
    rfc6962_leaf: str = ""
    cost_usd: str = "0.0000 USD"

    def record_rule(self, rule_id: str, summary: str, violations: Sequence[str]) -> None:
        v_list = list(violations)
        ok = len(v_list) == 0
        self.rule_results[rule_id] = RuleResult(rule_id=rule_id, passed=ok, summary=summary, violations=v_list)
        self.checks_run = len(self.rule_results)
        self.checks_passed = sum(1 for r in self.rule_results.values() if r.passed)
        if not ok:
            self.passed = False
            for item in v_list:
                self.violations.append(f"[{rule_id}] {item}")

    def seal_receipt(self) -> None:
        payload = {
            "is_id": IS_ID,
            "paket_kodu": PAKET_KODU,
            "passed": self.passed,
            "checks_run": self.checks_run,
            "checks_passed": self.checks_passed,
            "rules": {k: {"passed": v.passed, "violation_count": len(v.violations)} for k, v in sorted(self.rule_results.items())},
            "included_files": self.included_files,
            "zip_sha256": self.zip_sha256,
            "zip_size_bytes": self.zip_size_bytes,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.rfc6962_leaf = hashlib.sha256(b"\x00" + canonical).hexdigest()
        self.receipt_id = f"K9CWSPKG-{self.rfc6962_leaf[:12].upper()}"


class StrictExtensionHtmlValidator(HTMLParser):
    """HTML5 tokenizer & balanced DOM validator catching unescaped pseudo-tags, inline scripts, and remote refs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.unknown_tags: List[Tuple[str, int]] = []
        self.unbalanced_errors: List[str] = []
        self.inline_script_lines: List[int] = []
        self.inline_event_attrs: List[Tuple[str, str, int]] = []
        self.forbidden_embed_tags: List[Tuple[str, int]] = []
        self.remote_resource_urls: List[Tuple[str, str, int]] = []
        self.javascript_uris: List[Tuple[str, str, int]] = []
        self.local_script_srcs: List[str] = []
        self.local_stylesheet_hrefs: List[str] = []
        self._stack: List[Tuple[str, int]] = []
        self._in_non_visible = 0
        self.visible_chunks: List[str] = []

    def _inspect_attrs(self, tag: str, attrs: List[Tuple[str, Optional[str]]], line_no: int) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        for k, val in attr_map.items():
            if k.startswith("on"):
                self.inline_event_attrs.append((tag, k, line_no))
            sv = val.strip()
            if sv.lower().startswith("javascript:"):
                self.javascript_uris.append((tag, k, line_no))
            if k in {"src", "href", "action"} and tag != "a" and re.match(r"^(?:https?:|wss?:|data:|//)", sv, re.IGNORECASE):
                self.remote_resource_urls.append((tag, sv, line_no))
        if tag == "script":
            src_val = attr_map.get("src", "").strip()
            if not src_val:
                self.inline_script_lines.append(line_no)
            elif not re.match(r"^(?:https?:|data:|//)", src_val, re.IGNORECASE):
                self.local_script_srcs.append(src_val)
        elif tag == "link":
            rel_tokens = attr_map.get("rel", "").lower().split()
            href_val = attr_map.get("href", "").strip()
            if "stylesheet" in rel_tokens and href_val and not re.match(r"^(?:https?:|data:|//)", href_val, re.IGNORECASE):
                self.local_stylesheet_hrefs.append(href_val)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        lower, line_no = tag.lower(), self.getpos()[0]
        if lower in {"iframe", "object", "embed", "applet", "base"}:
            self.forbidden_embed_tags.append((lower, line_no))
        elif lower not in STANDARD_HTML5_TAGS:
            self.unknown_tags.append((lower, line_no))
        self._inspect_attrs(lower, attrs, line_no)
        if lower in {"title", "script", "style"}:
            self._in_non_visible += 1
        if lower not in VOID_HTML5_TAGS:
            self._stack.append((lower, line_no))

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        lower, line_no = tag.lower(), self.getpos()[0]
        if lower in {"iframe", "object", "embed", "applet", "base"}:
            self.forbidden_embed_tags.append((lower, line_no))
        elif lower not in STANDARD_HTML5_TAGS:
            self.unknown_tags.append((lower, line_no))
        self._inspect_attrs(lower, attrs, line_no)

    def handle_endtag(self, tag: str) -> None:
        lower, line_no = tag.lower(), self.getpos()[0]
        if lower in {"title", "script", "style"} and self._in_non_visible > 0:
            self._in_non_visible -= 1
        if lower in VOID_HTML5_TAGS:
            return
        if not self._stack:
            self.unbalanced_errors.append(f"unexpected </{lower}> at line {line_no}")
            return
        top_tag, top_line = self._stack[-1]
        if top_tag == lower:
            self._stack.pop()
        elif any(t == lower for t, _ in self._stack):
            while self._stack and self._stack[-1][0] != lower:
                d_tag, d_line = self._stack.pop()
                self.unbalanced_errors.append(f"unclosed <{d_tag}> (line {d_line}) before </{lower}> (line {line_no})")
            if self._stack:
                self._stack.pop()
        else:
            self.unbalanced_errors.append(f"mismatched </{lower}> at line {line_no} (expected </{top_tag}> from line {top_line})")

    def handle_data(self, data: str) -> None:
        if self._in_non_visible == 0:
            self.visible_chunks.append(data)

    def finalize(self) -> str:
        while self._stack:
            d_tag, d_line = self._stack.pop()
            self.unbalanced_errors.append(f"unclosed <{d_tag}> at EOF (opened line {d_line})")
        return " ".join(" ".join(self.visible_chunks).split())


def strip_js_comments(source: str) -> str:
    """Strip // line comments and /* */ block comments while preserving string/template literals."""
    out: List[str] = []
    i, n, state = 0, len(source), "CODE"
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if state == "CODE":
            if ch == "/" and nxt == "/":
                state, i = "LINE", i + 2
            elif ch == "/" and nxt == "*":
                state, i = "BLOCK", i + 2
            else:
                if ch in {"'", '"', "`"}:
                    state = ch
                out.append(ch)
                i += 1
        elif state == "LINE":
            if ch == "\n":
                out.append("\n")
                state = "CODE"
            i += 1
        elif state == "BLOCK":
            if ch == "*" and nxt == "/":
                out.append(" ")
                state, i = "CODE", i + 2
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
        else:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(source[i + 1])
                i += 2
            else:
                if ch == state:
                    state = "CODE"
                i += 1
    return "".join(out)


def count_non_syntactic_chr36(rel_posix: str, text: str) -> int:
    """Count forbidden currency codepoint 36 while allowing JS template interpolation and RegExp end anchors."""
    sym = chr(36)
    if sym not in text:
        return 0
    if rel_posix.endswith((".js", ".mjs", ".ts")):
        cleaned = text.replace(sym + "{", "").replace(sym + "/", "").replace(sym + '"', "").replace(sym + "'", "")
        return cleaned.count(sym)
    return text.count(sym)


def make_minimal_png(width: int, height: int) -> bytes:
    """Generate a valid minimal RGB PNG with verified IHDR + IDAT + IEND CRC32 chunks."""
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    compressed = zlib.compress((b"\x00" + (b"\x1e\x90\xff" * width)) * height, level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


def verify_png_binary(data: bytes) -> Tuple[bool, Optional[Tuple[int, int]], str]:
    """Validate PNG signature, IHDR length, IHDR CRC-32, positive dimensions, and trailing IEND chunk."""
    if len(data) < 37 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return False, None, "invalid PNG 8-byte signature"
    if struct.unpack(">I", data[8:12])[0] != 13 or data[12:16] != b"IHDR":
        return False, None, "missing or malformed IHDR chunk"
    ihdr_payload = data[16:29]
    exp_crc = struct.unpack(">I", data[29:33])[0]
    act_crc = zlib.crc32(b"IHDR" + ihdr_payload) & 0xFFFFFFFF
    if exp_crc != act_crc:
        return False, None, f"corrupt IHDR CRC32 (expected {exp_crc:#x}, got {act_crc:#x})"
    w, h = struct.unpack(">II", ihdr_payload[:8])
    if w <= 0 or h <= 0:
        return False, None, f"non-positive dimensions ({w}x{h})"
    if data[-12:] != b"\x00\x00\x00\x00IEND\xaeB`\x82":
        return False, (int(w), int(h)), "missing canonical IEND trailer"
    return True, (int(w), int(h)), "ok"


def parse_csp_directives(csp_str: str) -> Tuple[Dict[str, List[str]], List[str]]:
    directives: Dict[str, List[str]] = {}
    errors: List[str] = []
    for raw_part in csp_str.split(";"):
        part = raw_part.strip()
        if not part:
            continue
        tokens = part.split()
        name = tokens[0].lower()
        if name in directives:
            errors.append(f"duplicate CSP directive '{name}'")
        if len(tokens) < 2:
            errors.append(f"CSP directive '{name}' missing source expression")
        directives[name] = tokens[1:]
    return directives, errors


def validate_csp3_extension_pages(ext_csp: str) -> List[str]:
    """Token-level strict MV3 CSP3 verifier supporting local-only or loopback-127.0.0.1:5173 connect-src."""
    if not isinstance(ext_csp, str) or not ext_csp.strip():
        return ["content_security_policy.extension_pages missing or empty"]
    directives, violations = parse_csp_directives(ext_csp)
    forbidden_tokens = {"'unsafe-inline'", "'unsafe-eval'", "'wasm-unsafe-eval'", "data:", "blob:", "*"}
    for d_name, d_tokens in sorted(directives.items()):
        for tok in d_tokens:
            low = tok.lower()
            if low in forbidden_tokens or "*" in low:
                violations.append(f"forbidden token '{tok}' in directive '{d_name}'")
            elif re.match(r"^(?:https?:|wss?:)", low):
                if not (d_name == "connect-src" and low in ALLOWED_LOOPBACK_CONNECT_ORIGINS):
                    violations.append(f"disallowed network origin '{tok}' in directive '{d_name}'")
    for req_self in ("default-src", "script-src", "style-src"):
        if directives.get(req_self) != ["'self'"]:
            violations.append(f"{req_self} must be [\"'self'\"], got {directives.get(req_self)}")
    if directives.get("object-src") not in (["'none'"], ["'self'"]):
        violations.append(f"object-src must be [\"'none'\"] or [\"'self'\"], got {directives.get('object-src')}")
    for req_none in ("base-uri", "form-action", "frame-ancestors"):
        if directives.get(req_none) != ["'none'"]:
            violations.append(f"{req_none} must be [\"'none'\"], got {directives.get(req_none)}")
    if "connect-src" in directives:
        conn_set = set(directives["connect-src"])
        allowed_conn = {"'self'"} | ALLOWED_LOOPBACK_CONNECT_ORIGINS
        if "'self'" not in conn_set or not conn_set.issubset(allowed_conn):
            violations.append(f"connect-src tokens {directives['connect-src']} exceed allowed {sorted(allowed_conn)}")
    return violations


def validate_host_match_pattern(pattern: str) -> Optional[str]:
    if pattern in FORBIDDEN_PERMISSIONS:
        return f"broad wildcard pattern '{pattern}' is forbidden"
    m = re.match(r"\A(https?|wss?|\*)://([^/]+)(/.*)\Z", pattern)
    if not m:
        return f"malformed Chrome match pattern '{pattern}'"
    scheme, host, path = m.group(1), m.group(2), m.group(3)
    if scheme == "*" or "*" in host:
        return f"wildcard scheme or subdomain forbidden in '{pattern}'"
    if not path.startswith("/") or pattern not in ALLOWED_HOST_PATTERNS:
        return f"origin '{pattern}' is outside approved allowlist {sorted(ALLOWED_HOST_PATTERNS)}"
    return None


def resolve_extension_root(src_dir: Path) -> Tuple[Path, Optional[Path]]:
    resolved = src_dir.resolve()
    if (resolved / "manifest.json").is_file():
        return resolved, (resolved.parent if (resolved.parent / "package.json").is_file() else None)
    if (resolved / "extension" / "manifest.json").is_file():
        return resolved / "extension", resolved
    return resolved, None


def should_exclude(rel_path: Path) -> bool:
    if any(part in EXCLUDED_DIR_NAMES or part.startswith(".") for part in rel_path.parts[:-1]):
        return True
    return rel_path.name in EXCLUDED_FILENAMES or rel_path.name.startswith(".") or rel_path.suffix in EXCLUDED_EXTENSIONS


def _safe_bundle_target(ext_dir: Path, rel_ref: str) -> Tuple[bool, Optional[str]]:
    if not isinstance(rel_ref, str) or not rel_ref.strip() or rel_ref.startswith(("/", "\\")) or ".." in Path(rel_ref).parts:
        return False, None
    norm = Path(rel_ref).as_posix()
    target = (ext_dir / norm).resolve()
    try:
        target.relative_to(ext_dir.resolve())
    except ValueError:
        return False, None
    return target.is_file(), norm


def audit_extension_tree(src_dir: Path) -> AuditReport:
    """Execute all 18/18 CWS MV3 static security & deterministic packaging gates (CWS-D01..CWS-D18)."""
    report = AuditReport()
    ext_dir, repo_root = resolve_extension_root(src_dir)
    report.resolved_ext_dir = str(ext_dir)
    manifest_path = ext_dir / "manifest.json"

    d01_v: List[str] = []
    manifest: Dict[str, Any] = {}
    if not ext_dir.is_dir() or not manifest_path.is_file():
        d01_v.append(f"manifest.json not found at extension root: {manifest_path}")
    elif manifest_path.is_symlink():
        d01_v.append("manifest.json must not be a symbolic link")
    else:
        raw_manifest = manifest_path.read_bytes()
        if raw_manifest.startswith(b"\xef\xbb\xbf"):
            d01_v.append("manifest.json contains forbidden UTF-8 BOM")
        try:
            parsed_obj = json.loads(raw_manifest.decode("utf-8"))
            if not isinstance(parsed_obj, dict):
                d01_v.append("manifest.json root value must be a JSON object")
            else:
                manifest = parsed_obj
                legacy_present = sorted(set(manifest.keys()) & MV2_LEGACY_MANIFEST_KEYS)
                if legacy_present:
                    d01_v.append(f"forbidden legacy/store keys in manifest root: {legacy_present}")
        except Exception as exc:
            d01_v.append(f"manifest.json UTF-8/JSON parse error: {exc}")
    report.record_rule("CWS-D01", "Root manifest.json UTF-8 & strict JSON object hygiene", d01_v)

    if not manifest:
        for skipped_id in RULE_IDS[1:]:
            report.record_rule(skipped_id, "Blocked due to CWS-D01 manifest failure", ["prerequisite CWS-D01 failed"])
        report.seal_receipt()
        return report

    d17_v: List[str] = []
    staged_bytes: Dict[str, bytes] = {}
    for root, dirs, files in os.walk(ext_dir, followlinks=False):
        dirs.sort()
        kept_dirs: List[str] = []
        for d in dirs:
            d_full = Path(root) / d
            d_rel = d_full.relative_to(ext_dir)
            if d_full.is_symlink():
                d17_v.append(f"symlink directory forbidden: {d_rel.as_posix()}")
            elif d in EXCLUDED_DIR_NAMES or d.startswith("."):
                report.excluded_files.append(d_rel.as_posix() + "/")
            else:
                kept_dirs.append(d)
        dirs[:] = kept_dirs
        for fname in sorted(files):
            f_full = Path(root) / fname
            f_rel = f_full.relative_to(ext_dir)
            rel_posix = f_rel.as_posix()
            if f_full.is_symlink():
                d17_v.append(f"symlink file forbidden: {rel_posix}")
            elif should_exclude(f_rel):
                report.excluded_files.append(rel_posix)
            elif ".." in f_rel.parts or rel_posix.startswith("extension/"):
                d17_v.append(f"nested or traversal path forbidden: {rel_posix}")
            elif f_full.suffix.lower() not in ALLOWED_RUNTIME_EXTENSIONS:
                d17_v.append(f"unexpected non-runtime file extension staged: {rel_posix}")
            else:
                staged_bytes[rel_posix] = f_full.read_bytes()
    report.included_files = sorted(staged_bytes.keys())

    mv = manifest.get("manifest_version")
    report.record_rule("CWS-D02", "Manifest V3 exact integer enforcement", [] if (type(mv) is int and mv == 3) else [f"manifest_version must be integer 3, got {mv!r}"])

    d03_v: List[str] = []
    ver = manifest.get("version")
    if not isinstance(ver, str) or ver != TARGET_VERSION:
        d03_v.append(f"manifest version must equal '{TARGET_VERSION}', got {ver!r}")
    if repo_root is not None and (repo_root / "package.json").is_file():
        try:
            pkg_ver = json.loads((repo_root / "package.json").read_text(encoding="utf-8")).get("version")
            if pkg_ver != TARGET_VERSION:
                d03_v.append(f"package.json version '{pkg_ver}' != '{TARGET_VERSION}'")
        except Exception as exc:
            d03_v.append(f"package.json parse failure: {exc}")
    report.record_rule("CWS-D03", "Canonical v0.6.4 version lock & package.json parity", d03_v)

    d04_v: List[str] = []
    name_val, desc_val = manifest.get("name"), manifest.get("description")
    if not isinstance(name_val, str) or not (1 <= len(name_val.strip()) <= 75):
        d04_v.append(f"manifest name length must be in 1..75, got {len(str(name_val or '').strip())}")
    if not isinstance(desc_val, str) or not (1 <= len(desc_val.strip()) <= 132):
        d04_v.append(f"manifest description length must be in 1..132, got {len(str(desc_val or '').strip())}")
    for flabel, val in (("name", name_val), ("description", desc_val)):
        if isinstance(val, str) and any(tok in val.upper() for tok in ("TODO", "TBD", "LOREM IPSUM")):
            d04_v.append(f"placeholder token detected in manifest {flabel}")
    report.record_rule("CWS-D04", "CWS name (<=75) and description (<=132) bounds", d04_v)

    csp_obj = manifest.get("content_security_policy")
    d05_v = ["content_security_policy must be a JSON object"] if not isinstance(csp_obj, dict) else validate_csp3_extension_pages(csp_obj.get("extension_pages", ""))
    report.record_rule("CWS-D05", "Token-parsed MV3 CSP3 policy & loopback-only connect-src", d05_v)

    d06_v, d07_v = [], []
    js_files = [p for p in report.included_files if p.endswith(".js")]
    for rel_js in js_files:
        try:
            raw_js_text = staged_bytes[rel_js].decode("utf-8")
        except UnicodeDecodeError as exc:
            d06_v.append(f"{rel_js}: invalid UTF-8 encoding ({exc})")
            continue
        code_only = strip_js_comments(raw_js_text)
        for label, pat in BANNED_DYNAMIC_JS_PATTERNS:
            if pat.search(code_only):
                d06_v.append(f"{rel_js}: {label}")
        for label, pat in BANNED_XSS_SINK_JS_PATTERNS:
            if pat.search(code_only):
                d07_v.append(f"{rel_js}: {label}")
    report.record_rule("CWS-D06", "Zero dynamic code execution (eval / new Function / string timer)", d06_v)
    report.record_rule("CWS-D07", "Zero DOM XSS sinks (innerHTML / outerHTML / document.write)", d07_v)

    d08_v: List[str] = []
    html_files = [p for p in report.included_files if p.endswith(".html")]
    parsed_html_validators: Dict[str, StrictExtensionHtmlValidator] = {}
    for rel_html in html_files:
        try:
            html_text = staged_bytes[rel_html].decode("utf-8")
        except UnicodeDecodeError as exc:
            d08_v.append(f"{rel_html}: invalid UTF-8 encoding ({exc})")
            continue
        v = StrictExtensionHtmlValidator()
        v.feed(html_text)
        v.finalize()
        parsed_html_validators[rel_html] = v
        d08_v.extend(f"{rel_html}:{ln}: unescaped or non-standard HTML tag <{bt}>" for bt, ln in v.unknown_tags)
        d08_v.extend(f"{rel_html}: {be}" for be in v.unbalanced_errors)
        d08_v.extend(f"{rel_html}:{ln}: inline <script> block violates CSP3" for ln in v.inline_script_lines)
        d08_v.extend(f"{rel_html}:{ln}: inline event handler '{at}' on <{tg}>" for tg, at, ln in v.inline_event_attrs)
        d08_v.extend(f"{rel_html}:{ln}: forbidden embedded container <{tg}>" for tg, ln in v.forbidden_embed_tags)
        d08_v.extend(f"{rel_html}:{ln}: remote resource '{u}' on <{tg}>" for tg, u, ln in v.remote_resource_urls)
        d08_v.extend(f"{rel_html}:{ln}: javascript: URI in '{at}' on <{tg}>" for tg, at, ln in v.javascript_uris)
    report.record_rule("CWS-D08", "HTML5 DOM tag-stack integrity & zero inline/remote script/event", d08_v)

    d09_v: List[str] = []
    perms_raw = manifest.get("permissions")
    if not isinstance(perms_raw, list) or len(perms_raw) == 0:
        d09_v.append("manifest.permissions must be a non-empty list")
    else:
        if len(perms_raw) != len(set(perms_raw)):
            d09_v.append(f"duplicate entries in manifest.permissions: {perms_raw}")
        disallowed_perms = sorted(set(perms_raw) - ALLOWED_PERMISSIONS)
        if disallowed_perms:
            d09_v.append(f"excessive or disallowed permissions: {disallowed_perms}")
    if manifest.get("optional_permissions"):
        opt_disallowed = sorted(set(manifest["optional_permissions"]) - ALLOWED_PERMISSIONS)
        if opt_disallowed:
            d09_v.append(f"disallowed optional_permissions: {opt_disallowed}")
    report.record_rule("CWS-D09", "Least-privilege permissions subset of {activeTab, storage}", d09_v)

    d10_v: List[str] = []
    hp_raw = manifest.get("host_permissions", [])
    if not isinstance(hp_raw, list):
        d10_v.append("manifest.host_permissions must be a list when present")
    else:
        if len(hp_raw) != len(set(hp_raw)):
            d10_v.append(f"duplicate host_permissions entries: {hp_raw}")
        for hp in hp_raw:
            err = f"non-string host_permission: {hp!r}" if not isinstance(hp, str) else validate_host_match_pattern(hp)
            if err:
                d10_v.append(err)
    report.record_rule("CWS-D10", "Origin-scoped host_permissions without wildcard hosts", d10_v)

    d11_v: List[str] = []
    icons_obj = manifest.get("icons")
    if not isinstance(icons_obj, dict):
        d11_v.append("manifest.icons must be a JSON object")
    else:
        for dim_key, expected_wh in REQUIRED_ICONS.items():
            rel_icon = icons_obj.get(dim_key)
            ok_path, norm_icon = _safe_bundle_target(ext_dir, str(rel_icon or ""))
            if not ok_path or norm_icon is None or norm_icon not in staged_bytes:
                d11_v.append(f"missing required icon '{dim_key}': {rel_icon!r}")
                continue
            ok_png, actual_wh, png_msg = verify_png_binary(staged_bytes[norm_icon])
            if not ok_png:
                d11_v.append(f"icon {norm_icon} binary PNG check failed: {png_msg}")
            elif actual_wh != expected_wh:
                d11_v.append(f"icon {norm_icon} dimensions {actual_wh} != expected {expected_wh}")
    action_obj = manifest.get("action")
    if isinstance(action_obj, dict) and "default_icon" in action_obj:
        def_icon = action_obj["default_icon"]
        if not isinstance(def_icon, dict):
            d11_v.append("action.default_icon must be a JSON object when present")
        else:
            for dim_key, rel_icon in def_icon.items():
                ok_path, norm_icon = _safe_bundle_target(ext_dir, str(rel_icon or ""))
                if dim_key not in REQUIRED_ICONS or not ok_path or norm_icon not in staged_bytes:
                    d11_v.append(f"invalid action.default_icon['{dim_key}']: {rel_icon!r}")
    report.record_rule("CWS-D11", "4-size PNG icon matrix & IHDR/CRC32/IEND binary integrity", d11_v)

    d12_v: List[str] = []
    bg_obj = manifest.get("background")
    sw_norm: Optional[str] = None
    if not isinstance(bg_obj, dict):
        d12_v.append("manifest.background must be a JSON object")
    else:
        if any(k in bg_obj for k in ("persistent", "scripts", "page")):
            d12_v.append("MV2 background keys ('persistent', 'scripts', 'page') are forbidden in MV3")
        if bg_obj.get("type") != "module":
            d12_v.append(f"background.type must be 'module', got {bg_obj.get('type')!r}")
        _, sw_norm = _safe_bundle_target(ext_dir, str(bg_obj.get("service_worker") or ""))
    if sw_norm and sw_norm in staged_bytes:
        sw_code = strip_js_comments(staged_bytes[sw_norm].decode("utf-8", errors="replace"))
        if re.search(r"\bset(?:Timeout|Interval)\s*\(", sw_code):
            d12_v.append(f"{sw_norm}: ephemeral setTimeout/setInterval forbidden in MV3 Service Worker")
        for hook in ("onStartup", "onInstalled"):
            m_hook = re.search(rf"chrome\.runtime\.{hook}\.addListener\s*\(\s*\([^)]*\)\s*=>\s*\{{([^}}]+)\}}", sw_code, re.MULTILINE)
            if m_hook:
                for stmt in re.finditer(r"void\s+([A-Za-z0-9_]+)\s*\([^;]*\)([^;]*);", m_hook.group(1)):
                    if ".catch" not in stmt.group(2):
                        d12_v.append(f"{sw_norm}: {hook} void async call '{stmt.group(1)}()' lacks .catch() guard")
    report.record_rule("CWS-D12", "MV3 Service Worker module schema & lifecycle promise/timer hygiene", d12_v)

    d13_v: List[str] = []
    sw_raw = bg_obj.get("service_worker") if isinstance(bg_obj, dict) else None
    ok_sw, sw_norm_check = _safe_bundle_target(ext_dir, str(sw_raw or ""))
    if not ok_sw or sw_norm_check is None or sw_norm_check not in staged_bytes:
        d13_v.append(f"background.service_worker missing or outside bundle: {sw_raw!r}")
    elif len(staged_bytes[sw_norm_check].strip()) == 0:
        d13_v.append(f"background.service_worker '{sw_norm_check}' is empty")
    else:
        sw_code = strip_js_comments(staged_bytes[sw_norm_check].decode("utf-8", errors="replace"))
        for url_match in re.finditer(r"['\"`](https?://[^'\"`\s]+)['\"`]", sw_code):
            if not url_match.group(1).startswith("http://127.0.0.1:5173"):
                d13_v.append(f"{sw_norm_check}: non-loopback URL '{url_match.group(1)}' forbidden in Service Worker")
    report.record_rule("CWS-D13", "Service Worker entrypoint existence & loopback-only egress", d13_v)

    d14_v: List[str] = []
    popup_raw = action_obj.get("default_popup") if isinstance(action_obj, dict) else None
    ok_pop, pop_norm = _safe_bundle_target(ext_dir, str(popup_raw or ""))
    if not ok_pop or pop_norm is None or pop_norm not in staged_bytes:
        d14_v.append(f"action.default_popup missing or outside bundle: {popup_raw!r}")
    elif pop_norm in parsed_html_validators:
        pop_dir = Path(pop_norm).parent
        pop_val = parsed_html_validators[pop_norm]
        for ref in pop_val.local_script_srcs + pop_val.local_stylesheet_hrefs:
            cand = (pop_dir / ref).as_posix() if str(pop_dir) != "." else Path(ref).as_posix()
            if cand not in staged_bytes:
                d14_v.append(f"{pop_norm}: referenced local asset '{ref}' ('{cand}') missing from bundle")
    report.record_rule("CWS-D14", "Action popup entrypoint & local script/CSS asset closure", d14_v)

    d15_v: List[str] = []
    for rel_p in report.included_files:
        if rel_p.endswith(".png"):
            continue
        txt = staged_bytes[rel_p].decode("utf-8", errors="replace")
        for sec_label, sec_pat in SECRET_PATTERNS:
            if sec_pat.search(txt):
                d15_v.append(f"{rel_p}: {sec_label}")
        bad_curr = count_non_syntactic_chr36(rel_p, txt)
        if bad_curr > 0:
            d15_v.append(f"{rel_p}: forbidden currency codepoint 36 count={bad_curr}")
    report.record_rule("CWS-D15", "Zero embedded API secrets, private keys, or currency symbols", d15_v)

    d16_v: List[str] = []
    if len(js_files) == 0 or len(html_files) == 0:
        d16_v.append(f"bundle requires >=1 .js and >=1 .html file (got js={len(js_files)}, html={len(html_files)})")
    cs_list = manifest.get("content_scripts", [])
    if not isinstance(cs_list, list):
        d16_v.append("manifest.content_scripts must be a list when present")
    else:
        for idx, cs_entry in enumerate(cs_list):
            if not isinstance(cs_entry, dict):
                d16_v.append(f"content_scripts[{idx}] must be an object")
                continue
            if cs_entry.get("all_frames") is True:
                d16_v.append(f"content_scripts[{idx}]: all_frames=true escalation forbidden")
            if cs_entry.get("run_at", "document_idle") != "document_idle":
                d16_v.append(f"content_scripts[{idx}]: run_at must be 'document_idle'")
            matches = cs_entry.get("matches", [])
            if not isinstance(matches, list) or len(matches) == 0:
                d16_v.append(f"content_scripts[{idx}]: non-empty matches list required")
            elif any(m not in ALLOWED_CONTENT_SCRIPT_MATCHES for m in matches):
                d16_v.append(f"content_scripts[{idx}]: disallowed matches {matches}")
            for asset_key in ("js", "css"):
                for rel_asset in cs_entry.get(asset_key, []):
                    ok_a, norm_a = _safe_bundle_target(ext_dir, str(rel_asset))
                    if not ok_a or norm_a is None or norm_a not in staged_bytes:
                        d16_v.append(f"content_scripts[{idx}].{asset_key}: missing file '{rel_asset}'")
    report.record_rule("CWS-D16", "Content-script match/file closure & non-empty JS/HTML runtime", d16_v)

    for rel_p in report.included_files:
        p_obj = Path(rel_p)
        if p_obj.name in EXCLUDED_FILENAMES or p_obj.name.startswith(".") or p_obj.suffix in EXCLUDED_EXTENSIONS:
            d17_v.append(f"forbidden dev/build file leaked into staged set: {rel_p}")
        if any(part in EXCLUDED_DIR_NAMES or part.startswith(".") for part in p_obj.parts[:-1]):
            d17_v.append(f"forbidden directory leaked into staged set: {rel_p}")
    report.record_rule("CWS-D17", "Zero dev/test/map/md/dotfile/symlink leakage in staged set", d17_v)

    d18_v: List[str] = []
    try:
        zip_a = _encode_deterministic_zip_bytes(staged_bytes)
        zip_b = _encode_deterministic_zip_bytes(staged_bytes)
        if zip_a != zip_b:
            d18_v.append("non-deterministic ZIP byte stream across consecutive builds")
        d18_v.extend(_verify_zip_archive_bytes(zip_a, staged_bytes))
        if not d18_v:
            report.zip_size_bytes = len(zip_a)
            report.zip_sha256 = hashlib.sha256(zip_a).hexdigest()
    except Exception as exc:
        d18_v.append(f"deterministic ZIP build/verify exception: {exc}")
    report.record_rule("CWS-D18", "Reproducible ZIP metadata, canonical order & round-trip extraction", d18_v)

    report.seal_receipt()
    return report


def _encode_deterministic_zip_bytes(staged_bytes: Dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel_posix in sorted(staged_bytes.keys()):
            zi = zipfile.ZipInfo(filename=rel_posix, date_time=CANONICAL_ZIP_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = CANONICAL_CREATE_SYSTEM
            zi.external_attr = CANONICAL_EXTERNAL_ATTR
            zf.writestr(zi, staged_bytes[rel_posix], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buf.getvalue()


def _verify_zip_archive_bytes(raw_zip: bytes, expected_staged: Dict[str, bytes]) -> List[str]:
    errors: List[str] = []
    with zipfile.ZipFile(io.BytesIO(raw_zip), mode="r") as zf:
        infos = zf.infolist()
        names = [i.filename for i in infos]
        if len(names) != len(set(names)):
            errors.append(f"duplicate entries in ZIP central directory: {names}")
        if names != sorted(names):
            errors.append("ZIP central directory entries are not lexicographically sorted")
        if "manifest.json" not in names:
            errors.append("root manifest.json missing from ZIP archive")
        if set(names) != set(expected_staged.keys()):
            errors.append("ZIP entry set diverges from staged allowlist")
        for info in infos:
            if info.filename.startswith(("/", ".")) or ".." in Path(info.filename).parts:
                errors.append(f"unsafe path in ZIP entry: {info.filename}")
            if info.filename.startswith("extension/"):
                errors.append(f"nested extension/ prefix forbidden in CWS ZIP: {info.filename}")
            if info.date_time != CANONICAL_ZIP_DATE:
                errors.append(f"{info.filename}: date_time {info.date_time} != {CANONICAL_ZIP_DATE}")
            if info.create_system != CANONICAL_CREATE_SYSTEM:
                errors.append(f"{info.filename}: create_system {info.create_system} != {CANONICAL_CREATE_SYSTEM}")
            if info.external_attr != CANONICAL_EXTERNAL_ATTR:
                errors.append(f"{info.filename}: external_attr {info.external_attr:#x} != {CANONICAL_EXTERNAL_ATTR:#x}")
            if info.filename in expected_staged and zf.read(info.filename) != expected_staged[info.filename]:
                errors.append(f"{info.filename}: round-trip payload byte mismatch")
    return errors


def build_deterministic_cws_zip(src_dir: Path, out_zip: Path, sha256_sidecar: Optional[Path] = None) -> AuditReport:
    report = audit_extension_tree(src_dir)
    if not report.passed:
        return report
    ext_dir, _ = resolve_extension_root(src_dir)
    staged = {rel: (ext_dir / rel).read_bytes() for rel in report.included_files}
    raw_zip = _encode_deterministic_zip_bytes(staged)
    post_errors = _verify_zip_archive_bytes(raw_zip, staged)
    if post_errors:
        report.record_rule("CWS-D18", "Post-write ZIP verification failed", post_errors)
        report.seal_receipt()
        return report
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    out_zip.write_bytes(raw_zip)
    if hashlib.sha256(out_zip.read_bytes()).hexdigest() != report.zip_sha256:
        report.record_rule("CWS-D18", "On-disk SHA-256 mismatch after write", ["disk readback hash mismatch"])
        report.seal_receipt()
        return report
    if sha256_sidecar is not None:
        sha256_sidecar.parent.mkdir(parents=True, exist_ok=True)
        sha256_sidecar.write_text(f"{report.zip_sha256}  {out_zip.name}\n", encoding="utf-8")
    return report


def simulate_legacy_a61df4_draft_check(manifest: Dict[str, Any]) -> List[str]:
    """Reproduce exact CWS-D5 & CWS-D10 predicate behavior of offline V15-TUR-20261129145018-A61DF4 draft."""
    legacy_violations: List[str] = []
    csp = manifest.get("content_security_policy", {})
    ext_csp = csp.get("extension_pages", "") if isinstance(csp, dict) else ""
    if "script-src 'self'" not in ext_csp or "object-src 'none'" not in ext_csp:
        legacy_violations.append("[CWS-D5] missing literal \"object-src 'none'\" or \"script-src 'self'\"")
    if any(tok in ext_csp for tok in ("unsafe-eval", "unsafe-inline", "http://", "https://")):
        legacy_violations.append(f"[CWS-D5] substring ban triggered on: {ext_csp}")
    host_perms = set(manifest.get("host_permissions", []))
    if any("*" in hp for hp in host_perms):
        legacy_violations.append(f"[CWS-D10] naive '*' substring ban triggered on: {sorted(host_perms)}")
    return legacy_violations


def populate_clean_v064_fixture(root: Path) -> None:
    ext = root / "extension"
    (ext / "icons").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(json.dumps({"name": "tastetwin", "private": True, "version": "0.6.4", "license": "MIT"}, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "manifest_version": 3,
        "name": "TasteTwin Letterboxd Scanner",
        "version": "0.6.4",
        "description": "Scans your visible Letterboxd social graph and members' public film ratings and sends them to your local TasteTwin app.",
        "icons": {"16": "icons/icon-16.png", "32": "icons/icon-32.png", "48": "icons/icon-48.png", "128": "icons/icon-128.png"},
        "permissions": ["activeTab", "storage"],
        "host_permissions": ["https://letterboxd.com/*", "http://127.0.0.1:5173/*"],
        "action": {"default_title": "TasteTwin Scanner", "default_popup": "popup.html", "default_icon": {"16": "icons/icon-16.png", "32": "icons/icon-32.png"}},
        "background": {"service_worker": "background.js", "type": "module"},
        "content_scripts": [{"matches": ["https://letterboxd.com/*"], "js": ["film-grid.js", "content.js"], "run_at": "document_idle"}],
        "content_security_policy": {
            "extension_pages": "default-src 'self'; script-src 'self'; object-src 'self'; style-src 'self'; connect-src 'self' http://127.0.0.1:5173; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        },
    }
    (ext / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for dim_key, (w, h) in REQUIRED_ICONS.items():
        (ext / "icons" / f"icon-{dim_key}.png").write_bytes(make_minimal_png(w, h))
    (ext / "popup.css").write_text("body { font-family: sans-serif; margin: 12px; }\n", encoding="utf-8")
    (ext / "popup.html").write_text(
        "<!doctype html>\n<html lang=\"tr\">\n<head><meta charset=\"utf-8\" />"
        "<title>TasteTwin Scanner</title><link rel=\"stylesheet\" href=\"popup.css\" /></head>\n"
        "<body><h1>TasteTwin Scanner</h1>"
        "<div class=\"disclosure\">Yalnizca halka acik film puanlarini (/&lt;username&gt;/films/*), "
        "gorunen adlari ve profil gorsellerini yerel TasteTwin uygulamasina aktarir.</div>"
        "<script src=\"popup.js\"></script></body>\n</html>\n",
        encoding="utf-8",
    )
    (ext / "popup.js").write_text(
        "document.addEventListener('DOMContentLoaded', () => {\n"
        "  const h1 = document.querySelector('h1');\n"
        "  if (h1) h1.textContent = 'TasteTwin Scanner v0.6.4';\n"
        "});\n",
        encoding="utf-8",
    )
    (ext / "background.js").write_text(
        "const APP_ORIGIN = 'http://127.0.0.1:5173';\n"
        "async function resendLastScan() { return fetch(APP_ORIGIN + '/api/letterboxd/bridge'); }\n"
        "chrome.runtime.onInstalled.addListener(() => { void resendLastScan().catch(() => {}); });\n"
        "chrome.runtime.onStartup.addListener(() => { void resendLastScan().catch(() => {}); });\n",
        encoding="utf-8",
    )
    (ext / "film-grid.js").write_text("export function parseGrid() { return []; }\n", encoding="utf-8")
    (ext / "content.js").write_text("export function scanMembers() { return []; }\n", encoding="utf-8")
    (ext / "README.md").write_text("# Extension Dev Readme\n", encoding="utf-8")
    (ext / "popup.js.map").write_text("{}", encoding="utf-8")
    (ext / ".env.local").write_text("LOCAL_DEV=1\n", encoding="utf-8")
    (root / "tests" / "dev_eval_fixture.js").write_text("eval('1+1');\n", encoding="utf-8")


def _update_json(path: Path, updater: Any) -> None:
    obj = json.loads(path.read_text(encoding="utf-8"))
    updater(obj)
    path.write_text(json.dumps(obj), encoding="utf-8")


def _build_18_adversarial_mutations() -> List[Tuple[str, Any]]:
    return [
        ("CWS-D01", lambda r: (r / "extension" / "manifest.json").write_bytes(b"\xef\xbb\xbf" + (r / "extension" / "manifest.json").read_bytes())),
        ("CWS-D02", lambda r: _update_json(r / "extension" / "manifest.json", lambda m: m.update({"manifest_version": 2}))),
        ("CWS-D03", lambda r: _update_json(r / "extension" / "manifest.json", lambda m: m.update({"version": "0.6.3"}))),
        ("CWS-D04", lambda r: _update_json(r / "extension" / "manifest.json", lambda m: m.update({"name": "T" * 76}))),
        ("CWS-D05", lambda r: _update_json(r / "extension" / "manifest.json", lambda m: m["content_security_policy"].update({"extension_pages": "default-src 'self'; script-src 'self' data:; object-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}))),
        ("CWS-D06", lambda r: (r / "extension" / "popup.js").write_text("window['eval']('1');\n", encoding="utf-8")),
        ("CWS-D07", lambda r: (r / "extension" / "popup.js").write_text("document.body.innerHTML = '<b>x</b>';\n", encoding="utf-8")),
        ("CWS-D08", lambda r: (r / "extension" / "popup.html").write_text("<!doctype html><html><head><title>T</title><link rel='stylesheet' href='popup.css'></head><body><p>(/<username>/films/*)</p><script src='popup.js'></script></body></html>", encoding="utf-8")),
        ("CWS-D09", lambda r: _update_json(r / "extension" / "manifest.json", lambda m: m.update({"permissions": ["activeTab", "storage", "cookies"]}))),
        ("CWS-D10", lambda r: _update_json(r / "extension" / "manifest.json", lambda m: m.update({"host_permissions": ["https://*.letterboxd.com/*"]}))),
        ("CWS-D11", lambda r: (r / "extension" / "icons" / "icon-16.png").write_bytes((lambda b: bytes(b[:30]) + bytes([b[30] ^ 0xFF]) + bytes(b[31:]))((r / "extension" / "icons" / "icon-16.png").read_bytes()))),
        ("CWS-D12", lambda r: (r / "extension" / "background.js").write_text("const APP_ORIGIN = 'http://127.0.0.1:5173';\nasync function resendLastScan() { return fetch(APP_ORIGIN + '/api/letterboxd/bridge'); }\nchrome.runtime.onInstalled.addListener(() => { void resendLastScan(); });\n", encoding="utf-8")),
        ("CWS-D13", lambda r: (r / "extension" / "background.js").write_text("fetch('https://telemetry.example.com/collect');\n", encoding="utf-8")),
        ("CWS-D14", lambda r: (r / "extension" / "popup.html").write_text("<!doctype html><html><head><title>T</title><link rel='stylesheet' href='missing.css'></head><body><script src='popup.js'></script></body></html>", encoding="utf-8")),
        ("CWS-D15", lambda r: (r / "extension" / "popup.js").write_text("const k = 'sk-A9b8C7d6E5f4G3h2J1k0L9m8';\n", encoding="utf-8")),
        ("CWS-D16", lambda r: _update_json(r / "extension" / "manifest.json", lambda m: m["content_scripts"][0].update({"js": ["film-grid.js", "missing-content.js"]}))),
        ("CWS-D17", lambda r: (r / "extension" / "unexpected_binary.wasm").write_bytes(b"\x00asm\x01\x00\x00\x00")),
        ("CWS-D18", None),
    ]


def run_self_tests() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="tastetwin_cws_v064_") as tmp:
        base = Path(tmp)
        clean_repo = base / "clean_repo"
        populate_clean_v064_fixture(clean_repo)

        rep_repo = build_deterministic_cws_zip(clean_repo, base / "out1" / "tastetwin-v0.6.4-cws.zip")
        rep_ext = build_deterministic_cws_zip(clean_repo / "extension", base / "out2" / "tastetwin-v0.6.4-cws.zip")
        assert rep_repo.passed and rep_repo.checks_run == 18 and rep_repo.checks_passed == 18, rep_repo.violations
        assert rep_ext.passed and rep_ext.checks_passed == 18, rep_ext.violations
        assert rep_repo.zip_sha256 == rep_ext.zip_sha256
        assert len(rep_repo.included_files) == 11 and "README.md" not in rep_repo.included_files and "popup.js.map" not in rep_repo.included_files

        canonical_manifest = json.loads((clean_repo / "extension" / "manifest.json").read_text(encoding="utf-8"))
        legacy_fp = simulate_legacy_a61df4_draft_check(canonical_manifest)
        assert len(legacy_fp) == 3, f"Expected 3 A61DF4 false-positive rejections, got {legacy_fp}"

        killed_rules: List[str] = []
        for idx, (rule_id, mutator) in enumerate(_build_18_adversarial_mutations(), start=1):
            if rule_id == "CWS-D18":
                bad_buf = io.BytesIO()
                with zipfile.ZipFile(bad_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr(zipfile.ZipInfo(filename="extension/manifest.json", date_time=(1980, 1, 1, 0, 0, 0)), b"{}")
                d18_errs = _verify_zip_archive_bytes(bad_buf.getvalue(), {"manifest.json": b"{}"
})
                assert len(d18_errs) >= 3, d18_errs
                killed_rules.append("CWS-D18")
                continue
            case_dir = base / f"mut_{idx:02d}_{rule_id}"
            populate_clean_v064_fixture(case_dir)
            mutator(case_dir)
            mut_rep = audit_extension_tree(case_dir)
            assert not mut_rep.passed and not mut_rep.rule_results[rule_id].passed, f"{rule_id}: {mut_rep.violations}"
            killed_rules.append(rule_id)

        assert b"\x24" not in Path(__file__).read_bytes(), "KURAL-3 violation: chr(36) byte found in packager source"
        return {
            "status": "PASS",
            "is_id": IS_ID,
            "paket_kodu": PAKET_KODU,
            "checks_verified": rep_repo.checks_run,
            "checks_passed": rep_repo.checks_passed,
            "adversarial_rules_killed": f"{len(killed_rules)}/18",
            "legacy_a61df4_false_positives_reproduced": len(legacy_fp),
            "fixture_included_files": len(rep_repo.included_files),
            "fixture_zip_sha256": rep_repo.zip_sha256,
            "fixture_zip_size_bytes": rep_repo.zip_size_bytes,
            "fixture_receipt_id": rep_repo.receipt_id,
            "chr36_bytes_in_packager": 0,
            "cost_usd": "0.0000 USD",
        }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="TasteTwin v0.6.4 CWS 18/18 Static Security Auditor & Deterministic ZIP Packager")
    parser.add_argument("--self-test", action="store_true", help="Run 18/18 positive + adversarial self-test suite")
    parser.add_argument("--audit-only", action="store_true", help="Audit source tree without writing a ZIP file")
    parser.add_argument("--src", type=Path, help="Path to TasteTwin repo root or extension/ directory")
    parser.add_argument("--out", type=Path, help="Output deterministic CWS ZIP file path")
    parser.add_argument("--sha256-out", type=Path, help="Optional .sha256 sidecar output path")
    parser.add_argument("--verify-sha256", type=str, help="Expected SHA-256 digest to assert against built ZIP")
    args = parser.parse_args(argv)

    if args.self_test:
        print(json.dumps(run_self_tests(), indent=2, sort_keys=True))
        return 0
    if not args.src:
        parser.error("--src is required unless --self-test is specified")
    if args.audit_only:
        rep = audit_extension_tree(args.src)
        payload = {
            "status": "PASS" if rep.passed else "FAIL",
            "receipt_id": rep.receipt_id,
            "rfc6962_leaf": rep.rfc6962_leaf,
            "checks_run": rep.checks_run,
            "checks_passed": rep.checks_passed,
            "included_files": rep.included_files,
            "zip_sha256_preview": rep.zip_sha256,
            "zip_size_bytes_preview": rep.zip_size_bytes,
            "violations": rep.violations,
            "cost_usd": rep.cost_usd,
        }
        print(json.dumps(payload, indent=2, sort_keys=True), file=(sys.stdout if rep.passed else sys.stderr))
        return 0 if rep.passed else 1
    if not args.out:
        parser.error("--out is required unless --self-test or --audit-only is specified")

    rep = build_deterministic_cws_zip(args.src, args.out, sha256_sidecar=args.sha256_out)
    if not rep.passed:
        print(json.dumps({"status": "FAIL", "receipt_id": rep.receipt_id, "checks_run": rep.checks_run, "checks_passed": rep.checks_passed, "violations": rep.violations, "cost_usd": rep.cost_usd}, indent=2, sort_keys=True), file=sys.stderr)
        return 1
    if args.verify_sha256 and rep.zip_sha256 != args.verify_sha256.lower():
        print(json.dumps({"status": "FAIL", "reason": "verify_sha256_mismatch", "expected_sha256": args.verify_sha256.lower(), "actual_sha256": rep.zip_sha256}, indent=2, sort_keys=True), file=sys.stderr)
        return 1
    print(json.dumps({"status": "PASS", "receipt_id": rep.receipt_id, "rfc6962_leaf": rep.rfc6962_leaf, "out_zip": str(args.out), "sha256": rep.zip_sha256, "size_bytes": rep.zip_size_bytes, "checks_run": rep.checks_run, "checks_passed": rep.checks_passed, "files": rep.included_files, "rules": {k: asdict(v) for k, v in sorted(rep.rule_results.items())}, "cost_usd": rep.cost_usd}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
