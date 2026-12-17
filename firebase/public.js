import { profileFields, publicProfile } from "./rows.js";

const PAGE_SIZE = 50, MATCH_LIMIT = 8, TTL = 60000;
const validId = id => typeof id === "string" && /^[a-f0-9]{32}$/.test(id);
const validName = name => typeof name === "string" && /^[\p{L}\p{N}_. -]{1,32}$/u.test(name) && name === name.trim();

function validActivity(strip, through) {
  const length = 1 + (Date.parse(through) - Date.parse(through.slice(0, 4) + "-01-01")) / 86400000;
  return typeof strip === "string" && strip.length === length &&
    /^[0-6]+$/.test(strip) && strip.includes("5");
}

function display(year, value) {
  const { anonymous, name, tokens, through } = value;
  if (typeof anonymous !== "boolean" || !validName(name) ||
      !Number.isSafeInteger(tokens) || tokens < 1 ||
      typeof through !== "string" || !/^\d{4}-\d\d-\d\d$/.test(through) ||
      !through.startsWith(year + "-") || new Date(through).toISOString().slice(0, 10) !== through) {
    throw new Error("Invalid public score.");
  }
  const row = { anonymous, name, tokens, through, mine: false, ...publicProfile(value) };
  // 1–5 are measured usage, 6 is activity without a token count.
  if (!anonymous && validActivity(value.activity, through)) row.activity = value.activity;
  return row;
}

const scoreFields = ["name", "anonymous", "through", "tokens"];
const summaryFields = [...scoreFields, ...profileFields, "activity"];
const apiRoot = "https://firestore.googleapis.com/v1/";
const scores = (projectId, year) => "projects/" + encodeURIComponent(projectId) +
  "/databases/(default)/documents/wrappedYears/" + year + "/scores";
const field = fieldPath => ({ fieldPath });
const from = [{ collectionId: "scores" }];

