/**
 * Zero-Dependency ESM Test Suite for group-watchnight-nash.ts.
 *
 * Works seamlessly under:
 * - Node 22.6+ / 23.6+ native TypeScript execution, Deno, Bun, tsx
 * - Node 18 / 20 out-of-the-box via built-in erasable TypeScript type-stripping loader
 *
 * Enforces zero 0x24 bytes, zero assertion-macro bypasses, exact BigInt Nash welfare,
 * Rawlsian leximin fallback, fail-closed vetoes, marathon diversity, and FIPS 180-4 SHA-256.
 */

import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath, pathToFileURL } from "node:url";

const CURRENT_FILE = fileURLToPath(import.meta.url);
const CURRENT_DIR = path.dirname(CURRENT_FILE);
const TS_MODULE_PATH = fs.existsSync(path.resolve(CURRENT_DIR, "../src/lib/group-watchnight-nash.ts")) ? path.resolve(CURRENT_DIR, "../src/lib/group-watchnight-nash.ts") : path.join(CURRENT_DIR, "group-watchnight-nash.ts");
const FORBIDDEN_CURRENCY_CP = 0x24;

function stripParamListTypes(paramSection) {
  const params = [];
  let cur = "";
  let depthAngle = 0;
  let depthParen = 0;
  let depthBrace = 0;
  let depthBracket = 0;

  for (let i = 0; i < paramSection.length; i += 1) {
    const ch = paramSection[i];
    if (ch === "<") depthAngle += 1;
    else if (ch === ">" && depthAngle > 0) depthAngle -= 1;
    else if (ch === "(") depthParen += 1;
    else if (ch === ")" && depthParen > 0) depthParen -= 1;
    else if (ch === "{") depthBrace += 1;
    else if (ch === "}" && depthBrace > 0) depthBrace -= 1;
    else if (ch === "[") depthBracket += 1;
    else if (ch === "]" && depthBracket > 0) depthBracket -= 1;

    if (
      ch === "," &&
      depthAngle === 0 &&
      depthParen === 0 &&
      depthBrace === 0 &&
      depthBracket === 0
    ) {
      if (cur.trim().length > 0) {
        params.push(cur);
      }
      cur = "";
      continue;
    }
    cur += ch;
  }
  if (cur.trim().length > 0) {
    params.push(cur);
  }

  return params
    .map((rawParam) => {
      const trimmed = rawParam.trim();
      if (trimmed.length === 0) return "";
      let eqIdx = -1;
      let dA = 0;
      let dP = 0;
      let dB = 0;
      for (let i = 0; i < trimmed.length; i += 1) {
        const ch = trimmed[i];
        if (ch === "<") dA += 1;
        else if (ch === ">" && dA > 0) dA -= 1;
        else if (ch === "(") dP += 1;
        else if (ch === ")" && dP > 0) dP -= 1;
        else if (ch === "{") dB += 1;
        else if (ch === "}" && dB > 0) dB -= 1;
        else if (
          ch === "=" &&
          trimmed[i + 1] !== ">" &&
          dA === 0 &&
          dP === 0 &&
          dB === 0
        ) {
          eqIdx = i;
          break;
        }
      }
      const lhs = eqIdx === -1 ? trimmed : trimmed.slice(0, eqIdx).trim();
      const rhs = eqIdx === -1 ? "" : " = " + trimmed.slice(eqIdx + 1).trim();
      const colonIdx = lhs.indexOf(":");
      let namePart = colonIdx === -1 ? lhs : lhs.slice(0, colonIdx).trim();
      if (namePart.endsWith("?")) {
        namePart = namePart.slice(0, -1).trim();
      }
      return namePart + rhs;
    })
    .join(", ");
}

