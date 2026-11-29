import { createServer } from "node:http";
import { mkdir, readdir, readFile, rename, rm, stat, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { XMLParser } from "fast-xml-parser";
import { load } from "cheerio";
import JSZip from "jszip";
import { enforceRequestPolicy } from "./server/request-policy.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const distDir = process.env.TASTETWIN_DIST_DIR
  ? path.resolve(process.env.TASTETWIN_DIST_DIR)
  : path.join(__dirname, "dist");
const dataDir = process.env.TASTETWIN_DATA_DIR
  ? path.resolve(process.env.TASTETWIN_DATA_DIR)
  : path.join(__dirname, "data");
const bridgeCacheFile = path.join(dataDir, "bridge-cache.json");
const tmdbCacheFile = path.join(dataDir, "tmdb-cache.json");
const scanStateFile = path.join(dataDir, "scan-state.json");
const preparedExtensionDir = path.join(dataDir, "chrome-extension");
const settingsFile = path.join(dataDir, "settings.json");
const filmRatingsFile = path.join(dataDir, "film-ratings.json");
const MAX_SCRAPED_FILMS_PER_MEMBER = 20000;
const MAX_RATINGS_REQUEST_HANDLES = 500;
const CLOUD_BACKUP_SUBDIR = "TasteTwin";
const CLOUD_BACKUP_LATEST = "tastetwin-latest.json";
const CLOUD_BACKUP_KEEP = 14;
const CLOUD_BACKUP_MAX_BYTES = 250 * 1024 * 1024;
const port = Number(process.env.PORT ?? 5173);
const parser = new XMLParser({
  ignoreAttributes: false,
  trimValues: true,
});
const execFileAsync = promisify(execFile);
const browserUserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36";
const socialCache = new Map();
const bridgeCache = new Map();
const tmdbCache = new Map();
// Full public film ratings read by the extension, keyed by member handle.
const filmRatings = new Map();
let filmRatingsWriteTimer;
let pendingExtensionScan;
let pendingManageAction;
let relationshipEvents = [];
// Live scan telemetry from the browser extension. The scan itself runs inside
// the user's Letterboxd tab, so the app can only know it is alive by how fresh
// this record is. Anything older than SCAN_STALE_MS is reported as stalled.
const scanProgressByHandle = new Map();
const scanCheckpoints = new Map();
const scanCancelRequests = new Map();
const SCAN_STALE_MS = 90 * 1000;
let scanStateWriteTimer;
const SOCIAL_CACHE_MS = 5 * 60 * 1000;
const BRIDGE_CACHE_MS = 30 * 24 * 60 * 60 * 1000;
const PUBLIC_SOCIAL_PAGE_LIMIT = 8;
const PENDING_SCAN_MS = 15 * 60 * 1000;
const PENDING_MANAGE_MS = 10 * 60 * 1000;

await Promise.all([restoreBridgeCache(), restoreTmdbCache(), restoreScanState(), restoreFilmRatings()]);
await refreshPreparedExtension();

const server = createServer(async (req, res) => {
  try {
    if (!enforceRequestPolicy(req, res, server.address().port)) return;
    const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "127.0.0.1"}`);

    if (url.pathname === "/api/extension/request-scan" && req.method === "POST") {
      if (req.headers["x-tastetwin-request"] !== "app") {
        sendJson(res, 403, { error: "app_request_required" });
        return;
      }
      const body = await readJsonBody(req);
      const handle = String(body.handle ?? "").trim().replace(/^@/, "").toLowerCase();
      if (!/^[a-z0-9_-]{2,32}$/.test(handle)) {
        sendJson(res, 400, { error: "invalid_handle" });
        return;
      }
      pendingExtensionScan = {
        handle,
        mode: "full",
        resume: body.resume === true,
        requestedAt: new Date().toISOString(),
        expiresAt: Date.now() + PENDING_SCAN_MS,
      };
      scanCancelRequests.delete(handle);
      sendJson(res, 200, { ok: true, ...pendingExtensionScan });
      return;
    }

    if (url.pathname === "/api/extension/request-ratings" && req.method === "POST") {
      if (req.headers["x-tastetwin-request"] !== "app") {
        sendJson(res, 403, { error: "app_request_required" });
        return;
      }
      const body = await readJsonBody(req);
      const handle = normalizeHandle(body.handle);
      const handles = [...new Set((Array.isArray(body.handles) ? body.handles : []).map(normalizeHandle).filter(Boolean))]
        .slice(0, MAX_RATINGS_REQUEST_HANDLES);
      if (!handle || !handles.length) {
        sendJson(res, 400, { error: "invalid_ratings_request" });
        return;
      }
      pendingExtensionScan = {
        handle,
        mode: "ratings",
        handles,
        maxPages: Math.min(40, Math.max(1, Number.parseInt(body.maxPages, 10) || 8)),
        requestedAt: new Date().toISOString(),
        expiresAt: Date.now() + PENDING_SCAN_MS,
      };
      scanCancelRequests.delete(handle);
      sendJson(res, 200, { ok: true, handle, mode: "ratings", members: handles.length, requestedAt: pendingExtensionScan.requestedAt });
      return;
    }

    if (url.pathname === "/api/extension/film-ratings" && req.method === "POST") {
      const body = await readJsonBody(req, 16 * 1024 * 1024);
      const handle = normalizeHandle(body.handle);
      if (!handle || !Array.isArray(body.films)) {
        sendJson(res, 400, { error: "invalid_film_ratings" });
        return;
      }
      const films = sanitizeScrapedFilms(body.films);
      filmRatings.set(handle, {
        handle,
        scannedAt: typeof body.scannedAt === "string" ? body.scannedAt : new Date().toISOString(),
        complete: body.complete === true,
        pages: Number.isFinite(Number(body.pages)) ? Number(body.pages) : undefined,
        films,
      });
      queueFilmRatingsWrite();
      sendJson(res, 200, { ok: true, handle, films: films.length });
      return;
    }

    if (url.pathname === "/api/letterboxd/film-ratings" && req.method === "GET") {
      const requested = (url.searchParams.get("handles") ?? "").split(/[,\s]+/).map(normalizeHandle).filter(Boolean);
      const since = Date.parse(url.searchParams.get("since") ?? "");
      const entries = (requested.length ? requested.map((handle) => filmRatings.get(handle)) : [...filmRatings.values()])
        .filter((entry) => entry && (!Number.isFinite(since) || Date.parse(entry.scannedAt) >= since));
      sendJson(res, 200, { members: entries.map(filmRatingsToUser) });
      return;
    }

    if (url.pathname === "/api/extension/claim-scan" && req.method === "POST") {
      const body = await readJsonBody(req);
      const handle = String(body.handle ?? "").trim().replace(/^@/, "").toLowerCase();
      const pending =
        pendingExtensionScan &&
        pendingExtensionScan.expiresAt > Date.now() &&
        pendingExtensionScan.handle === handle
          ? pendingExtensionScan
          : undefined;
      if (pending) pendingExtensionScan = undefined;
      sendJson(
        res,
        200,
        pending
          ? {
              pending: true,
              mode: pending.mode,
              resume: pending.resume === true,
              requestedAt: pending.requestedAt,
              ...(pending.mode === "ratings" ? { handles: pending.handles, maxPages: pending.maxPages } : {}),
            }
          : { pending: false },
      );
      return;
    }

    if (url.pathname === "/api/extension/request-manage" && req.method === "POST") {
      if (req.headers["x-tastetwin-request"] !== "app") {
        sendJson(res, 403, { error: "app_request_required" });
        return;
      }
      const body = await readJsonBody(req);
      const handle = String(body.handle ?? "").trim().replace(/^@/, "").toLowerCase();
      const action = body.action === "follow" ? "follow" : body.action === "unfollow" ? "unfollow" : "";
      if (!/^[a-z0-9_-]{2,32}$/.test(handle) || !action) {
        sendJson(res, 400, { error: "invalid_manage_request" });
        return;
      }
      pendingManageAction = {
        handle,
        action,
        requestedAt: new Date().toISOString(),
        expiresAt: Date.now() + PENDING_MANAGE_MS,
      };
      sendJson(res, 200, { ok: true, ...pendingManageAction });
      return;
    }

    if (url.pathname === "/api/extension/claim-manage" && req.method === "POST") {
      const body = await readJsonBody(req);
      const handle = String(body.handle ?? "").trim().replace(/^@/, "").toLowerCase();
      const pending =
        pendingManageAction &&
        pendingManageAction.expiresAt > Date.now() &&
        pendingManageAction.handle === handle
          ? pendingManageAction
          : undefined;
      if (pending) pendingManageAction = undefined;
      sendJson(res, 200, pending ? { pending: true, action: pending.action } : { pending: false });
      return;
    }

    if (url.pathname === "/api/letterboxd/relationship-event" && req.method === "POST") {
      const body = await readJsonBody(req);
      const handle = String(body.handle ?? "").trim().replace(/^@/, "").toLowerCase();
      const action = body.action === "follow" ? "follow" : body.action === "unfollow" ? "unfollow" : "";
      if (!/^[a-z0-9_-]{2,32}$/.test(handle) || !action) {
        sendJson(res, 400, { error: "invalid_relationship_event" });
        return;
      }
      const event = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        handle,
        action,
        occurredAt: new Date().toISOString(),
      };
      relationshipEvents.push(event);
      if (relationshipEvents.length > 5000) relationshipEvents.splice(0, relationshipEvents.length - 5000);
      queueScanStateWrite();
      sendJson(res, 200, { ok: true, event });
      return;
    }

    if (url.pathname === "/api/letterboxd/relationship-events" && req.method === "GET") {
      const since = Date.parse(url.searchParams.get("since") ?? "");
      const events = Number.isFinite(since)
        ? relationshipEvents.filter((event) => Date.parse(event.occurredAt) > since)
        : relationshipEvents.slice(-50);
      sendJson(res, 200, { events });
      return;
    }

    if (url.pathname === "/api/extension/progress" && req.method === "POST") {
      const body = await readJsonBody(req);
      const handle = normalizeHandle(body.handle ?? body.payload?.handle);
      if (!handle) {
        sendJson(res, 200, { ok: true, cancelRequested: false });
        return;
      }
      const progress = {
        state: String(body.state ?? "unknown").slice(0, 40),
        phase: String(body.phase ?? "").slice(0, 40),
        percent: Math.max(0, Math.min(100, Number(body.percent) || 0)),
        text: String(body.text ?? "").slice(0, 400),
        hint: String(body.hint ?? "").slice(0, 400),
        code: String(body.code ?? "").slice(0, 60),
        current: Number.isFinite(Number(body.current)) ? Number(body.current) : undefined,
        total: Number.isFinite(Number(body.total)) ? Number(body.total) : undefined,
        nodes: Number.isFinite(Number(body.nodes)) ? Number(body.nodes) : undefined,
        candidates: Number.isFinite(Number(body.candidates)) ? Number(body.candidates) : undefined,
        failedConnectors: Number.isFinite(Number(body.failedConnectors)) ? Number(body.failedConnectors) : undefined,
        handle,
        mode: ["social", "ratings"].includes(body.mode) ? body.mode : "full",
        startedAt: isoOrUndefined(body.startedAt),
        updatedAt: isoOrUndefined(body.updatedAt) ?? new Date().toISOString(),
        receivedAt: new Date().toISOString(),
      };
      scanProgressByHandle.set(handle, progress);
      const cancelRequested = Boolean(scanCancelRequests.get(handle));
      if (cancelRequested && ["cancelled", "error", "complete", "interrupted"].includes(progress.state)) {
        scanCancelRequests.delete(handle);
      }
      queueScanStateWrite();
      sendJson(res, 200, { ok: true, cancelRequested });
      return;
    }

    if (url.pathname === "/api/extension/progress" && req.method === "GET") {
      const handle = normalizeHandle(url.searchParams.get("handle"));
      const progress = handle ? scanProgressByHandle.get(handle) : undefined;
      const checkpoint = handle ? scanCheckpoints.get(handle) : undefined;
      sendJson(res, 200, {
        progress: progress ? { ...progress, ...scanFreshness(progress) } : undefined,
        checkpoint: summarizeCheckpoint(checkpoint),
        cancelRequested: handle ? Boolean(scanCancelRequests.get(handle)) : false,
      });
      return;
    }

    if (url.pathname === "/api/extension/cancel-scan" && req.method === "POST") {
      if (req.headers["x-tastetwin-request"] !== "app") {
        sendJson(res, 403, { error: "app_request_required" });
        return;
      }
      const body = await readJsonBody(req);
      const handle = normalizeHandle(body.handle);
      if (!handle) {
        sendJson(res, 400, { error: "invalid_handle" });
        return;
      }
      scanCancelRequests.set(handle, new Date().toISOString());
      sendJson(res, 200, { ok: true, handle });
      return;
    }

    if (url.pathname === "/api/extension/checkpoint" && req.method === "POST") {
      const body = await readJsonBody(req);
      const handle = normalizeHandle(body.handle);
      if (!handle) {
        sendJson(res, 400, { error: "invalid_handle" });
        return;
      }
      scanCheckpoints.set(handle, { ...body, handle, savedAt: new Date().toISOString() });
      queueScanStateWrite();
      console.log("[scan] checkpoint saved", {
        handle,
        connector: body.connectorIndex,
        of: Array.isArray(body.connectors) ? body.connectors.length : 0,
        candidates: Array.isArray(body.candidates) ? body.candidates.length : 0,
      });
      sendJson(res, 200, { ok: true });
      return;
    }

    if (url.pathname === "/api/extension/checkpoint" && req.method === "GET") {
      const handle = normalizeHandle(url.searchParams.get("handle"));
      sendJson(res, 200, { checkpoint: handle ? scanCheckpoints.get(handle) : undefined });
      return;
    }

    if (url.pathname === "/api/extension/checkpoint" && req.method === "DELETE") {
      const handle = normalizeHandle(url.searchParams.get("handle"));
      if (handle) scanCheckpoints.delete(handle);
      queueScanStateWrite();
      sendJson(res, 200, { ok: true });
      return;
    }

    if (url.pathname === "/api/system/prepare-extension" && req.method === "POST") {
      if (req.headers["x-tastetwin-request"] !== "app") {
        sendJson(res, 403, { error: "app_request_required" });
        return;
      }
      await extractBundledExtension();
      if (process.platform === "win32" && process.env.TASTETWIN_NO_OPEN !== "1") {
        execFile("explorer.exe", [preparedExtensionDir], () => undefined);
      }
      sendJson(res, 200, { ok: true, path: preparedExtensionDir });
      return;
    }

    if (url.pathname.startsWith("/api/system/cloud-backup")) {
      // Backups hold the whole archive: only the TasteTwin window may touch them,
      // never an installed extension.
      if (req.headers["x-tastetwin-request"] !== "app" || String(req.headers.origin ?? "").startsWith("chrome-extension://")) {
        sendJson(res, 403, { error: "app_request_required" });
        return;
      }
      if (url.pathname === "/api/system/cloud-backup" && req.method === "GET") {
        sendJson(res, 200, await cloudBackupStatus());
        return;
      }
      if (url.pathname === "/api/system/cloud-backup/config" && req.method === "POST") {
        const body = await readJsonBody(req);
        const folder = typeof body.folder === "string" ? body.folder.trim() : "";
        if (folder) {
          if (!path.isAbsolute(folder)) {
            sendJson(res, 400, { error: "folder_not_absolute" });
            return;
          }
          const info = await stat(folder).catch(() => undefined);
          if (!info?.isDirectory()) {
            sendJson(res, 400, { error: "folder_not_found" });
            return;
          }
        }
        await saveSettings({ ...(await loadSettings()), cloudBackupFolder: folder ? path.resolve(folder) : undefined });
        sendJson(res, 200, await cloudBackupStatus());
        return;
      }
      if (url.pathname === "/api/system/cloud-backup" && req.method === "POST") {
        const folder = (await loadSettings()).cloudBackupFolder;
        if (!folder) {
          sendJson(res, 409, { error: "folder_not_configured" });
          return;
        }
        const body = await readJsonBody(req, CLOUD_BACKUP_MAX_BYTES);
        if (body.format !== "tastetwin-backup" || !body.state || typeof body.state !== "object") {
          sendJson(res, 400, { error: "invalid_backup" });
          return;
        }
        sendJson(res, 200, await writeCloudBackup(folder, body));
        return;
      }
      if (url.pathname === "/api/system/cloud-backup/latest" && req.method === "GET") {
        const folder = (await loadSettings()).cloudBackupFolder;
        if (!folder) {
          sendJson(res, 409, { error: "folder_not_configured" });
          return;
        }
        const content = await readFile(path.join(folder, CLOUD_BACKUP_SUBDIR, CLOUD_BACKUP_LATEST)).catch(() => undefined);
        if (!content) {
          sendJson(res, 404, { error: "backup_not_found" });
          return;
        }
        sendText(res, 200, content, "application/json; charset=utf-8");
        return;
      }
    }

    if (url.pathname === "/api/tmdb/validate" && req.method === "POST") {
      const body = await readJsonBody(req);
      const token = normalizeTmdbToken(body.token);
      await tmdbFetch("/authentication", token);
      sendJson(res, 200, { ok: true });
      return;
    }

    if (url.pathname === "/api/tmdb/enrich" && req.method === "POST") {
      const body = await readJsonBody(req);
      const token = normalizeTmdbToken(body.token);
      if (!Array.isArray(body.films) || body.films.length > 50) {
        sendJson(res, 400, { error: "films_required_or_batch_too_large" });
        return;
      }
      const results = [];
      for (const rawFilm of body.films) {
        const key = String(rawFilm?.key ?? "").slice(0, 300);
        const title = String(rawFilm?.title ?? "").trim().slice(0, 300);
        const year = Number.parseInt(rawFilm?.year, 10) || undefined;
        if (!key || !title) continue;
        const cacheKey = `${title.toLowerCase()}|${year ?? ""}`;
        let metadata = tmdbCache.get(cacheKey);
        if (!metadata || metadata.metadataVersion !== 2) {
          metadata = await fetchTmdbMetadata(title, year, token);
          if (metadata) tmdbCache.set(cacheKey, metadata);
        }
        if (metadata) results.push({ key, ...metadata });
      }
      await persistTmdbCache();
      sendJson(res, 200, { results });
      return;
    }

    if (url.pathname === "/api/letterboxd/rss") {
      const startedAt = Date.now();
      const handles = (url.searchParams.get("handles") ?? "")
        .split(/[,\s]+/)
        .map((handle) => handle.trim().replace(/^@/, ""))
        .filter(Boolean)
        .slice(0, 120);

      if (!handles.length) {
        sendJson(res, 400, { error: "handles_required" });
        return;
      }

      const results = await mapConcurrentSettled(handles, 5, fetchLetterboxdUser);
      const users = results.filter((result) => result.status === "fulfilled").map((result) => result.value);
      const errors = results
        .filter((result) => result.status === "rejected")
        .map((result) => ({ handle: result.input, message: errorMessage(result.reason) }));
      console.log("[rss] complete", { requested: handles.length, loaded: users.length, failed: errors.length, ms: Date.now() - startedAt });
      sendJson(res, 200, { users, errors });
      return;
    }

    if (url.pathname === "/api/letterboxd/social") {
      const startedAt = Date.now();
      const handle = (url.searchParams.get("handle") ?? "").trim().replace(/^@/, "");
      const requestedSource = url.searchParams.get("source") ?? "extension";
      if (!handle) {
        sendJson(res, 400, { error: "handle_required" });
        return;
      }
      let social;
      if (requestedSource === "extension") {
        social = bridgeCache.get(handle.toLowerCase())?.value;
        if (!social) {
          sendJson(res, 404, { error: "extension_scan_required" });
          return;
        }
      } else if (requestedSource === "public") {
        social = await fetchPublicSocial(handle.toLowerCase());
      } else {
        sendJson(res, 400, { error: "invalid_source" });
        return;
      }
      console.log("[social] complete", {
        handle,
        source: social.source,
        following: social.counts?.following,
        followers: social.counts?.followers,
        ms: Date.now() - startedAt,
      });
      sendJson(res, 200, social);
      return;
    }

    if (url.pathname === "/api/letterboxd/bridge" && req.method === "POST") {
      const payload = await readJsonBody(req);
      const social = socialFromExtension(payload);
      bridgeCache.set(social.handle, { savedAt: Date.now(), value: social });
      await persistBridgeCache();
      console.log("[bridge] saved", {
        handle: social.handle,
        following: social.counts.following,
        followers: social.counts.followers,
        network: social.network?.nodes,
      });
      sendJson(res, 200, { ok: true, handle: social.handle, source: social.source });
      return;
    }

    if (url.pathname === "/api/letterboxd/bridge" && req.method === "DELETE") {
      const handle = (url.searchParams.get("handle") ?? "").trim().replace(/^@/, "").toLowerCase();
      if (!/^[a-z0-9_-]{2,32}$/.test(handle)) {
        sendJson(res, 400, { error: "invalid_handle" });
        return;
      }
      bridgeCache.delete(handle);
      await persistBridgeCache();
      sendJson(res, 200, { ok: true, handle });
      return;
    }

    if (url.pathname === "/api/letterboxd/network") {
      const handle = (url.searchParams.get("handle") ?? "").trim().replace(/^@/, "").toLowerCase();
      const bridged = bridgeCache.get(handle)?.value;
      if (!bridged?.networkHandles) {
        sendJson(res, 404, { error: "network_not_scanned" });
        return;
      }
      const offset = Math.max(0, Number.parseInt(url.searchParams.get("offset") ?? "0", 10) || 0);
      const limit = Math.min(120, Math.max(1, Number.parseInt(url.searchParams.get("limit") ?? "120", 10) || 120));
      const candidates = bridged.networkCandidates?.length
        ? bridged.networkCandidates
        : bridged.networkHandles.map((username) => ({ username, displayName: username }));
      const page = candidates.slice(offset, offset + limit);
      sendJson(res, 200, {
        total: candidates.length,
        handles: page.map((member) => member.username),
        members: page,
        nextOffset: offset + limit < candidates.length ? offset + limit : undefined,
      });
      return;
    }

    if (url.pathname.startsWith("/api/")) {
      sendJson(res, 404, { error: "unknown_endpoint" });
      return;
    }
    await serveStatic(url.pathname, res);
  } catch (error) {
    const status = error.statusCode ?? 500;
    if (status === 500) console.error(error);
    sendJson(res, status, { error: error instanceof Error ? error.message : "server_error" });
  }
});

await new Promise((resolve, reject) => {
  const onError = (error) => {
    server.off("listening", onListening);
    reject(error);
  };
  const onListening = () => {
    server.off("error", onError);
    console.log(`TasteTwin live server: http://127.0.0.1:${server.address().port}/`);
    resolve();
  };
  server.once("error", onError);
  server.once("listening", onListening);
  server.listen(port, "127.0.0.1");
});

