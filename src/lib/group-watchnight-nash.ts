/**
 * TasteTwin Group Watch-Night Selector (k >= 2 Letterboxd Members).
 *
 * Extends alpalbayrak91-boop/tastetwin src/lib/watch-together.ts from 2 users
 * to k >= 2 Letterboxd friends with:
 * - Zero external dependencies (drop-in compatible with src/types.ts UserTaste and FilmSignal).
 * - Fail-closed union veto when ANY member already watched the film, rated it below threshold,
 *   forbids one of its genres, or when runtime is missing/invalid/exceeds member or marathon caps.
 * - Exact BigInt log-free scale-invariant Nash Bargaining Welfare product across k members.
 * - Deterministic Rawlsian Leximin fallback on sorted BigInt net utilities when Nash surplus is 0n.
 * - Double-feature marathon (slateSize = 2) director and genre Jaccard disjointness diversity.
 * - Synchronous FIPS 180-4 SHA-256 receipt over canonical sorted JSON (USD-only, zero 0x24 bytes).
 */

export type Language = "tr" | "en";

export type FilmSignal = {
  key: string;
  title: string;
  year?: number;
  uri?: string;
  rating?: number;
  liked?: boolean;
  review?: string;
  watched?: boolean;
  watchedDates: string[];
  rewatches: number;
  watchlist?: boolean;
  genres: string[];
  directors: string[];
  countries: string[];
  cast?: string[];
  originalLanguage?: string;
  runtimeMinutes?: number;
  overview?: string;
  tmdbVoteAverage?: number;
  releaseDate?: string;
  posterUrl?: string;
  tmdbId?: string;
  keywords?: string[];
  tmdbRecommendations?: string[];
  activityDate?: string;
  slug?: string;
};

export type UserTaste = {
  id: string;
  handle: string;
  displayName: string;
  avatarUrl?: string;
  networkConnections?: number;
  networkConnectionWeight?: number;
  connectionHandles?: string[];
  connectionDetails?: Array<{
    handle: string;
    displayName: string;
    avatarUrl?: string;
    followingCount?: number;
    weight: number;
  }>;
  lastActivityAt?: string;
  activity30Days?: number;
  activity90Days?: number;
  activityScore?: number;
  importedAt: string;
  rssUpdatedAt?: string;
  ratingsScannedAt?: string;
  ratingsComplete?: boolean;
  source: "rss" | "upload";
  films: FilmSignal[];
};

export type MemberWatchConstraints = {
  excludedGenres?: string[];
  maxRuntimeMinutes?: number;
  disagreementUtilityBps?: bigint | number;
  utilityScaleBps?: bigint | number;
};

export type GroupWatchNightOptions = {
  slateSize?: 1 | 2;
  language?: Language;
  minAllowedRating?: number;
  excludedGenres?: string[];
  maxRuntimeMinutes?: number;
  maxTotalRuntimeMinutes?: number;
  memberConstraints?: Record<string, MemberWatchConstraints>;
  candidatePool?: FilmSignal[];
  diversityWeightBps?: number;
  requireDistinctDirectorsInMarathon?: boolean;
  strictGenresWhenRestricted?: boolean;
  topLimit?: number;
  maxMembers?: number;
};

export type VetoedFilmRecord = {
  key: string;
  title: string;
  reasons: string[];
};

export type GroupWatchNightPick = {
  films: FilmSignal[];
  slateKeys: string[];
  regime: "nash-bargaining" | "rawlsian-leximin-fallback";
  nashProductBigInt: string;
  totalWelfareBigInt: string;
  diversityBps: number;
  directorDisjointBps: number;
  genreDisjointBps: number;
  totalRuntimeMinutes: number;
  mutualWatchlistCount: number;
  memberUtilitiesBps: Record<string, number>;
  memberNetUtilitiesBps: Record<string, number>;
  leximinProfileBps: number[];
  reason: string;
};

export type GroupWatchNightResult = {
  ok: boolean;
  currencyPolicy: "USD_ONLY";
  memberCount: number;
  slateSize: 1 | 2;
  regime: "nash-bargaining" | "rawlsian-leximin-fallback" | "empty";
  eligibleFilmCount: number;
  vetoedFilmCount: number;
  picks: GroupWatchNightPick[];
  vetoedFilms: VetoedFilmRecord[];
  receiptId: string;
  receiptSha256: string;
};

type MemberTasteModel = {
  user: UserTaste;
  handleNorm: string;
  filmMap: Map<string, FilmSignal>;
  lovedDirectors: Set<string>;
  lovedGenres: Set<string>;
  lovedKeywords: Set<string>;
  lovedCountries: Set<string>;
  lovedCast: Set<string>;
  recommendedTmdbIds: Set<string>;
  dislikedDirectors: Set<string>;
  dislikedGenres: Set<string>;
  disagreementBps: bigint;
  scaleBps: bigint;
};

type EligibleFilmEntry = {
  film: FilmSignal;
  watchlistMemberCount: number;
  memberUtilitiesBps: bigint[];
};