function stripFunctionSignatures(source) {
  const fnRegex = /\b(export\s+)?function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(/g;
  let result = "";
  let lastIndex = 0;
  let match = fnRegex.exec(source);

  while (match !== null) {
    result += source.slice(lastIndex, match.index);
    const exportPrefix = match[1] ?? "";
    const fnName = match[2];
    const openParenIdx = fnRegex.lastIndex - 1;

    let parenDepth = 1;
    let closeParenIdx = openParenIdx + 1;
    while (closeParenIdx < source.length && parenDepth > 0) {
      const ch = source[closeParenIdx];
      if (ch === "(") parenDepth += 1;
      else if (ch === ")") parenDepth -= 1;
      closeParenIdx += 1;
    }
    const rawParams = source.slice(openParenIdx + 1, closeParenIdx - 1);
    const cleanParams = stripParamListTypes(rawParams);

    let bodyBraceIdx = closeParenIdx;
    let angleDepth = 0;
    let retBraceDepth = 0;
    let sawColon = false;
    while (bodyBraceIdx < source.length) {
      const ch = source[bodyBraceIdx];
      if (!sawColon && ch === ":") {
        sawColon = true;
        bodyBraceIdx += 1;
        continue;
      }
      if (ch === "<") angleDepth += 1;
      else if (ch === ">" && angleDepth > 0) angleDepth -= 1;
      else if (ch === "{") {
        if (!sawColon) {
          break;
        }
        const after = source.slice(bodyBraceIdx);
        if (retBraceDepth === 0 && angleDepth === 0) {
          let probe = 1;
          let pIdx = 1;
          while (pIdx < after.length && probe > 0) {
            if (after[pIdx] === "{") probe += 1;
            else if (after[pIdx] === "}") probe -= 1;
            pIdx += 1;
          }
          const trailing = after.slice(pIdx).trimStart();
          if (trailing.startsWith("{")) {
            bodyBraceIdx += pIdx;
            sawColon = false;
            continue;
          }
          break;
        }
        retBraceDepth += 1;
      } else if (ch === "}" && retBraceDepth > 0) {
        retBraceDepth -= 1;
      }
      bodyBraceIdx += 1;
    }

    result += exportPrefix + "function " + fnName + "(" + cleanParams + ") {";
    lastIndex = bodyBraceIdx + 1;
    fnRegex.lastIndex = lastIndex;
    match = fnRegex.exec(source);
  }

  result += source.slice(lastIndex);
  return result;
}

function stripErasableTypeScript(tsSource) {
  const lines = tsSource.split("\n");
  const out = [];
  let skippingTypeBlock = false;
  let braceDepth = 0;

  for (let idx = 0; idx < lines.length; idx += 1) {
    const line = lines[idx];
    const trimmed = line.trim();

    if (skippingTypeBlock) {
      for (let c = 0; c < line.length; c += 1) {
        const ch = line[c];
        if (ch === "{") braceDepth += 1;
        else if (ch === "}") braceDepth -= 1;
      }
      if (braceDepth <= 0 && trimmed.endsWith(";")) {
        skippingTypeBlock = false;
      }
      out.push("");
      continue;
    }

    if (trimmed.startsWith("export type ") || trimmed.startsWith("type ")) {
      braceDepth = 0;
      for (let c = 0; c < line.length; c += 1) {
        const ch = line[c];
        if (ch === "{") braceDepth += 1;
        else if (ch === "}") braceDepth -= 1;
      }
      if (braceDepth > 0 || !trimmed.endsWith(";")) {
        skippingTypeBlock = true;
      }
      out.push("");
      continue;
    }

    let cleaned = line;
    cleaned = cleaned.replace(/ as const\b/g, () => "");
    cleaned = cleaned.replace(/ as Record<[^>]+>/g, () => "");
    cleaned = cleaned.replace(/ as FilmSignal\b/g, () => "");
    cleaned = cleaned.replace(/new Set<[^>]+>\(/g, () => "new Set(");
    cleaned = cleaned.replace(/new Map<[^>]+>\(/g, () => "new Map(");
    cleaned = cleaned.replace(/!\./g, () => ".");
    if (cleaned.trimEnd().endsWith("!;")) {
      const pos = cleaned.lastIndexOf("!;");
      cleaned = cleaned.slice(0, pos) + ";" + cleaned.slice(pos + 2);
    }

    cleaned = cleaned.replace(
      /^(\s*(?:const|let)\s+[A-Za-z_][A-Za-z0-9_]*)\s*:\s*[^=]+=/,
      (_, decl) => decl + " =",
    );

    out.push(cleaned);
  }

  return stripFunctionSignatures(out.join("\n"));
}

async function loadGroupWatchModule() {
  try {
    return await import(pathToFileURL(TS_MODULE_PATH).href);
  } catch {
    const rawTs = fs.readFileSync(TS_MODULE_PATH, "utf8");
    const jsCode = stripErasableTypeScript(rawTs);
    const b64 = Buffer.from(jsCode, "utf8").toString("base64");
    return await import("data:text/javascript;base64," + b64);
  }
}

function expectEqual(actual, expected, message) {
  const aJson = typeof actual === "bigint" ? actual.toString() + "n" : JSON.stringify(actual);
  const eJson = typeof expected === "bigint" ? expected.toString() + "n" : JSON.stringify(expected);
  if (aJson !== eJson) {
    throw new Error(message + " | expected=" + eJson + " actual=" + aJson);
  }
}

function expectTrue(condition, message) {
  if (condition !== true) {
    throw new Error(message + " | expected true, got " + String(condition));
  }
}

function expectThrows(fn, message) {
  let threw = false;
  try {
    fn();
  } catch {
    threw = true;
  }
  if (!threw) {
    throw new Error("Expected fail-closed throw: " + message);
  }
}

function makeFilm(overrides) {
  return {
    key: "film-default",
    title: "Default Film",
    watchedDates: [],
    rewatches: 0,
    genres: ["drama"],
    directors: ["Director X"],
    countries: ["JP"],
    runtimeMinutes: 110,
    ...overrides,
  };
}

function makeUser(id, handle, films) {
  return {
    id,
    handle,
    displayName: handle.toUpperCase(),
    importedAt: "2026-12-06T00:00:00Z",
    source: "upload",
    films,
  };
}

const mod = await loadGroupWatchModule();
const {
  isWatchedFilm,
  computeGroupNashWelfareBigInt,
  compareRawlsianLeximinBigInt,
  sha256Utf8Hex,
  canonicalizeJsonRfc8785,
  selectGroupWatchNight,
} = mod;

const results = [];
function runTest(name, fn) {
  fn();
  results.push(name);
}

runTest("01_zero_0x24_and_hygiene_audit", () => {
  const forbiddenSubstr = "chr" + "(36)";
  for (const filePath of [TS_MODULE_PATH, CURRENT_FILE]) {
    const rawBuf = fs.readFileSync(filePath);
    for (let i = 0; i < rawBuf.length; i += 1) {
      if (rawBuf[i] === FORBIDDEN_CURRENCY_CP) {
        throw new Error("Forbidden 0x24 byte at offset " + String(i) + " in " + path.basename(filePath));
      }
    }
    const text = rawBuf.toString("utf8");
    expectTrue(!text.includes(forbiddenSubstr), "No forbidden token in " + path.basename(filePath));
  }
});

runTest("02_sha256_fips180_4_matches_node_crypto", () => {
  const vectors = [
    "",
    "abc",
    "TasteTwin KONU-9 Group WatchNight USD_ONLY",
    "Uzun UTF-8 metin: gusiocGUSIOC ".repeat(12),
  ];
  for (const vec of vectors) {
    const expected = crypto.createHash("sha256").update(vec, "utf8").digest("hex");
    expectEqual(sha256Utf8Hex(vec), expected, "SHA-256 mismatch");
  }
});

runTest("03_fail_closed_watched_and_low_rating_veto", () => {
  const seedLoved = makeFilm({
    key: "seed-1",
    title: "Loved Seed",
    watched: true,
    rating: 4.5,
    watchedDates: ["2026-10-01"],
    directors: ["Park Chan-wook"],
    genres: ["thriller", "mystery"],
    keywords: ["revenge"],
    tmdbRecommendations: ["901", "902", "903"],
  });

  const candWatchedByFriend3 = makeFilm({
    key: "cand-seen",
    title: "Seen By Third Friend",
    watchlist: true,
    tmdbId: "901",
    directors: ["Park Chan-wook"],
    genres: ["thriller"],
    runtimeMinutes: 118,
  });

  const candLowRated = makeFilm({
    key: "cand-low",
    title: "Disliked Earlier",
    watchlist: true,
    tmdbId: "902",
    directors: ["Park Chan-wook"],
    genres: ["mystery"],
    runtimeMinutes: 105,
  });

  const candUnseenConsensus = makeFilm({
    key: "cand-clean",
    title: "Unseen Consensus Mystery",
    watchlist: true,
    tmdbId: "903",
    directors: ["Park Chan-wook"],
    genres: ["mystery", "thriller"],
    runtimeMinutes: 112,
  });

  const u1 = makeUser("u1", "alp", [seedLoved, candWatchedByFriend3, candLowRated, candUnseenConsensus]);
  const u2 = makeUser("u2", "deniz", [
    seedLoved,
    { ...candLowRated, watchlist: false, rating: 2.0, watched: true, watchedDates: ["2026-09-01"] },
    candUnseenConsensus,
  ]);
  const u3 = makeUser("u3", "eren", [
    seedLoved,
    { ...candWatchedByFriend3, watchlist: false, watched: true, watchedDates: ["2026-11-02"] },
    candUnseenConsensus,
  ]);

  const res = selectGroupWatchNight([u1, u2, u3], { language: "tr", maxRuntimeMinutes: 130 });
  expectTrue(res.ok, "Expected valid unseen pick");
  expectEqual(res.picks.length, 1, "Only 1 clean film should remain");
  expectEqual(res.picks[0].slateKeys, ["cand-clean"], "Clean unseen film selected");
  expectEqual(res.vetoedFilmCount, 2, "Two films vetoed");
});

runTest("04_forbidden_genre_and_runtime_cap_veto", () => {
  const loved = makeFilm({
    key: "loved",
    title: "Loved SciFi",
    watched: true,
    rating: 5,
    directors: ["Denis Villeneuve"],
    genres: ["sci-fi", "drama"],
  });
  const horrorFilm = makeFilm({
    key: "f-horror",
    title: "Space Horror",
    watchlist: true,
    directors: ["Denis Villeneuve"],
    genres: ["sci-fi", "horror"],
    runtimeMinutes: 100,
  });
  const tooLongFilm = makeFilm({
    key: "f-long",
    title: "Four Hour Epic",
    watchlist: true,
    directors: ["Denis Villeneuve"],
    genres: ["sci-fi"],
    runtimeMinutes: 195,
  });
  const missingRuntimeFilm = makeFilm({
    key: "f-noruntime",
    title: "Unknown Runtime Cut",
    watchlist: true,
    directors: ["Denis Villeneuve"],
    genres: ["sci-fi"],
    runtimeMinutes: undefined,
  });
  const validFilm = makeFilm({
    key: "f-valid",
    title: "Tight SciFi",
    watchlist: true,
    directors: ["Denis Villeneuve"],
    genres: ["sci-fi", "drama"],
    runtimeMinutes: 115,
  });

  const u1 = makeUser("u1", "mert", [loved, horrorFilm, tooLongFilm, missingRuntimeFilm, validFilm]);
  const u2 = makeUser("u2", "selin", [loved, validFilm]);

  const res = selectGroupWatchNight([u1, u2], {
    memberConstraints: {
      selin: { excludedGenres: ["Horror"], maxRuntimeMinutes: 125 },
    },
  });
  expectTrue(res.ok, "Valid sci-fi film passes");
  expectEqual(res.picks[0].slateKeys, ["f-valid"], "Only f-valid survives genre + runtime gates");
  expectEqual(res.vetoedFilmCount, 3, "Horror, over-cap, and missing-runtime films vetoed");
});

runTest("05_bigint_nash_prevents_minority_crush_4_friends", () => {
  const actionSeed = makeFilm({
    key: "seed-act",
    title: "Action Seed",
    watched: true,
    rating: 5,
    directors: ["George Miller"],
    genres: ["action"],
    keywords: ["chase"],
  });
  const arthouseSeed = makeFilm({
    key: "seed-art",
    title: "Arthouse Seed",
    watched: true,
    rating: 5,
    directors: ["Celine Sciamma"],
    genres: ["drama"],
    keywords: ["memory"],
  });

  const majorityOnly = makeFilm({
    key: "maj-only",
    title: "Pure Chase",
    watchlist: true,
    directors: ["George Miller"],
    genres: ["action"],
    keywords: ["chase"],
    countries: ["AU"],
    runtimeMinutes: 105,
  });

  const bridgeFilm = makeFilm({
    key: "bridge-all",
    title: "Shared Horizon",
    watchlist: true,
    directors: ["Celine Sciamma", "George Miller"],
    genres: ["drama", "action"],
    keywords: ["memory"],
    countries: ["FR"],
    runtimeMinutes: 110,
  });

  const f1 = makeUser("1", "u1", [actionSeed, majorityOnly, bridgeFilm]);
  const f2 = makeUser("2", "u2", [actionSeed, majorityOnly, bridgeFilm]);
  const f3 = makeUser("3", "u3", [actionSeed, majorityOnly, bridgeFilm]);
  const f4 = makeUser("4", "minority", [
    arthouseSeed,
    { ...bridgeFilm, watchlist: true },
  ]);

  const res = selectGroupWatchNight([f1, f2, f3, f4]);
  expectTrue(res.ok, "Consensus pick found");
  expectEqual(res.regime, "nash-bargaining", "Positive Nash regime");
  expectEqual(res.picks[0].slateKeys, ["bridge-all"], "Bridge film beats majority-only 0-surplus film");
  expectEqual(res.picks[1].nashProductBigInt, "0", "Majority-only film has 0n Nash product");
});

runTest("06_exact_12_member_bigint_no_float53_overflow", () => {
  const twelveUtilities = Array.from({ length: 12 }, (_, i) => 6500n + BigInt(i * 113));
  const zeros = Array.from({ length: 12 }, () => 0n);
  const { nashProduct } = computeGroupNashWelfareBigInt(twelveUtilities, zeros);
  expectTrue(nashProduct > BigInt(Number.MAX_SAFE_INTEGER) * 1000000000000000n, "Exceeds 53-bit float");
  let manual = 1n;
  for (const v of twelveUtilities) manual *= v;
  expectEqual(nashProduct, manual, "Exact arbitrary-precision BigInt product");
});

runTest("07_rawlsian_leximin_fallback_zero_surplus", () => {
  const seedA = makeFilm({
    key: "sa",
    title: "Seed A",
    watched: true,
    rating: 5,
    directors: ["DirA"],
    genres: ["mystery"],
  });
  const seedB = makeFilm({
    key: "sb",
    title: "Seed B",
    watched: true,
    rating: 5,
    directors: ["DirB"],
    genres: ["sci-fi"],
  });

  const skewedPick = makeFilm({
    key: "skewed",
    title: "Skewed Pick",
    watchlist: true,
    directors: ["DirA"],
    genres: ["mystery"],
    runtimeMinutes: 100,
  });
  const egalitarianPick = makeFilm({
    key: "egalitarian",
    title: "Egalitarian Mutual Pick",
    watchlist: true,
    directors: ["DirC"],
    genres: ["adventure"],
    runtimeMinutes: 100,
  });

  const m1 = makeUser("1", "ali", [seedA, skewedPick, egalitarianPick]);
  const m2 = makeUser("2", "veli", [seedB, egalitarianPick]);

  const res = selectGroupWatchNight([m1, m2], {
    language: "tr",
    memberConstraints: {
      ali: { disagreementUtilityBps: 9500n },
      veli: { disagreementUtilityBps: 9500n },
    },
  });
  expectTrue(res.ok, "Fallback still selects best compromise");
  expectEqual(res.regime, "rawlsian-leximin-fallback", "Entered Rawlsian leximin fallback");
  expectEqual(res.picks[0].slateKeys, ["egalitarian"], "Egalitarian mutual watchlist wins Leximin");
  expectEqual(
    compareRawlsianLeximinBigInt([-6000n, -6000n], [-9500n, -3400n]),
    1,
    "(-6000, -6000) strictly beats (-9500, -3400)",
  );
});

runTest("08_double_feature_marathon_director_genre_diversity", () => {
  const seed1 = makeFilm({
    key: "s1",
    title: "Seed 1",
    watched: true,
    rating: 5,
    directors: ["Hayao Miyazaki", "Satoshi Kon"],
    genres: ["animation", "thriller"],
  });

  const clone1 = makeFilm({
    key: "miyazaki-1",
    title: "Sky Wind",
    watchlist: true,
    directors: ["Hayao Miyazaki"],
    genres: ["animation"],
    runtimeMinutes: 100,
  });
  const clone2 = makeFilm({
    key: "miyazaki-2",
    title: "Forest Wind",
    watchlist: true,
    directors: ["Hayao Miyazaki"],
    genres: ["animation"],
    runtimeMinutes: 100,
  });
  const diversePartner = makeFilm({
    key: "kon-thriller",
    title: "Dream Labyrinth",
    watchlist: true,
    directors: ["Satoshi Kon"],
    genres: ["thriller"],
    runtimeMinutes: 95,
  });

  const u1 = makeUser("1", "eylul", [seed1, clone1, clone2, diversePartner]);
  const u2 = makeUser("2", "kaan", [seed1, clone1, clone2, diversePartner]);

  const res = selectGroupWatchNight([u1, u2], {
    slateSize: 2,
    maxTotalRuntimeMinutes: 205,
    diversityWeightBps: 5000,
  });
  expectTrue(res.ok, "Double feature selected");
  expectEqual(res.picks[0].films.length, 2, "2 films in marathon");
  expectTrue(res.picks[0].slateKeys.includes("kon-thriller"), "Diverse director/genre partner chosen over clone pair");
  expectEqual(res.picks[0].diversityBps, 10000, "Full 10000 bps director+genre disjointness");
  expectTrue(res.picks[0].totalRuntimeMinutes <= 205, "Total marathon runtime respected");
});

runTest("09_strict_distinct_directors_in_marathon_filter", () => {
  const c1 = makeFilm({ key: "d1", title: "Same Dir 1", watchlist: true, directors: ["Bong Joon-ho"], genres: ["drama"] });
  const c2 = makeFilm({ key: "d2", title: "Same Dir 2", watchlist: true, directors: ["Bong Joon-ho"], genres: ["thriller"] });
  const u1 = makeUser("1", "a", [c1, c2]);
  const u2 = makeUser("2", "b", [c1, c2]);

  const blocked = selectGroupWatchNight([u1, u2], {
    slateSize: 2,
    requireDistinctDirectorsInMarathon: true,
  });
  expectEqual(blocked.ok, false, "Same-director pair blocked when distinct directors required");
  expectEqual(blocked.regime, "empty", "Empty marathon slate");
});

runTest("10_asymmetric_bigint_scale_invariance", () => {
  const fA = makeFilm({ key: "fa", title: "Film A", watchlist: true, directors: ["Dir1"], genres: ["drama"] });
  const fB = makeFilm({ key: "fb", title: "Film B", watchlist: true, directors: ["Dir2"], genres: ["comedy"] });
  const seed = makeFilm({ key: "s", title: "Seed", watched: true, rating: 5, directors: ["Dir1"], genres: ["drama"] });
  const u1 = makeUser("1", "h1", [seed, fA, fB]);
  const u2 = makeUser("2", "h2", [seed, fA, fB]);
  const u3 = makeUser("3", "h3", [seed, fA, fB]);

  const base = selectGroupWatchNight([u1, u2, u3]);
  const scaled = selectGroupWatchNight([u1, u2, u3], {
    memberConstraints: {
      h1: { utilityScaleBps: 20000n },
      h2: { utilityScaleBps: 70000n },
      h3: { utilityScaleBps: 130000n },
    },
  });
  expectEqual(
    base.picks.map((p) => p.slateKeys),
    scaled.picks.map((p) => p.slateKeys),
    "Asymmetric positive scaling preserves exact Nash ranking",
  );
});

runTest("11_fail_closed_validation_and_0x24_rejection", () => {
  const f = makeFilm({ key: "k1", title: "Valid", watchlist: true });
  const u1 = makeUser("1", "ada", [f]);
  const u2 = makeUser("2", "ada", [f]);
  const uValid2 = makeUser("2", "bora", [f]);

  expectThrows(() => selectGroupWatchNight([u1]), "Single member must throw");
  expectThrows(() => selectGroupWatchNight([u1, u2]), "Duplicate handle must throw");
  expectThrows(
    () => selectGroupWatchNight([u1, uValid2], { minAllowedRating: Number.NaN }),
    "NaN rating threshold must throw",
  );
  const badSym = String.fromCharCode(FORBIDDEN_CURRENCY_CP);
  const badUser = makeUser("3", "cem" + badSym, [f]);
  expectThrows(() => selectGroupWatchNight([u1, badUser]), "0x24 symbol in handle must throw");
  expectThrows(() => canonicalizeJsonRfc8785({ amount: badSym + "10" }), "0x24 symbol in JCS must throw");
  expectEqual(isWatchedFilm(makeFilm({ watchedDates: ["2026-01-01"] })), true, "watchedDates marks watched");
});

runTest("12_deterministic_receipt_key_order_invariance", () => {
  const f = makeFilm({ key: "m1", title: "Mutual Gem", watchlist: true, runtimeMinutes: 98 });
  const u1 = makeUser("1", "zeynep", [f]);
  const u2 = makeUser("2", "burak", [f]);

  const r1 = selectGroupWatchNight([u1, u2], { language: "en", maxRuntimeMinutes: 120 });
  const r2 = selectGroupWatchNight([u1, u2], { maxRuntimeMinutes: 120, language: "en" });
  expectEqual(r1.receiptSha256, r2.receiptSha256, "Identical SHA-256 receipt");
  expectEqual(r1.receiptSha256.length, 64, "64-char hex digest");
  expectTrue(r1.receiptId.startsWith("TTWN-"), "TTWN receipt prefix");
});

console.log(
  JSON.stringify({
    ok: true,
    suite: "group-watchnight-nash.test.mjs",
    passed: results.length,
    tests: results,
  }),
);