async function read(url, body, signal) {
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal?.aborted) abort();
  signal?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(abort, 12000);
  try {
    const response = await fetch(url.href, {
      credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store", signal: controller.signal,
      ...(body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {})
    });
    if (!body && response.status === 404) return null;
    if (!response.ok) throw new Error("Couldn’t load public score data.");
    return await response.json();
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

function documentAt(path, fields, signal) {
  const url = new URL(apiRoot + path);
  for (const f of fields) url.searchParams.append("mask.fieldPaths", f);
  return read(url, undefined, signal);
}

async function query(path, fields, options, signal) {
  const url = new URL(apiRoot + path.slice(0, path.lastIndexOf("/")) + ":runQuery");
  const structuredQuery = { from, select: { fields: fields.map(field) }, ...options };
  const parts = await read(url, { structuredQuery }, signal);
  // Empty queries return a readTime without a document.
  if (!Array.isArray(parts) || parts.some(p => !p?.document && !p?.readTime)) throw new Error("Invalid query response.");
  const docs = parts.filter(p => p.document).map(p => p.document);
  if (docs.length > options.limit) throw new Error("Invalid page size.");
  return docs;
}

async function count(path, tokens, signal) {
  const url = new URL(apiRoot + path.slice(0, path.lastIndexOf("/")) + ":runAggregationQuery");
  const structuredQuery = { from };
  if (tokens !== undefined) {
    structuredQuery.where = { fieldFilter: {
      field: field("tokens"), op: "GREATER_THAN", value: { integerValue: String(tokens) }
    } };
  }
  const parts = await read(url, {
    structuredAggregationQuery: { structuredQuery, aggregations: [{ alias: "n", count: {} }] }
  }, signal);
  const results = parts.filter(p => p.result);
  const n = results[0]?.result.aggregateFields?.n?.integerValue;
  if (results.length !== 1 || typeof n !== "string" || !/^\d+$/.test(n) || !Number.isSafeInteger(+n)) {
    throw new Error("Invalid rank count.");
  }
  return +n;
}

function documentId(path, doc) {
  const id = doc.name?.split("/").pop();
  if (!validId(id) || doc.name !== path + "/" + id) throw new Error("Invalid score reference.");
  return id;
}

function summary(year, record) {
  const f = record.fields;
  const value = f.tokens.integerValue;
  if (typeof value !== "string" || !/^[1-9][0-9]{0,15}$/.test(value)) throw new Error("Invalid token count.");
  return display(year, {
    name: f.name.stringValue, anonymous: f.anonymous.booleanValue,
    through: f.through.timestampValue.slice(0, 10), tokens: Number(value),
    activity: f.activity?.stringValue, avatar: f.avatar?.stringValue, x: f.x?.stringValue, tiktok: f.tiktok?.stringValue
  });
}

function assignRanks(rows, seen = 0, previous = null) {
  for (const row of rows) {
    seen++;
    row.rank = previous?.tokens === row.tokens ? previous.rank : seen;
    previous = row;
  }
  return rows;
}

function breakdown(text, row, activityField) {
  if (typeof text !== "string" || text.length > 14000 || /[^\x00-\x7f]/.test(text)) return null;
  let data;
  try { data = JSON.parse(text); } catch { return null; }
  if (!data || typeof data !== "object" || Array.isArray(data) ||
      Object.keys(data).length !== 3 || !Object.keys(data).every(k => ["days", "tools", "models"].includes(k))) return null;

  const { days, tools, models } = data;
  if (!days || typeof days !== "object" || Array.isArray(days)) return null;
  const positive = n => Number.isSafeInteger(n) && n > 0;
  let total = 0;
  for (const [day, n] of Object.entries(days)) {
    if (!positive(n) || !/^\d{4}-\d\d-\d\d$/.test(day) ||
        day.slice(0, 4) !== row.through.slice(0, 4) || day > row.through ||
        !Number.isFinite(Date.parse(day)) || new Date(day).toISOString().slice(0, 10) !== day) return null;
    total += n;
  }
  if (total !== row.tokens) return null;
  for (const group of [tools, models]) {
    if (!Array.isArray(group) || !group.length || group.length > 4) return null;
    const labels = new Set();
    total = 0;
    for (const entry of group) {
      if (!Array.isArray(entry) || entry.length !== 2) return null;
      const [label, n] = entry;
      if (!positive(n) || typeof label !== "string" || label.trim() !== label ||
          !/^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,39}$/.test(label) || labels.has(label.toLowerCase())) return null;
      labels.add(label.toLowerCase());
      total += n;
    }
    if (total !== row.tokens) return null;
  }
  const result = { days, models, tools };
  // Never derive dates from a cached or stale leaderboard preview. Only the
  // current opt-in details and strip from the same document can be combined.
  if (activityField !== undefined) {
    const strip = activityField?.stringValue;
    if (!validActivity(strip, row.through)) return null;
    const counts = Object.values(days).sort((a, b) => a - b);
    const cuts = [1, 2, 3, 4].map(i => counts[Math.floor((counts.length - 1) * i / 5)]);
    const start = Date.parse(row.through.slice(0, 4) + "-01-01");
    const activeOnly = [];
    for (let i = 0; i < strip.length; i++) {
      const day = new Date(start + i * 86400000).toISOString().slice(0, 10);
      const n = days[day];
      if (strip[i] === "6") {
        if (n) return null;
        activeOnly.push(day);
      } else if (Number(strip[i]) !== (n ? 1 + cuts.filter(c => n >= c).length : 0)) return null;
    }
    if (activeOnly.length) result.activeOnly = activeOnly;
  }
  return result;
}