const FORBIDDEN_CURRENCY_CP = 0x24;
const BPS_SCALE = 10000n;
const DEFAULT_MIN_ALLOWED_RATING = 3.0;
const DEFAULT_DIVERSITY_WEIGHT_BPS = 3500;
const DEFAULT_TOP_LIMIT = 5;
const DEFAULT_MAX_MEMBERS = 16;

function rejectForbiddenText(raw: unknown, label: string): string {
  if (typeof raw !== "string") {
    throw new TypeError(label + " must be a string");
  }
  for (let i = 0; i < raw.length; i += 1) {
    const code = raw.charCodeAt(i);
    if (code === FORBIDDEN_CURRENCY_CP) {
      throw new RangeError("FORBIDDEN_CURRENCY_SYMBOL_IN_" + label.toUpperCase());
    }
    if (code >= 0xd800 && code <= 0xdfff) {
      throw new RangeError("LONE_SURROGATE_IN_" + label.toUpperCase());
    }
    if (code < 0x20 && code !== 0x09 && code !== 0x0a && code !== 0x0d) {
      throw new RangeError("CONTROL_CHAR_IN_" + label.toUpperCase());
    }
  }
  return raw;
}

function requireNonEmptyString(raw: unknown, label: string): string {
  const checked = rejectForbiddenText(raw, label).trim();
  if (checked.length === 0) {
    throw new RangeError(label + " must not be empty");
  }
  return checked;
}

function toBigIntStrict(val: bigint | number | undefined, fallback: bigint, label: string): bigint {
  if (val === undefined) {
    return fallback;
  }
  if (typeof val === "bigint") {
    return val;
  }
  if (typeof val !== "number" || !Number.isFinite(val) || !Number.isInteger(val)) {
    throw new RangeError(label + " must be a finite integer or bigint");
  }
  return BigInt(val);
}

function normalizeTokenList(values: unknown, label: string): string[] {
  if (values === undefined) {
    return [];
  }
  if (!Array.isArray(values)) {
    throw new TypeError(label + " must be an array of strings");
  }
  const out: string[] = [];
  const seen = new Set<string>();
  for (let i = 0; i < values.length; i += 1) {
    const cleaned = rejectForbiddenText(values[i], label + "[" + String(i) + "]")
      .trim()
      .toLowerCase();
    if (cleaned.length > 0 && !seen.has(cleaned)) {
      seen.add(cleaned);
      out.push(cleaned);
    }
  }
  return out;
}

/** Exact structural match to src/lib/film-insights.ts isWatched(). */
export function isWatchedFilm(film: FilmSignal): boolean {
  return (
    film.watched === true ||
    film.rating !== undefined ||
    film.watchedDates.length > 0 ||
    film.rewatches > 0 ||
    (film.liked === true && !film.watchlist)
  );
}

function validateFilmSignal(film: unknown, label: string): FilmSignal {
  if (typeof film !== "object" || film === null || Array.isArray(film)) {
    throw new TypeError(label + " must be a FilmSignal object");
  }
  const f = film as FilmSignal;
  requireNonEmptyString(f.key, label + ".key");
  requireNonEmptyString(f.title, label + ".title");
  if (!Array.isArray(f.watchedDates)) {
    throw new TypeError(label + ".watchedDates must be an array");
  }
  if (typeof f.rewatches !== "number" || !Number.isFinite(f.rewatches) || f.rewatches < 0) {
    throw new RangeError(label + ".rewatches must be a non-negative finite number");
  }
  if (f.rating !== undefined) {
    if (typeof f.rating !== "number" || !Number.isFinite(f.rating) || f.rating < 0 || f.rating > 5) {
      throw new RangeError(label + ".rating must be a finite number in [0, 5]");
    }
  }
  if (f.runtimeMinutes !== undefined) {
    if (typeof f.runtimeMinutes !== "number" || !Number.isFinite(f.runtimeMinutes) || f.runtimeMinutes <= 0) {
      throw new RangeError(label + ".runtimeMinutes must be a positive finite number when present");
    }
  }
  normalizeTokenList(f.genres, label + ".genres");
  normalizeTokenList(f.directors, label + ".directors");
  normalizeTokenList(f.countries, label + ".countries");
  if (f.cast !== undefined) {
    normalizeTokenList(f.cast, label + ".cast");
  }
  if (f.keywords !== undefined) {
    normalizeTokenList(f.keywords, label + ".keywords");
  }
  if (f.tmdbRecommendations !== undefined) {
    normalizeTokenList(f.tmdbRecommendations, label + ".tmdbRecommendations");
  }
  if (f.tmdbId !== undefined) {
    rejectForbiddenText(String(f.tmdbId), label + ".tmdbId");
  }
  return f;
}

