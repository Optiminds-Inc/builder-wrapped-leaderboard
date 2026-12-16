const test = require("node:test");
const assert = require("node:assert/strict");
require("../leaderboard/web/card.js");

test("timeline sorts UTC days and counts leap day and threshold crossings", () => {
  const t = WrappedCard.timeline({tokens: 11000, days: {
    "2024-04-02": 500, "2024-02-29": 10000, "2024-02-28": 200, "2024-03-01": 300
  }});
  assert.equal(t.peak, "2024-02-29");
  assert.equal(t.half, "2024-02-29");
  assert.equal(t.longest, 3);
  assert.deepEqual(t.months, [0,10200,300,500,0,0,0,0,0,0,0,0]);
  assert.deepEqual(t.milestones, [["2024-02-29", 1000],["2024-02-29", 10000]]);
});

test("earliest tied peak and exact halfway count as milestones", () => {
  const t = WrappedCard.timeline({tokens: 800, days: {"2026-12-31": 400, "2026-01-01": 400}});
  assert.equal(t.peak, "2026-01-01");
  assert.equal(t.half, "2026-01-01");
  assert.equal(t.longest, 1);
  assert.deepEqual(t.milestones, []);
  assert.equal(WrappedCard.board, "https://rook.build/wrapped/");
});
