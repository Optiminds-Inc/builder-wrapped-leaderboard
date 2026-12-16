const test = require("node:test");
const assert = require("node:assert/strict");

const config = { projectId: "demo-test", apiKey: "demo" };
const profileKey = "firebase:authUser:demo:builder-wrapped";
const cacheKey = "wrapped:public:v1:demo-test:2024";
const id = "c".repeat(32);
function score(name, tokens, identifier = id) {
  return { name: "scores/" + identifier, fields: {
    name: { stringValue: name }, anonymous: { booleanValue: name.startsWith("Anon-") },
    through: { timestampValue: "2024-06-10T00:00:00Z" }, tokens: { integerValue: String(tokens) },
    x: { stringValue: "test" }, tiktok: { stringValue: "not/a/handle" }
  } };
}
function result(...documents) {
  return { ok: true, json: async () => ({ documents }) };
}
async function setup(t, pages, owner) {
  const storage = new Map();
  const calls = [];
  const original = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  t.after(() => {
    if (original) Object.defineProperty(globalThis, "localStorage", original);
    else delete globalThis.localStorage;
  });
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
    getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value),
    removeItem: key => storage.delete(key)
  } });
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, options });
    assert.ok(pages.length);
    return pages.shift();
  });
  const { publicBoard } = await import("../firebase/public.js");
  const start = () => publicBoard(config, 2024, async () => {
    assert.ok(owner, "unexpected SDK load");
    return { owner };
  });
  return { storage, calls, start };
}

test("one anonymous cold GET, immediately cached public scores and a fresh read on return", async t => {
  const { storage, calls, start } = await setup(t, [result(score("Ada", 80)), result()]);
  const first = start();
  assert.equal(calls.length, 1);
  const rows = await first.board(2024);
  assert.equal(calls.length, 1);
  assert.match(calls[0].url, /documents\/wrappedYears\/2024\/scores\?pageSize=/);
  assert.equal(calls[0].options.credentials, "omit");
  assert.equal(calls[0].options.referrerPolicy, "no-referrer");
  assert.equal(await first.identify(2024, rows), undefined);
  assert.ok(!storage.get(cacheKey).includes(id));
  const next = start();
  assert.deepEqual(next.cached(2024), rows);
  assert.equal(next.cached(2023), null);
  assert.deepEqual(await next.board(2024), []);
  assert.deepEqual(next.cached(2024), []);
  assert.equal(calls.length, 2);
});

test("pages, tied ranks, anonymous profile stripping and field validation", async t => {
  const first = { ok: true, json: async () => ({
    documents: [score("Betty", 80)], nextPageToken: "suffix+/="
  }) };
  const { calls, start } = await setup(t, [
    first, result(score("Ada", 80, "b"), score("Anon-012345AB", 11, "a"))
  ]);
  const rows = await start().board(2024);
  assert.equal(new URL(calls[1].url).searchParams.get("pageToken"), "suffix+/=");
  assert.deepEqual(rows.map(r => r.rank), [1, 1, 3]);
  assert.equal(rows[0].name, "Ada");
  assert.equal(rows[0].x, "test");
  assert.ok(!("tiktok" in rows[0]));
  assert.ok(!("x" in rows[2]));
});

test("failed pages cannot replace a good snapshot. Expired and malformed caches are discarded", async t => {
  const loop = { ok: true, json: async () => ({ nextPageToken: "cursor" }) };
  const { storage, start } = await setup(t, [
    result(score("A", 10)), loop, loop, result(score("B", "1e3")), { ok: false }, result()
  ]);
  const api = start();
  const good = await api.board(2024);
  for (let i = 0; i < 3; i++) {
    await assert.rejects(api.board(2024), /refresh/);
    assert.deepEqual(api.cached(2024), good);
  }
  storage.set(cacheKey, JSON.stringify({ at: Date.now() - 61000, rows: good }));
  assert.equal(api.cached(2024), null);
  assert.equal(storage.has(cacheKey), false);
  storage.set(cacheKey, "{broken");
  assert.equal(api.cached(2024), null);
  Object.defineProperty(globalThis, "localStorage", { configurable: true, get() { throw Error(); } });
  assert.equal(api.cached(2024), null);
  assert.deepEqual(await api.board(2024), []);
});

test("legacy ownership resolves after public rows, only a confirmed withdrawal can write", async t => {
  const owner = t.mock.fn(async (year, method) => method === "DELETE" ? [] : id);
  const { storage, start } = await setup(t, [result(score("Ada", 80))], owner);
  storage.set(profileKey, "local");
  const api = start();
  const rows = await api.board(2024);
  assert.equal(owner.mock.callCount(), 0);
  assert.equal(await api.identify(2024, rows), rows[0]);
  await assert.rejects(api.board(2024, "POST", {}), /scanner/);
  await assert.rejects(api.board(2025), /year/);
  assert.deepEqual(await api.board(2024, "DELETE", { year: 2024 }), []);
  assert.deepEqual(owner.mock.calls.map(c => c.arguments), [[2024], [2024, "DELETE", { year: 2024 }]]);
  assert.equal(api.cached(2024), null);
});