function mergeCanonicalFilmMetadata(existing: FilmSignal, incoming: FilmSignal): FilmSignal {
  return {
    ...existing,
    year: existing.year ?? incoming.year,
    uri: existing.uri ?? incoming.uri,
    genres: existing.genres.length >= incoming.genres.length ? existing.genres : incoming.genres,
    directors: existing.directors.length >= incoming.directors.length ? existing.directors : incoming.directors,
    countries: existing.countries.length >= incoming.countries.length ? existing.countries : incoming.countries,
    cast: (existing.cast ?? []).length >= (incoming.cast ?? []).length ? existing.cast : incoming.cast,
    keywords: (existing.keywords ?? []).length >= (incoming.keywords ?? []).length ? existing.keywords : incoming.keywords,
    tmdbRecommendations:
      (existing.tmdbRecommendations ?? []).length >= (incoming.tmdbRecommendations ?? []).length
        ? existing.tmdbRecommendations
        : incoming.tmdbRecommendations,
    runtimeMinutes: existing.runtimeMinutes ?? incoming.runtimeMinutes,
    tmdbId: existing.tmdbId ?? incoming.tmdbId,
    tmdbVoteAverage: existing.tmdbVoteAverage ?? incoming.tmdbVoteAverage,
    posterUrl: existing.posterUrl ?? incoming.posterUrl,
    slug: existing.slug ?? incoming.slug,
  };
}

function overlapRatioBps(values: string[] | undefined, targetSet: Set<string>, weightBps: bigint): bigint {
  if (!values || values.length === 0 || targetSet.size === 0) {
    return 0n;
  }
  let hits = 0n;
  let total = 0n;
  for (let i = 0; i < values.length; i += 1) {
    const norm = values[i].trim().toLowerCase();
    if (norm.length === 0) {
      continue;
    }
    total += 1n;
    if (targetSet.has(norm)) {
      hits += 1n;
    }
  }
  if (total === 0n) {
    return 0n;
  }
  return (weightBps * hits + total / 2n) / total;
}

function buildMemberTasteModel(
  user: UserTaste,
  idx: number,
  constraintsMap: Record<string, MemberWatchConstraints>,
): MemberTasteModel {
  if (typeof user !== "object" || user === null || Array.isArray(user)) {
    throw new TypeError("members[" + String(idx) + "] must be a UserTaste object");
  }
  requireNonEmptyString(user.id, "members[" + String(idx) + "].id");
  const handleClean = requireNonEmptyString(user.handle, "members[" + String(idx) + "].handle");
  requireNonEmptyString(user.displayName, "members[" + String(idx) + "].displayName");
  if (!Array.isArray(user.films)) {
    throw new TypeError("members[" + String(idx) + "].films must be an array");
  }

  const handleNorm = handleClean.toLowerCase();
  const filmMap = new Map<string, FilmSignal>();
  const lovedDirectors = new Set<string>();
  const lovedGenres = new Set<string>();
  const lovedKeywords = new Set<string>();
  const lovedCountries = new Set<string>();
  const lovedCast = new Set<string>();
  const recommendedTmdbIds = new Set<string>();
  const dislikedDirectors = new Set<string>();
  const dislikedGenres = new Set<string>();

  for (let fIdx = 0; fIdx < user.films.length; fIdx += 1) {
    const f = validateFilmSignal(
      user.films[fIdx],
      "members[" + String(idx) + "].films[" + String(fIdx) + "]",
    );
    filmMap.set(f.key, f);
    const watched = isWatchedFilm(f);
    const loved = watched && ((f.rating ?? 0) >= 4 || f.liked === true);
    const disliked = watched && f.rating !== undefined && f.rating <= 2;

    if (loved) {
      for (const d of f.directors) lovedDirectors.add(d.trim().toLowerCase());
      for (const g of f.genres) lovedGenres.add(g.trim().toLowerCase());
      for (const kw of f.keywords ?? []) lovedKeywords.add(kw.trim().toLowerCase());
      for (const c of f.countries) lovedCountries.add(c.trim().toLowerCase());
      for (const actor of f.cast ?? []) lovedCast.add(actor.trim().toLowerCase());
      for (const recId of f.tmdbRecommendations ?? []) recommendedTmdbIds.add(String(recId).trim());
    }
    if (disliked) {
      for (const d of f.directors) dislikedDirectors.add(d.trim().toLowerCase());
      for (const g of f.genres) dislikedGenres.add(g.trim().toLowerCase());
    }
  }

  const memberConf = constraintsMap[user.handle] ?? constraintsMap[handleNorm] ?? constraintsMap[user.id];
  const disagreementBps = toBigIntStrict(
    memberConf?.disagreementUtilityBps,
    0n,
    "memberConstraints[" + handleClean + "].disagreementUtilityBps",
  );
  const scaleBps = toBigIntStrict(
    memberConf?.utilityScaleBps,
    BPS_SCALE,
    "memberConstraints[" + handleClean + "].utilityScaleBps",
  );
  if (scaleBps <= 0n) {
    throw new RangeError("utilityScaleBps must be strictly positive");
  }

  return {
    user,
    handleNorm,
    filmMap,
    lovedDirectors,
    lovedGenres,
    lovedKeywords,
    lovedCountries,
    lovedCast,
    recommendedTmdbIds,
    dislikedDirectors,
    dislikedGenres,
    disagreementBps,
    scaleBps,
  };
}

