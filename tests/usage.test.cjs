const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
require("../leaderboard/web/usage.js");
const { parseCount, total, parseSummary } = globalThis.Usage;
const read = text => parseSummary(text, 2026);

test("manual input accepts blanks, digits and comma-separated thousands", () => {
  assert.equal(parseCount(" "), 0);
  assert.equal(parseCount("1234"), 1234);
  assert.equal(parseCount(" 1,002,003 "), 1002003);
  for (const value of [null, 123, "-1", "+1", "1.5", "1e6", "0xf", "1 000", "1,2", "1234,567", "9007199254740992"]) {
    assert.throws(() => parseCount(value));
  }
});

test("totals accept an empty preview and reject unsafe inputs or sums", () => {
  assert.equal(total({}), 0);
  assert.equal(total({ cursor: Number.MAX_SAFE_INTEGER }), Number.MAX_SAFE_INTEGER);
  assert.throws(() => total({ cursor: Number.MAX_SAFE_INTEGER, codex: 1 }));
  for (const value of [-1, 0.2, NaN, Infinity, null, true, "7", {}, []]) {
    assert.throws(() => total({ codex: value }));
  }
});

test("summaries return only normalized counts for the selected year", () => {
  const example = fs.readFileSync(path.join(__dirname, "../examples/usage-2026.json"), "utf8");
  assert.equal(total(read(example)), 5000000);
  assert.deepEqual(read('{"year":2026,"cursor":24}'), { codex: 0, claudeCode: 0, cursor: 24 });
  for (const text of ["null", "[]", "{}", '{"year":2025,"cursor":1}', '{"year":"2026","cursor":1}',
    '{"year":2026,"cursor":0}', '{"year":2026,"codex":"7"}', '{"year":2026,"codex":1,"__proto__":2}']) {
    assert.throws(() => read(text));
  }
});

test("reject extra fields, malformed data and oversized UTF-8 without echoing contents", () => {
  const text = '{"year":2026,"codex":1}';
  assert.equal(read(text.padEnd(4096)).codex, 1);
  assert.throws(() => read(text.padEnd(4097)), /4 KB/);
  assert.throws(() => read("🦉".repeat(1025)), /4 KB/);
  for (const raw of ['{"year":2026,"cursor":1,"name":"PRIVATE"}', '["PRIVATE" bad JSON]']) {
    assert.throws(() => read(raw), error => !error.message.includes("PRIVATE"));
  }
});