async function fetchLetterboxdUser(rawHandle) {
  const handle = rawHandle.toLowerCase();
  if (!/^[a-z0-9_-]{2,32}$/.test(handle)) {
    throw new Error(`Invalid Letterboxd handle: ${rawHandle}`);
  }

  const response = await fetch(`https://letterboxd.com/${encodeURIComponent(handle)}/rss/`, {
    signal: AbortSignal.timeout(20000),
    headers: {
      "User-Agent": "TasteTwin/0.5 (+local app)",
      Accept: "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
    },
  });

  if (!response.ok) {
    throw new Error(`Letterboxd RSS failed for ${handle}: ${response.status}`);
  }

  const xml = await response.text();
  const parsed = parser.parse(xml);
  const channel = parsed?.rss?.channel;
  if (!channel) throw new Error(`Letterboxd returned an invalid RSS feed for ${handle}`);
  // Profile feeds also contain lists. They must never become fictitious films.
  const items = toArray(channel.item)
    .filter(item => text(item["letterboxd:filmTitle"]))
    .sort((a, b) => (Date.parse(text(b.pubDate)) || 0) - (Date.parse(text(a.pubDate)) || 0));
  const displayName = String(channel?.title ?? handle).replace(/^Letterboxd\s+-\s+/i, "") || handle;
  const byKey = new Map();

  for (const item of items) {
    const film = filmFromRssItem(item);
    const current = byKey.get(film.key);
    if (current) {
      // Newest entry was inserted first. An older higher rating is not the current rating.
      current.rewatches += film.rewatches;
      current.watchedDates.push(...film.watchedDates);
      current.review = current.review || film.review;
      current.posterUrl = current.posterUrl || film.posterUrl;
      if (Date.parse(film.activityDate ?? "") > Date.parse(current.activityDate ?? "")) {
        current.activityDate = film.activityDate;
      }
      continue;
    }
    byKey.set(film.key, film);
  }

  const films = [...byKey.values()].sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0));
  const activity = calculateActivity(films);
  return {
    metadataVersion: 3,
    id: `rss-${handle}`,
    handle,
    displayName,
    importedAt: new Date().toISOString(),
    source: "rss",
    ...activity,
    films,
  };
}