function scoreFilmForMemberBps(film: FilmSignal, model: MemberTasteModel): bigint {
  const memberRecord = model.filmMap.get(film.key);
  const onWatchlist = Boolean(memberRecord?.watchlist && !isWatchedFilm(memberRecord));
  const watchlistScore = onWatchlist ? 3500n : 0n;
  const tmdbScore =
    film.tmdbId !== undefined && model.recommendedTmdbIds.has(String(film.tmdbId).trim())
      ? 2500n
      : 0n;
  const dirScore = overlapRatioBps(film.directors, model.lovedDirectors, 1800n);
  const kwScore = overlapRatioBps(film.keywords, model.lovedKeywords, 1000n);
  const genreScore = overlapRatioBps(film.genres, model.lovedGenres, 800n);
  const countryScore = overlapRatioBps(film.countries, model.lovedCountries, 200n);
  const castScore = overlapRatioBps(film.cast, model.lovedCast, 200n);

  const dislikeDirPenalty = overlapRatioBps(film.directors, model.dislikedDirectors, 1400n);
  const dislikeGenrePenalty = overlapRatioBps(film.genres, model.dislikedGenres, 600n);

  const rawBps =
    watchlistScore +
    tmdbScore +
    dirScore +
    kwScore +
    genreScore +
    countryScore +
    castScore -
    dislikeDirPenalty -
    dislikeGenrePenalty;

  return (rawBps * model.scaleBps) / BPS_SCALE;
}

/** Exact log-free BigInt Nash Bargaining product prod_m max(0n, u_m - d_m). */
export function computeGroupNashWelfareBigInt(
  utilitiesBps: readonly bigint[],
  disagreementsBps: readonly bigint[],
): { nashProduct: bigint; netUtilities: bigint[]; surpluses: bigint[] } {
  if (utilitiesBps.length === 0 || utilitiesBps.length !== disagreementsBps.length) {
    throw new RangeError("utilitiesBps and disagreementsBps must have matching non-zero length");
  }
  let prod = 1n;
  const netUtilities: bigint[] = [];
  const surpluses: bigint[] = [];
  for (let i = 0; i < utilitiesBps.length; i += 1) {
    const net = utilitiesBps[i] - disagreementsBps[i];
    netUtilities.push(net);
    if (net > 0n) {
      surpluses.push(net);
      prod *= net;
    } else {
      surpluses.push(0n);
      prod = 0n;
    }
  }
  return { nashProduct: prod, netUtilities, surpluses };
}

/** Exact Rawlsian Leximin comparator on net utility BigInt vectors (1 if a > b, -1 if a < b, 0 if equal). */
export function compareRawlsianLeximinBigInt(
  netA: readonly bigint[],
  netB: readonly bigint[],
): number {
  const sortedA = [...netA].sort((x, y) => (x < y ? -1 : x > y ? 1 : 0));
  const sortedB = [...netB].sort((x, y) => (x < y ? -1 : x > y ? 1 : 0));
  const len = Math.min(sortedA.length, sortedB.length);
  for (let i = 0; i < len; i += 1) {
    if (sortedA[i] > sortedB[i]) return 1;
    if (sortedA[i] < sortedB[i]) return -1;
  }
  return sortedA.length - sortedB.length;
}

function jaccardDisjointBps(listA: readonly string[], listB: readonly string[]): bigint {
  const setA = new Set(listA.map((s) => s.trim().toLowerCase()).filter(Boolean));
  const setB = new Set(listB.map((s) => s.trim().toLowerCase()).filter(Boolean));
  if (setA.size === 0 && setB.size === 0) {
    return 0n;
  }
  const union = new Set<string>([...setA, ...setB]);
  let inter = 0n;
  for (const item of setA) {
    if (setB.has(item)) {
      inter += 1n;
    }
  }
  const unionBig = BigInt(union.size);
  return ((unionBig - inter) * BPS_SCALE) / unionBig;
}

export function formatGroupWatchReason(
  pick: Pick<
    GroupWatchNightPick,
    "regime" | "mutualWatchlistCount" | "films" | "diversityBps"
  >,
  memberCount: number,
  language: Language,
): string {
  const isMarathon = pick.films.length === 2;
  if (pick.regime === "rawlsian-leximin-fallback") {
    return language === "tr"
      ? "Pozitif Nash fazlasi bulunamadi; Rawlsian leximin geri-dusme en dusuk uye uyumunu korudu."
      : "No positive Nash surplus existed; Rawlsian leximin fallback maximized the worst-off member fit.";
  }
  if (isMarathon) {
    return language === "tr"
      ? String(memberCount) +
          " kisilik cift-film maratonu: kesin BigInt Nash dengesi ve yonetmen/tur cesitliligi (" +
          String(pick.diversityBps) +
          " bps)."
      : String(memberCount) +
          "-member double feature: exact BigInt Nash balance with director/genre diversity (" +
          String(pick.diversityBps) +
          " bps).";
  }
  if (pick.mutualWatchlistCount === memberCount) {
    return language === "tr"
      ? "Tum " + String(memberCount) + " uyenin watchlistinde ve kimse henuz izlememis."
      : "On all " + String(memberCount) + " members' watchlists with zero prior viewings.";
  }
  return language === "tr"
    ? String(memberCount) +
        " uye icin izlenmemis Nash mutabakat secimi (" +
        String(pick.mutualWatchlistCount) +
        " watchlist eslesmesi)."
    : "Unseen Nash consensus pick across " +
        String(memberCount) +
        " members (" +
        String(pick.mutualWatchlistCount) +
        " watchlist matches).";
}

