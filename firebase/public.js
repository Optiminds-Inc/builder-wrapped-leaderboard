import { profileFields, publicProfile, rank } from "./rows.js";

function validActivity(strip, through) {
  const length = 1 + (Date.parse(through) - Date.parse(through.slice(0, 4) + "-01-01")) / 86400000;
  return typeof strip === "string" && strip.length === length &&
    /^[0-6]+$/.test(strip) && strip.includes("5");
}

function display(year, value) {
  const { anonymous, name, tokens, through } = value;
  if (typeof anonymous !== "boolean" || typeof name !== "string" ||
      !/^[\p{L}\p{N}_. -]{1,32}$/u.test(name) || name !== name.trim() ||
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
function scores(projectId, year) {
  return "projects/" + encodeURIComponent(projectId) +
    "/databases/(default)/documents/wrappedYears/" + year + "/scores";
}

// Firestore's mask projects fields only. Document names and cursors remain available.
async function read(url, detail = false) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch(url.href, {
      credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store", signal: controller.signal
    });
    if (detail && response.status === 404) return null;
    if (!response.ok) throw new Error("Couldn’t load public score data.");
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

async function list(projectId, year, ids) {
  const url = new URL("https://firestore.googleapis.com/v1/" + scores(projectId, year));
  url.searchParams.set("pageSize", "500");
  for (const field of [...scoreFields, ...profileFields, "activity"]) url.searchParams.append("mask.fieldPaths", field);
  const rows = [];
  const pages = new Set();
  do {
    const page = await read(url);
    if (!page || typeof page !== "object" || Array.isArray(page) ||
        (page.documents !== undefined && !Array.isArray(page.documents))) {
      throw new Error("Invalid rankings page.");
    }
    for (const record of page.documents ?? []) {
      const f = record.fields;
      if (typeof f.tokens.integerValue !== "string" || !/^[1-9][0-9]{0,15}$/.test(f.tokens.integerValue)) {
        throw new Error("Invalid token count.");
      }
      const row = display(year, {
        name: f.name.stringValue, anonymous: f.anonymous.booleanValue,
        through: f.through.timestampValue.slice(0, 10), tokens: Number(f.tokens.integerValue),
        activity: f.activity?.stringValue, avatar: f.avatar?.stringValue, x: f.x?.stringValue, tiktok: f.tiktok?.stringValue
      });
      ids.set(row, { id: record.name.split("/").pop(), year });
      rows.push(row);
    }
    const token = page.nextPageToken;
    if (token === undefined || token === "") break;
    if (typeof token !== "string" || token.length > 4096 || pages.has(token)) throw new Error("Invalid page token.");
    pages.add(token);
    url.searchParams.set("pageToken", token);
  } while (true);
  return rank(rows);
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
  // Keep random document IDs in memory only. No identity or ownership in the cache.
  const ids = new WeakMap();
  const key = year => "wrapped:public:v1:" + projectId + ":" + year;
  const limit = 200000;
  function clear(year) {
    try { localStorage.removeItem(key(year)); } catch { /* Storage is optional. */ }
  }
  function cached(year) {
    try {
      const raw = localStorage.getItem(key(year));
      if (!raw) return null;
      if (raw.length <= limit) {
        const value = JSON.parse(raw);
        const age = Date.now() - value.at;
        if (age >= 0 && age < 60000) return rank(value.rows.map(row => display(year, row)));
      }
    } catch { /* Fall through to a network read. */ }
    clear(year);
    return null;
  }
  async function refresh(year) {
    const rows = await list(projectId, year, ids);
    try {
      const value = rows.length <= 500 ? JSON.stringify({ at: Date.now(), rows }) : "";
      if (value && value.length <= limit) localStorage.setItem(key(year), value);
      else clear(year);
    } catch { clear(year); }
    return rows;
  }

  // Start the first page before card and view code. The first GET consumes it once.
  let first = refresh(current);
  first.catch(() => {}); // Handle errors in board(), even if the UI loads late.
  async function board(year, method = "GET", body) {
    if (!Number.isInteger(year) || year < 2020 || year > current) throw new Error("Choose a valid year.");
    if (method === "DELETE") {
      clear(year);
      const { owner } = await loadOwner();
      await owner(year, method, body);
      // Rebuild live row references using the same summary-only read as initial load.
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
      return await (year === current && pending ? pending : refresh(year));
    } catch {
      throw new Error("Couldn’t refresh rankings. Check your connection and try again.");
    }
  }

  async function identify(year, rows) {
    // Only legacy web publishers need the SDK. Let the public table render first.
    try {
      if (!localStorage.getItem("firebase:authUser:" + apiKey + ":builder-wrapped")) return;
    } catch { return; }
    const { owner } = await loadOwner();
    const id = await owner(year);
    if (id) return rows.find(row => ids.get(row)?.id === id);
  }

  // Never reconstruct a document path from a cached name, handle or ranking.
  async function details(row) {
    const reference = ids.get(row);
    if (!reference || row.anonymous !== false || !/^[a-f0-9]{32}$/.test(reference.id)) return null;
    const path = scores(projectId, reference.year) + "/" + reference.id;
    const url = new URL("https://firestore.googleapis.com/v1/" + path);
    for (const field of [...scoreFields, "details", "activity"]) url.searchParams.append("mask.fieldPaths", field);
    const document = await read(url, true);
    const f = document?.fields;
    const stamp = f?.through?.timestampValue;
    if (document?.name !== path || !f || f.anonymous?.booleanValue !== false ||
        f.name?.stringValue !== row.name || f.tokens?.integerValue !== String(row.tokens) ||
        typeof stamp !== "string" || stamp.slice(0, 10) !== row.through ||
        !/^T00:00:00(?:\.0{1,9})?Z$/.test(stamp.slice(10))) return null;
    return breakdown(f.details?.stringValue, row, f.activity);
  }
  return Object.freeze({ board, cached, identify, details });
}