async function fetchLetterboxdSocial(rawHandle) {
  const handle = rawHandle.toLowerCase();
  if (!/^[a-z0-9_-]{2,32}$/.test(handle)) {
    throw new Error(`Invalid Letterboxd handle: ${rawHandle}`);
  }

  const bridged = bridgeCache.get(handle);
  if (bridged && Date.now() - bridged.savedAt < BRIDGE_CACHE_MS) return bridged.value;

  const clientId = process.env.LETTERBOXD_CLIENT_ID;
  const clientSecret = process.env.LETTERBOXD_CLIENT_SECRET;
  if (!clientId || !clientSecret) {
    return fetchPublicSocial(handle);
  }

  try {
    const token = await getLetterboxdToken(clientId, clientSecret);
    const memberId = await resolveMemberId(handle, token);
    const [following, followers] = await Promise.all([
      fetchMemberList(token, memberId, "IsFollowing"),
      fetchMemberList(token, memberId, "IsFollowedBy"),
    ]);
    return buildSocialResult(handle, following, followers, {
      source: "official-api",
      memberId,
    });
  } catch (error) {
    console.warn("[social] official API failed, using public pages", { handle, error: errorMessage(error) });
    return fetchPublicSocial(handle);
  }
}

function socialFromExtension(payload) {
  if (!payload || typeof payload !== "object") throw new Error("Invalid extension payload");
  const handle = String(payload.handle ?? "").toLowerCase();
  if (!/^[a-z0-9_-]{2,32}$/.test(handle)) throw new Error("Invalid Letterboxd handle");
  const following = normalizeBridgeMembers(payload.following);
  const followers = normalizeBridgeMembers(payload.followers);
  const social = buildSocialResult(handle, following, followers, {
    source: "browser-extension",
    complete: true,
    warning: "Complete graph scanned by the local TasteTwin browser extension. No Letterboxd password was collected.",
  });
  social.scanStage =
    payload.scanStage === "social-complete" || payload.scanStage === "network-complete"
      ? payload.scanStage
      : undefined;
  if (typeof payload.capturedAt === "string" && !Number.isNaN(Date.parse(payload.capturedAt))) {
    social.checkedAt = payload.capturedAt;
  }
  const network = payload.network;
  if (network && typeof network === "object") {
    const nodes = Number(network.nodes);
    const edges = Number(network.edges);
    if (Number.isInteger(nodes) && nodes >= 0 && nodes <= 10000 && Number.isInteger(edges) && edges >= 0 && edges <= 100000) {
      social.network = {
        nodes,
        edges,
        capped: Boolean(network.capped),
        connectorsScanned: Math.max(0, Math.min(10000, Number.parseInt(network.connectorsScanned, 10) || 0)),
        failedConnectors: Math.max(0, Math.min(10000, Number.parseInt(network.failedConnectors, 10) || 0)),
        candidateCount: Math.max(0, Math.min(10000, Number.parseInt(network.candidateCount, 10) || 0)),
        completedAt: typeof network.completedAt === "string" ? network.completedAt : undefined,
      };
    }
    if (Array.isArray(network.handles) && network.handles.length <= 10000) {
      const handles = [...new Set(network.handles.map((value) => String(value).toLowerCase()).filter((value) => /^[a-z0-9_-]{2,32}$/.test(value)))];
      social.networkHandles = handles.filter((value) => value !== handle);
      social.network = {
        ...social.network,
        nodes: social.network?.nodes ?? social.networkHandles.length + 1,
        edges: social.network?.edges ?? 0,
        capped: Boolean(network.capped),
      };
    }
    if (Array.isArray(network.candidates) && network.candidates.length <= 10000) {
      const rawByHandle = new Map(
        network.candidates.map((candidate) => [String(candidate?.username ?? "").toLowerCase(), candidate]),
      );
      social.networkCandidates = normalizeBridgeMembers(network.candidates)
        .map((member) => {
          const raw = rawByHandle.get(member.username);
          const via = Array.isArray(raw?.via)
            ? [...new Set(raw.via.map((value) => String(value).toLowerCase()).filter((value) => /^[a-z0-9_-]{2,32}$/.test(value)))].slice(0, 1000)
            : [];
          const viaDetails = Array.isArray(raw?.viaDetails)
            ? raw.viaDetails
                .map((detail) => {
                  const username = String(detail?.username ?? detail?.handle ?? "").toLowerCase();
                  if (!/^[a-z0-9_-]{2,32}$/.test(username)) return undefined;
                  return {
                    handle: username,
                    displayName: String(detail?.displayName ?? username).slice(0, 100),
                    avatarUrl:
                      typeof detail?.avatarUrl === "string" && detail.avatarUrl.startsWith("https://")
                        ? detail.avatarUrl
                        : undefined,
                    followingCount: Math.max(0, Math.min(10000, Number.parseInt(detail?.followingCount, 10) || 0)),
                    weight: Math.max(0, Math.min(1, Number(detail?.weight) || 0)),
                  };
                })
                .filter(Boolean)
                .slice(0, 1000)
            : [];
          return {
            ...member,
            connections: Math.max(1, Math.min(10000, Number.parseInt(raw?.connections, 10) || via.length || 1)),
            connectionWeight: Math.max(0, Math.min(10000, Number(raw?.connectionWeight) || viaDetails.reduce((sum, detail) => sum + detail.weight, 0))),
            via,
            viaDetails,
          };
        })
        .sort((a, b) => b.connectionWeight - a.connectionWeight || b.connections - a.connections || a.username.localeCompare(b.username));
      social.networkHandles = social.networkCandidates.map((member) => member.username);
    }
  }
  return social;
}

