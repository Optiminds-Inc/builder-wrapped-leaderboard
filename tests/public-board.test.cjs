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

test("legacy withdrawal refreshes masked rows and preserves on-demand details", async t => {
  const ownId = "b".repeat(32);
  const owner = t.mock.fn(async (year, method) => method === "DELETE" ? undefined : ownId);
  const { storage, calls, start } = await setup(t, [
    result(score("Bob", 100, ownId), score("Ada", 80)),
    result(score("Ada", 80)), detailsResponse()
  ], owner);
  storage.set(profileKey, "local");
  const api = start();
  const rows = await api.board(2024);
  assert.equal(owner.mock.callCount(), 0);
  assert.equal(await api.identify(2024, rows), rows[0]);
  await assert.rejects(api.board(2024, "POST", {}), /scanner/);
  await assert.rejects(api.board(2025), /year/);
  const remaining = await api.board(2024, "DELETE", { year: 2024 });
  assert.deepEqual(owner.mock.calls.map(c => c.arguments), [[2024], [2024, "DELETE", { year: 2024 }]]);
  assert.deepEqual(remaining.map(row => [row.name, row.rank]), [["Ada", 1]]);
  assert.deepEqual(api.cached(2024), remaining);
  assert.equal(calls.length, 2);
  assert.equal(calls[0].url, calls[1].url);
  assert.ok(!new URL(calls[1].url).searchParams.getAll("mask.fieldPaths").includes("details"));
  assert.deepEqual(await api.details(remaining[0]), sample);
  assert.doesNotMatch(storage.get(cacheKey), /Bob|details|days|Codex/);
});

test("a failed refresh after a committed withdrawal clears the previous snapshot", async t => {
  const owner = t.mock.fn(async () => {});
  const { start } = await setup(t, [result(score("Ada", 80)), { ok: false, status: 503 }], owner);
  const api = start();
  await api.board(2024);
  await assert.rejects(api.board(2024, "DELETE", { year: 2024 }), /saved.*Reload/);
  assert.equal(owner.mock.callCount(), 1);
  assert.equal(api.cached(2024), null);
});

const fullName = "projects/demo-test/databases/(default)/documents/wrappedYears/2024/scores/" + id;
const sample = {
  days: { "2024-02-29": 30, "2024-06-10": 50 },
  tools: [["Codex", 40], ["Claude Code", 30], ["Other", 10]],
  models: [["GPT-5.1 Codex", 40], ["Claude Sonnet 4", 30], ["Unknown", 10]]
};
function detailsResponse(value = sample, fields = {}, name = fullName) {
  const stringValue = typeof value === "string" ? value : JSON.stringify(value);
  return { ok: true, json: async () => ({
    name, fields: { ...score("Ada", 80).fields, details: { stringValue }, ...fields }
  }) };
}

test("details are opt-in, fetched only for a live named score, and never cached", async t => {
  const row = score("Ada", 80);
  row.fields.details = { stringValue: JSON.stringify(sample) };
  const { storage, calls, start } = await setup(t, [
    result(row, score("Anon-012345AB", 50), score("BadID", 5, "short")),
    detailsResponse(), { ok: false, status: 404 }
  ]);
  const api = start();
  const [live, hidden, bad] = await api.board(2024);
  assert.ok(!("details" in live));
  assert.deepEqual(new URL(calls[0].url).searchParams.getAll("mask.fieldPaths").sort(),
    ["activity", "anonymous", "avatar", "name", "through", "tiktok", "tokens", "x"]);
  for (const input of [api.cached(2024)[0], { ...live }, hidden, bad, null]) {
    assert.equal(await api.details(input), null);
  }
  assert.equal(calls.length, 1);
  assert.deepEqual(await api.details(live), sample);
  assert.equal(calls.length, 2);
  const { url, options } = calls[1];
  assert.equal(new URL(url).pathname, "/v1/" + fullName);
  assert.deepEqual(new URL(url).searchParams.getAll("mask.fieldPaths").sort(),
    ["activity", "anonymous", "details", "name", "through", "tokens"]);
  assert.equal(options.credentials, "omit");
  assert.equal(options.referrerPolicy, "no-referrer");
  assert.equal(options.cache, "no-store");
  assert.equal(await api.details(live), null);
  assert.doesNotMatch(storage.get(cacheKey), /details|days|Codex|2024-02-29/);
});