/** Pure zero-dependency FIPS 180-4 SHA-256 over UTF-8 canonical JSON (works in MV3 browser + Node). */
const SHA256_K: readonly number[] = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

function rotr32(x: number, n: number): number {
  return (x >>> n) | (x << (32 - n));
}

export function sha256Utf8Hex(input: string): string {
  rejectForbiddenText(input, "sha256_input");
  const bytes = new TextEncoder().encode(input);
  const bitLenHi = Math.floor((bytes.length * 8) / 0x100000000);
  const bitLenLo = (bytes.length * 8) >>> 0;
  const paddedLen = ((bytes.length + 9 + 63) >> 6) << 6;
  const buf = new Uint8Array(paddedLen);
  buf.set(bytes);
  buf[bytes.length] = 0x80;
  const view = new DataView(buf.buffer);
  view.setUint32(paddedLen - 8, bitLenHi, false);
  view.setUint32(paddedLen - 4, bitLenLo, false);

  let h0 = 0x6a09e667;
  let h1 = 0xbb67ae85;
  let h2 = 0x3c6ef372;
  let h3 = 0xa54ff53a;
  let h4 = 0x510e527f;
  let h5 = 0x9b05688c;
  let h6 = 0x1f83d9ab;
  let h7 = 0x5be0cd19;

  const w = new Uint32Array(64);
  for (let offset = 0; offset < paddedLen; offset += 64) {
    for (let i = 0; i < 16; i += 1) {
      w[i] = view.getUint32(offset + i * 4, false);
    }
    for (let i = 16; i < 64; i += 1) {
      const s0 = rotr32(w[i - 15], 7) ^ rotr32(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr32(w[i - 2], 17) ^ rotr32(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }

    let a = h0;
    let b = h1;
    let c = h2;
    let d = h3;
    let e = h4;
    let f = h5;
    let g = h6;
    let h = h7;

    for (let i = 0; i < 64; i += 1) {
      const S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
      const ch = (e & f) ^ (~e & g);
      const temp1 = (h + S1 + ch + SHA256_K[i] + w[i]) >>> 0;
      const S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (S0 + maj) >>> 0;

      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }

    h0 = (h0 + a) >>> 0;
    h1 = (h1 + b) >>> 0;
    h2 = (h2 + c) >>> 0;
    h3 = (h3 + d) >>> 0;
    h4 = (h4 + e) >>> 0;
    h5 = (h5 + f) >>> 0;
    h6 = (h6 + g) >>> 0;
    h7 = (h7 + h) >>> 0;
  }

  return [h0, h1, h2, h3, h4, h5, h6, h7]
    .map((word) => word.toString(16).padStart(8, "0"))
    .join("");
}

function compareUtf16CodeUnits(a: string, b: string): number {
  const len = Math.min(a.length, b.length);
  for (let i = 0; i < len; i += 1) {
    const diff = a.charCodeAt(i) - b.charCodeAt(i);
    if (diff !== 0) return diff;
  }
  return a.length - b.length;
}

export function canonicalizeJsonRfc8785(value: unknown): string {
  if (value === null) return "null";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "number") {
    if (!Number.isFinite(value)) {
      throw new RangeError("RFC 8785 forbids non-finite numbers");
    }
    return Object.is(value, -0) ? "0" : String(value);
  }
  if (typeof value === "string") {
    rejectForbiddenText(value, "jcs_string");
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return "[" + value.map((item) => canonicalizeJsonRfc8785(item)).join(",") + "]";
  }
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    const keys = Object.keys(record)
      .filter((k) => record[k] !== undefined)
      .sort(compareUtf16CodeUnits);
    const parts = keys.map((k) => {
      rejectForbiddenText(k, "jcs_key");
      return JSON.stringify(k) + ":" + canonicalizeJsonRfc8785(record[k]);
    });
    return "{" + parts.join(",") + "}";
  }
  throw new TypeError("Unsupported JCS value type");
}