function normalizeBridgeMembers(value) {
  if (!Array.isArray(value) || value.length > 10000) throw new Error("Invalid extension member list");
  const members = new Map();
  for (const raw of value) {
    if (!raw || typeof raw !== "object") continue;
    const username = String(raw.username ?? "").toLowerCase();
    if (!/^[a-z0-9_-]{2,32}$/.test(username)) continue;
    const displayName = String(raw.displayName ?? username).slice(0, 100);
    const avatarUrl = typeof raw.avatarUrl === "string" && raw.avatarUrl.startsWith("https://") ? raw.avatarUrl : undefined;
    members.set(username, { username, displayName, avatarUrl });
  }
  return [...members.values()];
}

async function fetchPublicSocial(handle) {
  const cached = socialCache.get(handle);
  if (cached && Date.now() - cached.savedAt < SOCIAL_CACHE_MS) return cached.value;

  const [followingResult, followersResult] = await Promise.all([
    fetchPublicMemberList(handle, "following"),
    fetchPublicMemberList(handle, "followers"),
  ]);
  const following = followingResult.members;
  const followers = followersResult.members;
  const value = buildSocialResult(handle, following, followers, {
    source: "public-pages",
    complete: followingResult.complete && followersResult.complete,
    warning:
      followingResult.complete && followersResult.complete
        ? "Public Letterboxd pages were read without login."
        : "Letterboxd blocked or limited pagination. These are partial public-page results; use the browser scan for the complete graph.",
  });
  socialCache.set(handle, { savedAt: Date.now(), value });
  return value;
}