test("a changed, deleted or no longer opted-in score has no public breakdown", async t => {
  const failures = [
    detailsResponse(sample, { details: undefined }),
    detailsResponse(sample, { anonymous: { booleanValue: true } }),
    detailsResponse(sample, { anonymous: undefined }),
    detailsResponse(sample, { name: { stringValue: "Bob" } }),
    detailsResponse(sample, { tokens: { integerValue: "90" } }),
    detailsResponse(sample, { through: { timestampValue: "2024-06-09T00:00:00Z" } }),
    detailsResponse(sample, {}, fullName + "a"),
    { ok: false, status: 404 }
  ];
  const { start } = await setup(t, [result(score("Ada", 80)), ...failures, { ok: false, status: 503 }]);
  const api = start();
  const [live] = await api.board(2024);
  for (const _ of failures) assert.equal(await api.details(live), null);
  await assert.rejects(api.details(live), /public score/);
});

test("details reject unexpected keys, invalid dates, unsafe counts and unsound breakdowns", async t => {
  const bad = [
    "no JSON", JSON.stringify(sample).padEnd(14001), [], {}, null,
    { ...sample, extra: true }, { ...sample, days: [] },
    ...["2024-02-30", "2024-01-00", "2023-05-01", "2024-06-11", "2024-6-1", "__proto__"]
      .map(day => ({ ...sample, days: { [day]: 80 } })),
    ...[0, -1, 79, 81, "80", 3.3, 1e20].map(n => ({ ...sample, days: { "2024-02-29": n } })),
    ...[[], [["A", 79]], [["A", "80"]], [["A", 80, "extra"]], [["A", 80], ["B", 0]],
      [["A", 82], ["B", -2]], [["A", 1.5], ["B", 78.5]], [["A", 40], ["a", 40]],
      [["A", 20], ["B", 20], ["C", 20], ["D", 10], ["E", 10]],
      ...["", "A ", "个人", "A<script>", "a".repeat(41)].map(label => [[label, 80]])
    ].flatMap(group => [{ ...sample, models: group }, { ...sample, tools: group }])
  ];
  const { start } = await setup(t, [result(score("Ada", 80)), ...bad.map(v => detailsResponse(v))]);
  const api = start();
  const [live] = await api.board(2024);
  for (const _ of bad) assert.equal(await api.details(live), null);
});

test("only named rows with valid UTC activity can display a compact preview", async t => {
  const strip = "6" + "0".repeat(158) + "125"; // 2024-06-10 includes Feb 29
  const rows = [strip, strip, strip.slice(1), "0".repeat(162), "6".repeat(162),
    "6".repeat(161) + "4", "7" + strip.slice(1), 123].map((value,i) => {
    const item = score(i === 1 ? "Anon-012345AB" : "Ada " + i, 500-i);
    item.fields.activity = {stringValue:value};
    return item;
  });
  const {start, calls} = await setup(t, [result(...rows)]);
  const board = start();
  const resultRows = await board.board(2024);
  assert.equal(calls.length, 1);
  assert.equal(resultRows[0].activity, strip);
  assert.ok(resultRows.slice(1).every(row => !("activity" in row)));
  assert.deepEqual(board.cached(2024), resultRows);
});

test("activity-only dates come exclusively from current opt-in details", async t => {
  const strip = "6" + "0".repeat(58) + "56" + "0".repeat(100) + "5";
  const row = score("Ada", 80);
  row.fields.activity = { stringValue: strip };
  const {start, storage} = await setup(t, [
    result(row),
    detailsResponse(sample, {activity: {stringValue: strip}}),
    detailsResponse(sample, {activity: {stringValue: strip.replaceAll("6", "0")}}),
    detailsResponse(),
    detailsResponse(sample, {details: undefined, activity: {stringValue: strip}})
  ]);
  const api = start();
  const [live] = await api.board(2024);
  assert.equal(live.activity, strip);
  assert.deepEqual(await api.details(live), {...sample, activeOnly: ["2024-01-01", "2024-03-01"]});
  assert.deepEqual(await api.details(live), sample);
  assert.deepEqual(await api.details(live), sample);
  assert.equal(await api.details(live), null);
  assert.doesNotMatch(storage.get(cacheKey), /activeOnly|days|2024-03-01/);
});

test("malformed activity, conflicts and unapproved extra dates cannot enter details", async t => {
  const strip = "6" + "0".repeat(58) + "5" + "0".repeat(101) + "5";
  const bad = [null, {integerValue: "5"}, ...[
    strip.slice(1), strip + "6", strip.replace("5", "6"), strip.replace("5", "0"),
    strip.replace("5", "3"), strip.replace("6", "5"), strip.replace("6", "7")
  ].map(stringValue => ({stringValue}))];
  const {start} = await setup(t, [result(score("Ada", 80)),
    ...bad.map(activity => detailsResponse(sample, {activity})),
    detailsResponse({...sample, activeOnly: ["2024-01-01"]})
  ]);
  const api = start();
  const [live] = await api.board(2024);
  for (const _ of bad) assert.equal(await api.details(live), null);
  assert.equal(await api.details(live), null);
});