export function selectGroupWatchNight(
  members: readonly UserTaste[],
  options: GroupWatchNightOptions = {},
): GroupWatchNightResult {
  if (!Array.isArray(members)) {
    throw new TypeError("members must be an array of UserTaste objects");
  }
  const maxMembers = options.maxMembers ?? DEFAULT_MAX_MEMBERS;
  if (!Number.isInteger(maxMembers) || maxMembers < 2) {
    throw new RangeError("maxMembers must be an integer >= 2");
  }
  if (members.length < 2 || members.length > maxMembers) {
    throw new RangeError("members length must be between 2 and " + String(maxMembers));
  }

  const slateSize = options.slateSize ?? 1;
  if (slateSize !== 1 && slateSize !== 2) {
    throw new RangeError("slateSize must be 1 or 2");
  }
  const language: Language = options.language ?? "en";
  if (language !== "tr" && language !== "en") {
    throw new RangeError("language must be 'tr' or 'en'");
  }
  const minAllowedRating = options.minAllowedRating ?? DEFAULT_MIN_ALLOWED_RATING;
  if (typeof minAllowedRating !== "number" || !Number.isFinite(minAllowedRating) || minAllowedRating < 0 || minAllowedRating > 5) {
    throw new RangeError("minAllowedRating must be a finite number in [0, 5]");
  }
  const diversityWeightNum = options.diversityWeightBps ?? DEFAULT_DIVERSITY_WEIGHT_BPS;
  if (!Number.isInteger(diversityWeightNum) || diversityWeightNum < 0 || diversityWeightNum > 10000) {
    throw new RangeError("diversityWeightBps must be an integer in [0, 10000]");
  }
  const diversityWeightBps = BigInt(diversityWeightNum);
  const topLimit = options.topLimit ?? DEFAULT_TOP_LIMIT;
  if (!Number.isInteger(topLimit) || topLimit < 1) {
    throw new RangeError("topLimit must be a positive integer");
  }

  const constraintsMap = options.memberConstraints ?? {};
  const models: MemberTasteModel[] = [];
  const seenIds = new Set<string>();
  const seenHandles = new Set<string>();

  for (let i = 0; i < members.length; i += 1) {
    const m = buildMemberTasteModel(members[i], i, constraintsMap);
    if (seenIds.has(m.user.id)) {
      throw new RangeError("DUPLICATE_MEMBER_ID:" + m.user.id);
    }
    if (seenHandles.has(m.handleNorm)) {
      throw new RangeError("DUPLICATE_MEMBER_HANDLE:" + m.handleNorm);
    }
    seenIds.add(m.user.id);
    seenHandles.add(m.handleNorm);
    models.push(m);
  }

  const forbiddenGenres = new Set<string>(normalizeTokenList(options.excludedGenres, "excludedGenres"));
  let effectiveMaxFilmMinutes: number | undefined = options.maxRuntimeMinutes;
  if (effectiveMaxFilmMinutes !== undefined) {
    if (typeof effectiveMaxFilmMinutes !== "number" || !Number.isFinite(effectiveMaxFilmMinutes) || effectiveMaxFilmMinutes <= 0) {
      throw new RangeError("maxRuntimeMinutes must be a positive finite number");
    }
  }
  const maxTotalMinutes = options.maxTotalRuntimeMinutes;
  if (maxTotalMinutes !== undefined) {
    if (typeof maxTotalMinutes !== "number" || !Number.isFinite(maxTotalMinutes) || maxTotalMinutes <= 0) {
      throw new RangeError("maxTotalRuntimeMinutes must be a positive finite number");
    }
  }

  for (const m of models) {
    const mc = constraintsMap[m.user.handle] ?? constraintsMap[m.handleNorm] ?? constraintsMap[m.user.id];
    if (mc?.excludedGenres !== undefined) {
      for (const g of normalizeTokenList(mc.excludedGenres, "memberConstraints.excludedGenres")) {
        forbiddenGenres.add(g);
      }
    }
    if (mc?.maxRuntimeMinutes !== undefined) {
      if (typeof mc.maxRuntimeMinutes !== "number" || !Number.isFinite(mc.maxRuntimeMinutes) || mc.maxRuntimeMinutes <= 0) {
        throw new RangeError("member maxRuntimeMinutes must be a positive finite number");
      }
      effectiveMaxFilmMinutes =
        effectiveMaxFilmMinutes === undefined
          ? mc.maxRuntimeMinutes
          : Math.min(effectiveMaxFilmMinutes, mc.maxRuntimeMinutes);
    }
  }

  const universeMap = new Map<string, FilmSignal>();
  for (const m of models) {
    for (const f of m.user.films) {
      if (f.watchlist && !isWatchedFilm(f)) {
        const prev = universeMap.get(f.key);
        universeMap.set(f.key, prev ? mergeCanonicalFilmMetadata(prev, f) : f);
      }
    }
  }
  if (options.candidatePool !== undefined) {
    if (!Array.isArray(options.candidatePool)) {
      throw new TypeError("candidatePool must be an array of FilmSignal objects");
    }
    for (let i = 0; i < options.candidatePool.length; i += 1) {
      const cf = validateFilmSignal(options.candidatePool[i], "candidatePool[" + String(i) + "]");
      const prev = universeMap.get(cf.key);
      universeMap.set(cf.key, prev ? mergeCanonicalFilmMetadata(prev, cf) : cf);
    }
  }
  for (const [key, baseFilm] of universeMap.entries()) {
    let merged = baseFilm;
    for (const m of models) {
      const mf = m.filmMap.get(key);
      if (mf) {
        merged = mergeCanonicalFilmMetadata(merged, mf);
      }
    }
    universeMap.set(key, merged);
  }

  const strictGenres = options.strictGenresWhenRestricted ?? true;
  const eligible: EligibleFilmEntry[] = [];
  const vetoedFilms: VetoedFilmRecord[] = [];

  const sortedCandidateKeys = [...universeMap.keys()].sort(compareUtf16CodeUnits);
  for (const key of sortedCandidateKeys) {
    const film = universeMap.get(key)!;
    const reasons: string[] = [];
    let watchlistCount = 0;

    for (const m of models) {
      const mf = m.filmMap.get(key);
      if (!mf) continue;
      if (mf.rating !== undefined && mf.rating < minAllowedRating) {
        reasons.push("VETO_LOW_RATING:" + m.handleNorm);
      }
      if (isWatchedFilm(mf)) {
        reasons.push("VETO_ALREADY_WATCHED:" + m.handleNorm);
      } else if (mf.watchlist) {
        watchlistCount += 1;
      }
    }

    if (forbiddenGenres.size > 0) {
      const normGenres = film.genres.map((g) => g.trim().toLowerCase()).filter(Boolean);
      if (strictGenres && normGenres.length === 0) {
        reasons.push("VETO_MISSING_GENRES_UNDER_RESTRICTION");
      }
      for (const g of normGenres) {
        if (forbiddenGenres.has(g)) {
          reasons.push("VETO_FORBIDDEN_GENRE:" + g);
        }
      }
    }

    const runtimeGateActive = effectiveMaxFilmMinutes !== undefined || maxTotalMinutes !== undefined;
    if (runtimeGateActive) {
      if (film.runtimeMinutes === undefined || !Number.isFinite(film.runtimeMinutes) || film.runtimeMinutes <= 0) {
        reasons.push("VETO_MISSING_OR_INVALID_RUNTIME");
      } else if (effectiveMaxFilmMinutes !== undefined && film.runtimeMinutes > effectiveMaxFilmMinutes) {
        reasons.push("VETO_EXCEEDS_MAX_RUNTIME");
      }
    }

    if (reasons.length > 0) {
      vetoedFilms.push({ key: film.key, title: film.title, reasons });
      continue;
    }

    const memberUtilitiesBps = models.map((m) => scoreFilmForMemberBps(film, m));
    eligible.push({
      film,
      watchlistMemberCount: watchlistCount,
      memberUtilitiesBps,
    });
  }

  const disagreementsBps = models.map((m) => m.disagreementBps);
  const requireDistinctDirs = options.requireDistinctDirectorsInMarathon ?? false;

  type EvaluatedSlate = {
    entries: EligibleFilmEntry[];
    slateKeys: string[];
    nashProduct: bigint;
    totalWelfare: bigint;
    hasPositiveNash: boolean;
    netUtilities: bigint[];
    rawUtilities: bigint[];
    sumNet: bigint;
    diversityBps: bigint;
    dirDisjointBps: bigint;
    genreDisjointBps: bigint;
    totalRuntime: number;
    mutualWatchlistCount: number;
  };

  const evaluatedSlates: EvaluatedSlate[] = [];

  if (slateSize === 1) {
    for (const entry of eligible) {
      const { nashProduct, netUtilities } = computeGroupNashWelfareBigInt(
        entry.memberUtilitiesBps,
        disagreementsBps,
      );
      const sumNet = netUtilities.reduce((acc, v) => acc + v, 0n);
      evaluatedSlates.push({
        entries: [entry],
        slateKeys: [entry.film.key],
        nashProduct,
        totalWelfare: nashProduct * BPS_SCALE,
        hasPositiveNash: nashProduct > 0n,
        netUtilities,
        rawUtilities: [...entry.memberUtilitiesBps],
        sumNet,
        diversityBps: 0n,
        dirDisjointBps: 0n,
        genreDisjointBps: 0n,
        totalRuntime: entry.film.runtimeMinutes ?? 0,
        mutualWatchlistCount: entry.watchlistMemberCount,
      });
    }
  } else {
    for (let i = 0; i < eligible.length; i += 1) {
      for (let j = i + 1; j < eligible.length; j += 1) {
        const e1 = eligible[i];
        const e2 = eligible[j];
        const totalRuntime = (e1.film.runtimeMinutes ?? 0) + (e2.film.runtimeMinutes ?? 0);
        if (maxTotalMinutes !== undefined && totalRuntime > maxTotalMinutes) {
          continue;
        }
        const dirDisjoint = jaccardDisjointBps(e1.film.directors, e2.film.directors);
        if (requireDistinctDirs && dirDisjoint < BPS_SCALE) {
          continue;
        }
        const genreDisjoint = jaccardDisjointBps(e1.film.genres, e2.film.genres);
        const diversityBps = (dirDisjoint * 6000n + genreDisjoint * 4000n) / BPS_SCALE;

        const pairUtilities = models.map(
          (_, mIdx) => e1.memberUtilitiesBps[mIdx] + e2.memberUtilitiesBps[mIdx],
        );
        const { nashProduct, netUtilities } = computeGroupNashWelfareBigInt(
          pairUtilities,
          disagreementsBps,
        );
        const multiplier = BPS_SCALE + (diversityWeightBps * diversityBps) / BPS_SCALE;
        const totalWelfare = nashProduct * multiplier;
        const sumNet = netUtilities.reduce((acc, v) => acc + v, 0n);
        const mutualCount = Math.min(e1.watchlistMemberCount, e2.watchlistMemberCount);

        evaluatedSlates.push({
          entries: [e1, e2],
          slateKeys: [e1.film.key, e2.film.key],
          nashProduct,
          totalWelfare,
          hasPositiveNash: totalWelfare > 0n,
          netUtilities,
          rawUtilities: pairUtilities,
          sumNet,
          diversityBps,
          dirDisjointBps: dirDisjoint,
          genreDisjointBps: genreDisjoint,
          totalRuntime,
          mutualWatchlistCount: mutualCount,
        });
      }
    }
  }

  const anyPositiveNash = evaluatedSlates.some((s) => s.hasPositiveNash);
  evaluatedSlates.sort((a, b) => {
    if (a.hasPositiveNash !== b.hasPositiveNash) {
      return a.hasPositiveNash ? -1 : 1;
    }
    if (a.hasPositiveNash) {
      if (a.totalWelfare !== b.totalWelfare) {
        return a.totalWelfare > b.totalWelfare ? -1 : 1;
      }
      const lex = compareRawlsianLeximinBigInt(a.netUtilities, b.netUtilities);
      if (lex !== 0) return -lex;
      if (a.diversityBps !== b.diversityBps) {
        return a.diversityBps > b.diversityBps ? -1 : 1;
      }
    } else {
      const lex = compareRawlsianLeximinBigInt(a.netUtilities, b.netUtilities);
      if (lex !== 0) return -lex;
      if (a.diversityBps !== b.diversityBps) {
        return a.diversityBps > b.diversityBps ? -1 : 1;
      }
      if (a.sumNet !== b.sumNet) {
        return a.sumNet > b.sumNet ? -1 : 1;
      }
    }
    if (a.totalRuntime !== b.totalRuntime) {
      return a.totalRuntime - b.totalRuntime;
    }
    return compareUtf16CodeUnits(a.slateKeys.join("|"), b.slateKeys.join("|"));
  });

  const globalRegime: GroupWatchNightResult["regime"] =
    evaluatedSlates.length === 0
      ? "empty"
      : anyPositiveNash
        ? "nash-bargaining"
        : "rawlsian-leximin-fallback";

  const selectedSlates = evaluatedSlates.slice(0, topLimit);
  const picks: GroupWatchNightPick[] = selectedSlates.map((s) => {
    const pickRegime: GroupWatchNightPick["regime"] = s.hasPositiveNash
      ? "nash-bargaining"
      : "rawlsian-leximin-fallback";
    const memberUtilitiesObj: Record<string, number> = {};
    const memberNetObj: Record<string, number> = {};
    for (let mIdx = 0; mIdx < models.length; mIdx += 1) {
      const handle = models[mIdx].user.handle;
      memberUtilitiesObj[handle] = Number(s.rawUtilities[mIdx]);
      memberNetObj[handle] = Number(s.netUtilities[mIdx]);
    }
    const leximinSorted = [...s.netUtilities]
      .sort((x, y) => (x < y ? -1 : x > y ? 1 : 0))
      .map((v) => Number(v));

    const draftPick = {
      films: s.entries.map((e) => e.film),
      slateKeys: s.slateKeys,
      regime: pickRegime,
      nashProductBigInt: s.nashProduct.toString(10),
      totalWelfareBigInt: s.totalWelfare.toString(10),
      diversityBps: Number(s.diversityBps),
      directorDisjointBps: Number(s.dirDisjointBps),
      genreDisjointBps: Number(s.genreDisjointBps),
      totalRuntimeMinutes: s.totalRuntime,
      mutualWatchlistCount: s.mutualWatchlistCount,
      memberUtilitiesBps: memberUtilitiesObj,
      memberNetUtilitiesBps: memberNetObj,
      leximinProfileBps: leximinSorted,
      reason: "",
    };
    draftPick.reason = formatGroupWatchReason(draftPick, models.length, language);
    return draftPick;
  });

  const unsignedPayload = {
    ok: picks.length > 0,
    currencyPolicy: "USD_ONLY" as const,
    memberCount: models.length,
    slateSize,
    regime: globalRegime,
    eligibleFilmCount: eligible.length,
    vetoedFilmCount: vetoedFilms.length,
    picks,
    vetoedFilms,
  };
  const canonicalJcs = canonicalizeJsonRfc8785(unsignedPayload);
  const receiptSha256 = sha256Utf8Hex(canonicalJcs);
  const receiptId = "TTWN-" + receiptSha256.slice(0, 12).toUpperCase();

  return {
    ...unsignedPayload,
    receiptId,
    receiptSha256,
  };
}