function buildSocialResult(handle, following, followers, extra = {}) {
  const followersByName = new Map(followers.map((member) => [member.username.toLowerCase(), member]));
  const followingByName = new Map(following.map((member) => [member.username.toLowerCase(), member]));
  const notFollowingBack = following.filter((member) => !followersByName.has(member.username.toLowerCase()));
  const fans = followers.filter((member) => !followingByName.has(member.username.toLowerCase()));
  const mutuals = following.filter((member) => followersByName.has(member.username.toLowerCase()));

  return {
    available: true,
    handle,
    checkedAt: new Date().toISOString(),
    ...extra,
    counts: {
      following: following.length,
      followers: followers.length,
      mutuals: mutuals.length,
      notFollowingBack: notFollowingBack.length,
      fans: fans.length,
    },
    following,
    followers,
    mutuals,
    notFollowingBack,
    fans,
  };
}

async function fetchPublicMemberList(handle, relationship) {
  const members = new Map();
  let nextPath = `/${encodeURIComponent(handle)}/${relationship}/`;
  let page = 0;
  let complete = true;

  while (nextPath && page < PUBLIC_SOCIAL_PAGE_LIMIT) {
    page += 1;
    let html;
    try {
      html = await fetchLetterboxdHtml(`https://letterboxd.com${nextPath}`);
    } catch (error) {
      if (!members.size) throw error;
      complete = false;
      console.warn("[social] pagination stopped", { handle, relationship, page, error: errorMessage(error) });
      break;
    }
    const $ = load(html);
    const title = $("title").text();
    if (page === 1 && (/page not found/i.test(title) || $(".error-message").length)) {
      throw new Error(`Letterboxd profile not found: ${handle}`);
    }

    $(".member-table .person-summary").each((_, element) => {
      const root = $(element);
      const nameLink = root.find("a.name").first();
      const href = nameLink.attr("href") ?? "";
      const username = href.split("/").filter(Boolean)[0] ?? nameLink.text().trim();
      if (!username || !/^[a-z0-9_-]{2,32}$/i.test(username)) return;
      const displayName = nameLink.text().trim() || username;
      const avatarUrl = normalizeImageUrl(root.find("img").first().attr("src"));
      members.set(username.toLowerCase(), { username, displayName, avatarUrl });
    });

    const next = $(".pagination a.next, .paginate-nextprev a.next").first().attr("href");
    nextPath = next?.startsWith("/") ? next : "";
  }

  if (nextPath) complete = false;

  return { members: [...members.values()], complete };
}

async function fetchLetterboxdHtml(url) {
  let lastError;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const response = await fetch(url, {
        headers: {
          "User-Agent": browserUserAgent,
          Accept: "text/html,application/xhtml+xml",
          "Accept-Language": "en-US,en;q=0.8",
        },
        signal: AbortSignal.timeout(15000),
      });
      const html = await response.text();
      if (!response.ok) throw new Error(`Letterboxd public page failed: ${response.status}`);
      if (/Just a moment|Enable JavaScript and cookies to continue/i.test(html)) {
        throw new Error("Letterboxd Cloudflare challenge");
      }
      return html;
    } catch (error) {
      lastError = error;
      if (/403|429|Cloudflare challenge/i.test(errorMessage(error))) break;
      if (attempt < 3) await delay(attempt * 450);
    }
  }
  console.warn("[social] fetch blocked, trying curl transport", { url, error: errorMessage(lastError) });
  return fetchLetterboxdHtmlWithCurl(url);
}

async function fetchLetterboxdHtmlWithCurl(url) {
  const command = process.platform === "win32" ? "curl.exe" : "curl";
  const { stdout } = await execFileAsync(
    command,
    [
      "-sS",
      "-L",
      "--fail-with-body",
      "--compressed",
      "--max-time",
      "20",
      "-A",
      browserUserAgent,
      "-H",
      "Accept: text/html,application/xhtml+xml",
      "-H",
      "Accept-Language: en-US,en;q=0.8",
      url,
    ],
    { maxBuffer: 12 * 1024 * 1024 },
  );
  if (/Just a moment|Enable JavaScript and cookies to continue/i.test(stdout)) {
    throw new Error("Letterboxd Cloudflare challenge");
  }
  return stdout;
}

function normalizeImageUrl(value) {
  if (!value) return undefined;
  return value.startsWith("//") ? `https:${value}` : value;
}

async function getLetterboxdToken(clientId, clientSecret) {
  const body = new URLSearchParams({
    grant_type: "client_credentials",
    client_id: clientId,
    client_secret: clientSecret,
  });
  const response = await fetch("https://api.letterboxd.com/api/v0/auth/token", {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      Accept: "application/json",
    },
    body,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || !payload.access_token) {
    throw new Error(`Letterboxd token failed: ${response.status}`);
  }
  return payload.access_token;
}

async function resolveMemberId(handle, token) {
  const head = await fetch(`https://letterboxd.com/${encodeURIComponent(handle)}/`, {
    method: "HEAD",
    headers: {
      "User-Agent": "TasteTwin/0.2 (+local app)",
    },
  });
  const fromHeader = head.headers.get("x-letterboxd-identifier");
  if (fromHeader) return fromHeader;

  const search = await letterboxdApi(token, `/search?input=${encodeURIComponent(handle)}&include=MemberSearchItem&perPage=10`);
  const item = toArray(search.items).find((entry) => {
    const member = entry.member ?? entry;
    return member.username?.toLowerCase() === handle;
  });
  const member = item?.member ?? item;
  if (!member?.id) throw new Error(`Could not resolve Letterboxd member: ${handle}`);
  return member.id;
}

async function fetchMemberList(token, memberId, relationship) {
  const members = [];
  let cursor = "";
  let pages = 0;

  do {
    const params = new URLSearchParams({
      member: memberId,
      memberRelationship: relationship,
      perPage: "100",
    });
    if (cursor) params.set("cursor", cursor);
    const payload = await letterboxdApi(token, `/members?${params.toString()}`);
    for (const entry of toArray(payload.items)) {
      const member = entry.member ?? entry;
      if (!member?.username) continue;
      members.push({
        id: member.id,
        username: member.username,
        displayName: member.displayName ?? member.username,
        avatarUrl: imageUrl(member.avatar),
      });
    }
    cursor = payload.next ?? "";
    pages += 1;
  } while (cursor && pages < 20);

  return members;
}

