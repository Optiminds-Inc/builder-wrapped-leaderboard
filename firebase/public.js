import { publicProfile, rank } from "./rows.js";

function display(year, value) {
  const { anonymous, name, tokens, through } = value;
  if (typeof anonymous !== "boolean" || typeof name !== "string" ||
      !/^[\p{L}\p{N}_. -]{1,32}$/u.test(name) || name !== name.trim() ||
      !Number.isSafeInteger(tokens) || tokens < 1 ||
      typeof through !== "string" || !/^\d{4}-\d\d-\d\d$/.test(through) ||
      !through.startsWith(year + "-") || new Date(through).toISOString().slice(0, 10) !== through) {
    throw new Error("Invalid public score.");
  }
  return { anonymous, name, tokens, through, mine: false, ...publicProfile(value) };
}

async function list(projectId, year, ids) {
  const path = "projects/" + encodeURIComponent(projectId) +
    "/databases/(default)/documents/wrappedYears/" + year + "/scores";
  const url = new URL("https://firestore.googleapis.com/v1/" + path);
  url.searchParams.set("pageSize", "500");
  const rows = [];
  const pages = new Set();
  do {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    let page;
    try {
      const response = await fetch(url.href, {
        credentials: "omit", referrerPolicy: "no-referrer", signal: controller.signal
      });
      if (!response.ok) throw new Error("Couldn’t refresh rankings.");
      page = await response.json();
    } finally {
      clearTimeout(timer);
    }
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
        avatar: f.avatar?.stringValue, x: f.x?.stringValue, tiktok: f.tiktok?.stringValue
      });
      ids.set(row, record.name.split("/").pop());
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
      return owner(year, method, body);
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
    if (id) return rows.find(row => ids.get(row) === id);
  }
  return Object.freeze({ board, cached, identify });
}