export function publicBoard({ projectId, apiKey }, current, loadOwner) {
  const ids = new WeakMap();
  const id = row => ids.get(row)?.id ?? null;
  const pages = new Map();
  const key = year => "wrapped:public:v2:" + projectId + ":" + year;
  const countKey = year => key(year) + ":count";
  const fresh = at => Number.isFinite(at) && at <= Date.now() && Date.now() - at < TTL;
  const pathFor = year => {
    if (!Number.isInteger(year) || year < 2020 || year > current) throw new Error("Choose a valid year.");
    return scores(projectId, year);
  };

  // Disk cache is for first paint only. Leave IDs, ownership and card details out
  // of it and revalidate with a live query on every new visit.
  // Up to 50 public JPEG thumbnails of 16 KiB plus their summaries.
  const limit = 1000000;
  function clear(year) {
    try { localStorage.removeItem(key(year)); } catch { /* Storage is optional. */ }
  }
  function cached(year) {
    // v1 used a different tie order and could contain the entire board.
    try { localStorage.removeItem("wrapped:public:v1:" + projectId + ":" + year); } catch { /* Optional. */ }
    try {
      const raw = localStorage.getItem(key(year));
      if (!raw) return null;
      if (raw.length <= limit) {
        const value = JSON.parse(raw);
        if (fresh(value.at) && Array.isArray(value.rows) && value.rows.length <= PAGE_SIZE) {
          return assignRanks(value.rows.map(row => display(year, row)).sort((a, b) => b.tokens - a.tokens));
        }
      }
    } catch { /* Fall through to a network read. */ }
    clear(year);
    return null;
  }

  // Query the token index in its natural descending order, including the
  // document name as a unique tie-breaker so equal scores can span pages.
  async function load(year, page) {
    const path = pathFor(year);
    const opts = {
      orderBy: ["tokens", "__name__"].map(name => ({ field: field(name), direction: "DESCENDING" })),
      limit: PAGE_SIZE
    };
    if (page.cursor) opts.startAt = page.cursor;
    const docs = await query(path, summaryFields, opts);
    const rows = [], next = new Set();
    for (const doc of docs) {
      const ref = documentId(path, doc);
      if (page.seen.has(ref) || next.has(ref)) continue;
      const row = summary(year, doc);
      ids.set(row, { id: ref, year });
      next.add(ref);
      rows.push(row);
    }
    // Advance only after validating the whole page so a failure can be retried.
    const last = docs[docs.length - 1];
    const cursor = docs.length === PAGE_SIZE ? {
      values: [last.fields.tokens, { referenceValue: last.name }], before: false
    } : null;
    if (cursor && page.cursor?.values[1].referenceValue === last.name) throw new Error("Invalid page cursor.");
    assignRanks(rows, page.seen.size, page.previous);
    for (const ref of next) page.seen.add(ref);
    if (rows.length) page.previous = rows[rows.length - 1];
    page.cursor = cursor;
    return rows;
  }

  async function refresh(year) {
    const page = { seen: new Set() };
    const rows = await load(year, page);
    page.first = rows.slice();
    page.at = Date.now();
    pages.set(year, page);
    try {
      const value = JSON.stringify({ at: page.at, rows });
      if (value.length <= limit) localStorage.setItem(key(year), value);
      else clear(year);
    } catch { clear(year); }
    return rows;
  }

  const hasMore = year => !!pages.get(year)?.cursor;
  async function more(year) {
    const page = pages.get(year);
    if (!page?.cursor || page.loading) return [];
    page.loading = true;
    try {
      const rows = await load(year, page);
      return pages.get(year) === page ? rows : [];
    } finally {
      page.loading = false;
    }
  }

  // Start the correct year's first read before the UI loads.
  const requested = Number(new URLSearchParams(globalThis.location?.search).get("year"));
  const initial = Number.isInteger(requested) && requested >= 2020 && requested <= current ? requested : current;
  let first = refresh(initial);
  first.catch(() => {}); // Handle errors in board(), even if the UI loads late.
  async function board(year, method = "GET", body) {
    pathFor(year);
    if (method === "DELETE") {
      const { owner } = await loadOwner();
      await owner(year, method, body);
      clear(year);
      pages.delete(year);
      try { sessionStorage.removeItem(countKey(year)); } catch { /* Optional. */ }
      try {
        return await refresh(year);
      } catch {
        throw new Error("Your change was saved. Reload to see the updated board.");
      }
    }
    if (method !== "GET") throw new Error("Use the local scanner to join.");
    const pending = first;
    first = null;
    try {
      if (year === initial && pending) return await pending;
      const page = pages.get(year);
      if (fresh(page?.at) && page.seen.size === page.first.length) return page.first.slice();
      return await refresh(year);
    } catch {
      throw new Error("Couldn’t refresh rankings. Check your connection and try again.");
    }
  }

  async function total(year, signal) {
    const path = pathFor(year);
    const page = pages.get(year);
    if (page && !page.cursor) return page.seen.size;
    try {
      const cached = JSON.parse(sessionStorage.getItem(countKey(year)));
      if (fresh(cached?.at) && Number.isSafeInteger(cached.n) && cached.n >= (page?.seen.size ?? 0)) return cached.n;
    } catch { /* Optional. */ }
    const n = await count(path, undefined, signal);
    try { sessionStorage.setItem(countKey(year), JSON.stringify({ at: Date.now(), n })); } catch { /* Optional. */ }
    return n;
  }

  async function find(year, term, signal) {
    const path = pathFor(year);
    const text = term.trim().toLowerCase();
    const handles = text.startsWith("@");
    const prefix = handles ? text.slice(1) : text;
    if (!prefix || prefix.length > 96) return [];
    // Two small single-field queries for @handles, one for ordinary names.
    // The high sentinel includes supplementary-plane letters, e.g. CJK names.
    const fields = handles ? ["x", "tiktok"] : ["name"];
    const matches = await Promise.all(fields.map(async f => {
      const docs = await query(path, ["name", "anonymous", "x", "tiktok"], {
        orderBy: [{ field: field(f + "Key"), direction: "ASCENDING" }],
        startAt: { values: [{ stringValue: prefix }], before: true },
        endAt: { values: [{ stringValue: prefix + "\u{10ffff}" }], before: false },
        limit: MATCH_LIMIT
      }, signal);
      const found = [];
      for (const doc of docs) {
        const { name, anonymous, x, tiktok } = doc.fields;
        if (!validName(name?.stringValue) || typeof anonymous?.booleanValue !== "boolean") continue;
        const profile = publicProfile({ anonymous: anonymous.booleanValue, x: x?.stringValue, tiktok: tiktok?.stringValue });
        const candidate = { id: documentId(path, doc), name: name.stringValue, ...profile };
        if (candidate[f]?.toLowerCase().startsWith(prefix)) found.push(candidate);
      }
      return found;
    }));
    const unique = new Map(matches.flat().map(row => [row.id, row]));
    const exact = row => fields.some(f => row[f]?.toLowerCase() === prefix);
    return [...unique.values()].sort((a, b) => exact(b) - exact(a)).slice(0, MATCH_LIMIT);
  }

  async function lookup(year, ref, signal) {
    const path = pathFor(year);
    if (!validId(ref)) return null;
    // A freshly fetched first page already supplies an absolute rank. Never
    // trust a saved rank, a search result or a localStorage row as evidence.
    const page = pages.get(year);
    if (fresh(page?.at)) {
      const firstRow = page.first.find(row => id(row) === ref);
      if (firstRow) return firstRow;
    }
    // Reopening a pinned entry just after its background rank check should
    // not trigger a second count. This one-entry cache dies on navigation.
    const last = page?.recent;
    if (last?.id === ref && fresh(last.at) && Date.now() - last.at < 15000) return last.row;
    const doc = await documentAt(path + "/" + ref, summaryFields, signal);
    if (!doc || documentId(path, doc) !== ref) return null;
    const row = summary(year, doc);
    row.rank = 1 + await count(path, row.tokens, signal);
    ids.set(row, { id: ref, year });
    if (page) page.recent = { id: ref, row, at: Date.now() };
    return row;
  }

  async function identify(year, rows) {
    // Only legacy web publishers need the SDK. Never trust a pinned ID here.
    try {
      if (!localStorage.getItem("firebase:authUser:" + apiKey + ":builder-wrapped")) return;
    } catch { return; }
    const { owner } = await loadOwner();
    const ref = await owner(year);
    if (validId(ref)) return rows.find(row => id(row) === ref) ?? lookup(year, ref);
  }

  // Never reconstruct a document path from a cached name, handle or ranking.
  async function details(row) {
    const reference = ids.get(row);
    if (!reference || row.anonymous !== false || !/^[a-f0-9]{32}$/.test(reference.id)) return null;
    const path = scores(projectId, reference.year) + "/" + reference.id;
    const document = await documentAt(path, [...scoreFields, "details", "activity"]);
    const f = document?.fields;
    const stamp = f?.through?.timestampValue;
    if (document?.name !== path || !f || f.anonymous?.booleanValue !== false ||
        f.name?.stringValue !== row.name || f.tokens?.integerValue !== String(row.tokens) ||
        typeof stamp !== "string" || stamp.slice(0, 10) !== row.through ||
        !/^T00:00:00(?:\.0{1,9})?Z$/.test(stamp.slice(10))) return null;
    return breakdown(f.details?.stringValue, row, f.activity);
  }
  return Object.freeze({ board, cached, identify, details, id, more, hasMore, find, lookup, total });
}