async function letterboxdApi(token, path) {
  const response = await fetch(`https://api.letterboxd.com/api/v0${path}`, {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${token}`,
    },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(`Letterboxd API failed: ${response.status}`);
  }
  return payload;
}

function imageUrl(image) {
  if (!image) return undefined;
  if (typeof image === "string") return image;
  return image.sizes?.[0]?.url ?? image.url;
}

function filmFromRssItem(item) {
  const title = text(item["letterboxd:filmTitle"]) || parseTitle(text(item.title)).title;
  const year = number(text(item["letterboxd:filmYear"])) ?? parseTitle(text(item.title)).year;
  const tmdbId = text(item["tmdb:movieId"]);
  const link = text(item.link);
  const rating = number(text(item["letterboxd:memberRating"]));
  const liked = /^yes$/i.test(text(item["letterboxd:memberLike"]));
  const rewatch = /^yes$/i.test(text(item["letterboxd:rewatch"])) ? 1 : 0;
  const description = text(item.description);
  const posterUrl = description.match(/<img[^>]+src="([^"]+)"/i)?.[1];
  const review = cleanDescription(description);
  const key = filmKey(title, year, link);

  return {
    key,
    title,
    year,
    uri: link,
    rating,
    liked,
    review,
    watchedDates: [text(item["letterboxd:watchedDate"])].filter(Boolean),
    rewatches: rewatch,
    watchlist: false,
    genres: [],
    directors: [],
    countries: [],
    posterUrl,
    tmdbId,
    activityDate: text(item.pubDate) || text(item["letterboxd:watchedDate"]) || undefined,
  };
}

function calculateActivity(films) {
  const dates = films
    .flatMap((film) => [film.activityDate, ...film.watchedDates])
    .map((value) => Date.parse(value ?? ""))
    .filter(Number.isFinite)
    .sort((a, b) => b - a);
  if (!dates.length) return { activity30Days: 0, activity90Days: 0, activityScore: 0 };
  const now = Date.now();
  const activity30Days = dates.filter((date) => now - date <= 30 * 24 * 60 * 60 * 1000).length;
  const activity90Days = dates.filter((date) => now - date <= 90 * 24 * 60 * 60 * 1000).length;
  const recencyDays = Math.max(0, (now - dates[0]) / (24 * 60 * 60 * 1000));
  const recencyScore = Math.max(0, 100 - recencyDays * 2);
  const frequencyScore = Math.min(100, activity30Days * 12 + activity90Days * 3);
  return {
    lastActivityAt: new Date(dates[0]).toISOString(),
    activity30Days,
    activity90Days,
    activityScore: Math.round(recencyScore * 0.65 + frequencyScore * 0.35),
  };
}

function parseTitle(value) {
  const match = value.match(/^(.*),\s*(\d{4})/);
  return {
    title: match?.[1]?.trim() || value.replace(/\s+-\s+★.*$/, "").trim() || "Untitled",
    year: match ? number(match[2]) : undefined,
  };
}

function bundledExtensionZipPath() {
  const distZip = path.join(distDir, "tastetwin-extension.zip");
  return existsSync(distZip) ? distZip : path.join(__dirname, "public", "tastetwin-extension.zip");
}

async function extractBundledExtension() {
  const zip = await JSZip.loadAsync(await readFile(bundledExtensionZipPath()));
  await mkdir(preparedExtensionDir, { recursive: true });
  for (const entry of Object.values(zip.files)) {
    if (entry.dir) continue;
    const relativePath = entry.name.replace(/\\/g, "/");
    if (!relativePath || relativePath.startsWith("/") || relativePath.split("/").includes("..")) {
      throw new Error("Invalid extension ZIP path");
    }
    const destination = path.resolve(preparedExtensionDir, relativePath);
    if (!destination.startsWith(`${path.resolve(preparedExtensionDir)}${path.sep}`)) {
      throw new Error("Invalid extension destination");
    }
    await mkdir(path.dirname(destination), { recursive: true });
    await writeFile(destination, await entry.async("nodebuffer"));
  }
  return zip;
}

// Chrome loads the unpacked extension from this folder, so after an app update
// the folder must follow the bundled version; the user then only presses reload.
async function refreshPreparedExtension() {
  try {
    const installed = JSON.parse(await readFile(path.join(preparedExtensionDir, "manifest.json"), "utf8"));
    const zip = await JSZip.loadAsync(await readFile(bundledExtensionZipPath()));
    const bundled = JSON.parse(await zip.file("manifest.json").async("string"));
    if (installed.version !== bundled.version) await extractBundledExtension();
  } catch {
    // No prepared folder yet, or no bundled ZIP (dev server): nothing to refresh.
  }
}

function filmKey(title, year, _link) {
  const slug = title
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
  return `film-${slug}-${year ?? "unknown"}`;
}

function cleanDescription(html) {
  return html
    .replace(/<p><img[^>]+><\/p>/gi, "")
    .replace(/<[^>]+>/g, " ")
    .replace(/Watched on .*?\./gi, "")
    .replace(/\s+/g, " ")
    .trim();
}

function text(value) {
  if (value === undefined || value === null) return "";
  return String(value);
}

function number(value) {
  const parsed = Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : undefined;
}

function toArray(value) {
  if (!value) return [];
  return Array.isArray(value) ? value : [value];
}

async function mapConcurrent(values, limit, mapper) {
  const results = [];
  for (let index = 0; index < values.length; index += limit) {
    const chunk = values.slice(index, index + limit);
    results.push(...(await Promise.all(chunk.map(mapper))));
  }
  return results;
}

async function mapConcurrentSettled(values, limit, mapper) {
  const results = [];
  for (let index = 0; index < values.length; index += limit) {
    const chunk = values.slice(index, index + limit);
    const settled = await Promise.allSettled(chunk.map(mapper));
    results.push(...settled.map((result, resultIndex) => ({ ...result, input: chunk[resultIndex] })));
  }
  return results;
}

function errorMessage(error) {
  return error instanceof Error ? error.message : String(error);
}

function normalizeHandle(value) {
  const handle = String(value ?? "").trim().replace(/^@/, "").toLowerCase();
  return /^[a-z0-9_-]{2,32}$/.test(handle) ? handle : "";
}

function isoOrUndefined(value) {
  return typeof value === "string" && !Number.isNaN(Date.parse(value)) ? value : undefined;
}

// The extension heartbeats while a scan runs. A gap wider than SCAN_STALE_MS
// means the Letterboxd tab stopped reporting, so the scan is not alive even
// though its last stored state still says "network".
function scanFreshness(progress) {
  const updatedAt = Date.parse(progress.updatedAt ?? progress.receivedAt ?? "");
  const ageMs = Number.isFinite(updatedAt) ? Math.max(0, Date.now() - updatedAt) : undefined;
  const running = ["starting", "social", "social-complete", "network", "network-complete", "ratings", "retry"].includes(progress.state);
  return {
    ageMs,
    live: running && ageMs !== undefined && ageMs <= SCAN_STALE_MS,
    stalled: running && (ageMs === undefined || ageMs > SCAN_STALE_MS),
  };
}

function summarizeCheckpoint(checkpoint) {
  if (!checkpoint?.handle) return undefined;
  return {
    handle: checkpoint.handle,
    mode: checkpoint.mode,
    startedAt: checkpoint.startedAt,
    savedAt: checkpoint.savedAt,
    connectorIndex: checkpoint.connectorIndex ?? 0,
    connectorTotal: Array.isArray(checkpoint.connectors) ? checkpoint.connectors.length : 0,
    nodes: Array.isArray(checkpoint.nodes) ? checkpoint.nodes.length : 0,
    candidates: Array.isArray(checkpoint.candidates) ? checkpoint.candidates.length : 0,
  };
}

function queueScanStateWrite() {
  if (scanStateWriteTimer) return;
  scanStateWriteTimer = setTimeout(() => {
    scanStateWriteTimer = undefined;
    void persistScanState();
  }, 2000);
  scanStateWriteTimer.unref?.();
}

async function persistScanState() {
  try {
    await mkdir(dataDir, { recursive: true });
    const serialized = JSON.stringify({
      version: 1,
      savedAt: new Date().toISOString(),
      progress: Object.fromEntries(scanProgressByHandle),
      checkpoints: Object.fromEntries(scanCheckpoints),
      relationshipEvents,
    });
    const temporaryFile = `${scanStateFile}.tmp`;
    await writeFile(temporaryFile, serialized, "utf8");
    await rename(temporaryFile, scanStateFile);
  } catch (error) {
    console.warn("[scan] state persist failed", errorMessage(error));
  }
}

async function restoreScanState() {
  try {
    const saved = JSON.parse(await readFile(scanStateFile, "utf8"));
    if (!saved || typeof saved !== "object") return;
    for (const [handle, progress] of Object.entries(saved.progress ?? {})) {
      if (!normalizeHandle(handle) || !progress || typeof progress !== "object") continue;
      // A scan cannot survive an app restart, so anything that claimed to be
      // running is reported as interrupted instead of quietly looking alive.
      const running = ["starting", "social", "social-complete", "network", "network-complete", "ratings", "retry"].includes(progress.state);
      scanProgressByHandle.set(handle, running ? { ...progress, state: "interrupted", code: "app-restarted" } : progress);
    }
    for (const [handle, checkpoint] of Object.entries(saved.checkpoints ?? {})) {
      if (!normalizeHandle(handle) || !checkpoint || typeof checkpoint !== "object") continue;
      scanCheckpoints.set(handle, checkpoint);
    }
    if (Array.isArray(saved.relationshipEvents)) {
      relationshipEvents = saved.relationshipEvents.filter((event) => event && typeof event === "object").slice(-5000);
    }
    console.log("[scan] state restored", {
      progress: scanProgressByHandle.size,
      checkpoints: scanCheckpoints.size,
      relationshipEvents: relationshipEvents.length,
    });
  } catch (error) {
    if (error?.code !== "ENOENT") console.warn("[scan] state restore failed", errorMessage(error));
  }
}

async function restoreBridgeCache() {
  try {
    const saved = JSON.parse(await readFile(bridgeCacheFile, "utf8"));
    if (!saved || typeof saved !== "object") return;
    for (const [handle, entry] of Object.entries(saved)) {
      if (!/^[a-z0-9_-]{2,32}$/.test(handle) || !entry || typeof entry !== "object") continue;
      const savedAt = Number(entry.savedAt);
      if (!Number.isFinite(savedAt) || Date.now() - savedAt >= BRIDGE_CACHE_MS) continue;
      const raw = entry.value;
      const value = socialFromExtension({
        handle,
        following: raw.following,
        followers: raw.followers,
        capturedAt: raw.checkedAt,
        scanStage: raw.scanStage,
        network: Array.isArray(raw.networkHandles)
          ? { ...raw.network, handles: raw.networkHandles, candidates: raw.networkCandidates }
          : undefined,
      });
      value.checkedAt = typeof entry.value.checkedAt === "string" ? entry.value.checkedAt : value.checkedAt;
      bridgeCache.set(handle, { savedAt, value });
    }
    if (bridgeCache.size) console.log("[bridge] restored", { accounts: bridgeCache.size });
  } catch (error) {
    if (error?.code !== "ENOENT") console.warn("[bridge] cache restore failed", errorMessage(error));
  }
}

async function persistBridgeCache() {
  await mkdir(dataDir, { recursive: true });
  const serialized = Object.fromEntries(bridgeCache);
  const temporaryFile = `${bridgeCacheFile}.tmp`;
  await writeFile(temporaryFile, JSON.stringify(serialized), "utf8");
  await rename(temporaryFile, bridgeCacheFile);
}

function normalizeTmdbToken(value) {
  const token = String(value ?? "").trim();
  if (token.length < 40 || token.length > 2048 || /[\r\n]/.test(token)) {
    throw new Error("invalid_tmdb_read_access_token");
  }
  return token;
}

async function fetchTmdbMetadata(title, year, token) {
  const search = await tmdbFetch(
    `/search/movie?query=${encodeURIComponent(title)}${year ? `&year=${year}` : ""}&include_adult=false`,
    token,
  );
  const match = search.results?.[0];
  if (!match?.id) return undefined;
  const details = await tmdbFetch(
    `/movie/${match.id}?append_to_response=credits,keywords,recommendations`,
    token,
  );
  return {
    tmdbId: String(details.id),
    posterUrl: details.poster_path ? `https://image.tmdb.org/t/p/w500${details.poster_path}` : undefined,
    runtimeMinutes: Number(details.runtime) || undefined,
    originalLanguage: details.original_language ? String(details.original_language) : undefined,
    overview: details.overview ? String(details.overview) : undefined,
    tmdbVoteAverage: Number(details.vote_average) || undefined,
    releaseDate: details.release_date ? String(details.release_date) : undefined,
    genres: Array.isArray(details.genres) ? details.genres.map((genre) => String(genre.name)).filter(Boolean) : [],
    cast: Array.isArray(details.credits?.cast)
      ? details.credits.cast.slice(0, 12).map((person) => String(person.name)).filter(Boolean)
      : [],
    directors: Array.isArray(details.credits?.crew)
      ? details.credits.crew
          .filter((person) => person.job === "Director")
          .map((person) => String(person.name))
          .filter(Boolean)
      : [],
    countries: Array.isArray(details.production_countries)
      ? details.production_countries.map((country) => String(country.name)).filter(Boolean)
      : [],
    keywords: Array.isArray(details.keywords?.keywords)
      ? details.keywords.keywords.map((keyword) => String(keyword.name)).filter(Boolean)
      : [],
    tmdbRecommendations: Array.isArray(details.recommendations?.results)
      ? details.recommendations.results.slice(0, 100).map((film) => String(film.id))
      : [],
  };
}

async function tmdbFetch(route, token) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const response = await fetch(`https://api.themoviedb.org/3${route}`, {
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/json",
      },
    });
    const body = await response.json().catch(() => ({}));
    if (response.ok) return body;
    if ((response.status === 429 || response.status >= 500) && attempt < 3) {
      const retryAfter = Number(response.headers.get("retry-after"));
      await delay(Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter * 1000 : 750 * 2 ** attempt);
      continue;
    }
    throw new Error(body.status_message ?? `tmdb_${response.status}`);
  }
  throw new Error("tmdb_retry_exhausted");
}

async function restoreTmdbCache() {
  try {
    const raw = JSON.parse(await readFile(tmdbCacheFile, "utf8"));
    for (const [key, value] of Object.entries(raw)) tmdbCache.set(key, value);
  } catch (error) {
    if (error?.code !== "ENOENT") console.warn("[tmdb] cache restore failed", errorMessage(error));
  }
}

async function persistTmdbCache() {
  await mkdir(dataDir, { recursive: true });
  const temporaryFile = `${tmdbCacheFile}.tmp`;
  await writeFile(temporaryFile, JSON.stringify(Object.fromEntries(tmdbCache)), "utf8");
  await rename(temporaryFile, tmdbCacheFile);
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function serveStatic(pathname, res) {
  const cleanPath = pathname === "/" ? "/index.html" : pathname;
  const filePath = path.join(distDir, cleanPath);
  const resolved = path.resolve(filePath);
  if (resolved !== path.resolve(distDir) && !resolved.startsWith(`${path.resolve(distDir)}${path.sep}`)) {
    sendText(res, 403, "Forbidden", "text/plain");
    return;
  }

  const target = existsSync(resolved) ? resolved : path.join(distDir, "index.html");
  const content = await readFile(target);
  sendText(res, 200, content, mimeType(target));
}

function sendJson(res, status, body) {
  sendText(res, status, JSON.stringify(body), "application/json; charset=utf-8");
}

function sendText(res, status, body, contentType) {
  res.writeHead(status, {
    "Content-Type": contentType,
    "Cache-Control": "no-store",
  });
  res.end(body);
}

function sanitizeScrapedFilms(rawFilms) {
  const films = new Map();
  for (const raw of rawFilms.slice(0, MAX_SCRAPED_FILMS_PER_MEMBER)) {
    if (!raw || typeof raw !== "object") continue;
    const slug = typeof raw.slug === "string" && /^[a-z0-9-]{1,160}$/.test(raw.slug) ? raw.slug : "";
    const title = typeof raw.title === "string" ? raw.title.trim().slice(0, 300) : "";
    if (!slug || !title) continue;
    const year = Number.isInteger(raw.year) && raw.year > 1870 && raw.year < 2200 ? raw.year : undefined;
    const rating = typeof raw.rating === "number" && raw.rating >= 0.5 && raw.rating <= 5 && Number.isInteger(raw.rating * 2) ? raw.rating : undefined;
    films.set(slug, { slug, title, year, rating, liked: raw.liked === true });
  }
  return [...films.values()];
}

// Scraped grid entries become the same film records RSS and exports produce,
// so matching, archive filters and network ratings use them unchanged.
function filmRatingsToUser(entry) {
  return {
    handle: entry.handle,
    scannedAt: entry.scannedAt,
    complete: entry.complete,
    pages: entry.pages,
    films: entry.films.map((film) => ({
      key: filmKey(film.title, film.year),
      slug: film.slug,
      title: film.title,
      year: film.year,
      uri: `https://letterboxd.com/film/${film.slug}/`,
      rating: film.rating,
      liked: film.liked || undefined,
      watched: true,
      watchedDates: [],
      rewatches: 0,
      genres: [],
      directors: [],
      countries: [],
    })),
  };
}

function queueFilmRatingsWrite() {
  if (filmRatingsWriteTimer) return;
  filmRatingsWriteTimer = setTimeout(() => {
    filmRatingsWriteTimer = undefined;
    void persistFilmRatings();
  }, 1500);
}

async function persistFilmRatings() {
  try {
    await mkdir(dataDir, { recursive: true });
    const temporaryFile = `${filmRatingsFile}.tmp`;
    await writeFile(temporaryFile, JSON.stringify(Object.fromEntries(filmRatings)), "utf8");
    await rename(temporaryFile, filmRatingsFile);
  } catch (error) {
    console.warn("[ratings] save failed", errorMessage(error));
  }
}

async function restoreFilmRatings() {
  try {
    const saved = JSON.parse(await readFile(filmRatingsFile, "utf8"));
    for (const [handle, entry] of Object.entries(saved ?? {})) {
      if (!normalizeHandle(handle) || !Array.isArray(entry?.films)) continue;
      filmRatings.set(handle, { ...entry, handle, films: sanitizeScrapedFilms(entry.films) });
    }
    if (filmRatings.size) console.log("[ratings] restored", { members: filmRatings.size });
  } catch (error) {
    if (error?.code !== "ENOENT") console.warn("[ratings] restore failed", errorMessage(error));
  }
}

async function loadSettings() {
  try {
    const saved = JSON.parse(await readFile(settingsFile, "utf8"));
    return saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {};
  } catch {
    return {};
  }
}

async function saveSettings(settings) {
  await mkdir(dataDir, { recursive: true });
  const temporaryFile = `${settingsFile}.tmp`;
  await writeFile(temporaryFile, JSON.stringify(settings, null, 2), "utf8");
  await rename(temporaryFile, settingsFile);
}

// Folders that desktop sync clients (Google Drive, OneDrive, iCloud, Dropbox)
// upload automatically. TasteTwin only writes files there; the sync client
// does the uploading, so no cloud account or token passes through the app.
function cloudFolderCandidates() {
  const home = os.homedir();
  const candidates = [
    ["Google Drive", path.join(home, "My Drive")],
    ["Google Drive", path.join(home, "Google Drive")],
    ["Google Drive", path.join(home, "Google Drive", "My Drive")],
    ["Google Drive", "G:\\My Drive"],
    ["Google Drive", "G:\\Drive'ım"],
    ["OneDrive", process.env.OneDriveConsumer],
    ["OneDrive", process.env.OneDrive],
    ["OneDrive", path.join(home, "OneDrive")],
    ["iCloud Drive", path.join(home, "iCloudDrive")],
    ["iCloud Drive", path.join(home, "Library", "Mobile Documents", "com~apple~CloudDocs")],
    ["Dropbox", path.join(home, "Dropbox")],
  ];
  const seen = new Set();
  return candidates
    .filter(([, folder]) => typeof folder === "string" && folder && existsSync(folder))
    .map(([provider, folder]) => ({ provider, folder: path.resolve(folder) }))
    .filter(({ folder }) => !seen.has(folder.toLowerCase()) && seen.add(folder.toLowerCase()));
}

async function cloudBackupStatus() {
  const folder = (await loadSettings()).cloudBackupFolder;
  let latest;
  if (folder) {
    const info = await stat(path.join(folder, CLOUD_BACKUP_SUBDIR, CLOUD_BACKUP_LATEST)).catch(() => undefined);
    if (info) latest = { savedAt: info.mtime.toISOString(), bytes: info.size };
  }
  return {
    folder,
    folderAvailable: folder ? existsSync(folder) : false,
    backupDirectory: folder ? path.join(folder, CLOUD_BACKUP_SUBDIR) : undefined,
    latest,
    candidates: cloudFolderCandidates(),
  };
}

async function writeCloudBackup(folder, backup) {
  const directory = path.join(folder, CLOUD_BACKUP_SUBDIR);
  await mkdir(directory, { recursive: true });
  const serialized = JSON.stringify(backup);
  const latestFile = path.join(directory, CLOUD_BACKUP_LATEST);
  // Write beside the target and rename so a sync client never uploads half a file.
  const temporaryFile = path.join(directory, `.${CLOUD_BACKUP_LATEST}.tmp`);
  await writeFile(temporaryFile, serialized, "utf8");
  await rename(temporaryFile, latestFile);
  const dailyFile = path.join(directory, `tastetwin-${new Date().toISOString().slice(0, 10)}.json`);
  await writeFile(dailyFile, serialized, "utf8");
  const dailyFiles = (await readdir(directory)).filter((name) => /^tastetwin-\d{4}-\d{2}-\d{2}\.json$/.test(name)).sort();
  for (const name of dailyFiles.slice(0, Math.max(0, dailyFiles.length - CLOUD_BACKUP_KEEP))) {
    await rm(path.join(directory, name), { force: true });
  }
  return { ok: true, savedAt: new Date().toISOString(), bytes: Buffer.byteLength(serialized), directory };
}

function readJsonBody(req, maxBytes = 4 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    let body = "";
    let bytes = 0;
    let failed = false;
    req.setEncoding("utf8");
    req.on("data", (chunk) => {
      if (failed) return;
      bytes += Buffer.byteLength(chunk);
      if (bytes > maxBytes) {
        failed = true;
        body = "";
        reject(Object.assign(new Error("Bridge payload too large"), { statusCode: 413 }));
        return;
      }
      body += chunk;
    });
    req.on("end", () => {
      if (failed) return;
      try {
        const parsed = JSON.parse(body || "{}");
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Object required");
        resolve(parsed);
      } catch {
        reject(Object.assign(new Error("Invalid JSON body"), { statusCode: 400 }));
      }
    });
    req.on("error", reject);
  });
}

function mimeType(filePath) {
  if (filePath.endsWith(".html")) return "text/html; charset=utf-8";
  if (filePath.endsWith(".js")) return "text/javascript; charset=utf-8";
  if (filePath.endsWith(".css")) return "text/css; charset=utf-8";
  if (filePath.endsWith(".svg")) return "image/svg+xml";
  if (filePath.endsWith(".png")) return "image/png";
  return "application/octet-stream";
}
