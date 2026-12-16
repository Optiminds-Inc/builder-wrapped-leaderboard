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

test("profile links use only opted-in handles and fixed social hosts", () => {
  const profile = {x:"someone_01",tiktok:"tiktok.user"};
  assert.deepEqual(WrappedCard.socials(profile), [
    ["X","someone_01","https://x.com/someone_01"],
    ["TikTok","tiktok.user","https://www.tiktok.com/@tiktok.user"]
  ]);
  assert.deepEqual(WrappedCard.socials({...profile,anonymous:true}), []);
  assert.deepEqual(WrappedCard.socials({x:"/path",tiktok:"bad..dots"}), []);
  assert.equal(WrappedCard.avatarURL("https://example.com/track"), null);
  assert.equal(WrappedCard.avatarURL("data:image/svg+xml;base64,abc"), null);
});

test("the public page only offers the coding-agent flow for new entries", () => {
  const fs = require("node:fs");
  const read = name => fs.readFileSync(require.resolve("../leaderboard/web/" + name), "utf8");
  const html = read("index.html");
  assert.doesNotMatch(html, /<form|type="file"|id="(source|open|terminal|rank-form|inline-total)"|Public board|Import report/i);
  assert.match(html, /Copy AI prompt to get your rank/);
  assert.match(html, /Codex, Claude Code, Antigravity/);
  const script = read("app.js");
  for (const token of ["Honor pledge","--avatar","--x","--tiktok","--rank","--anonymous","explicit approval"]) {
    assert.ok(script.includes(token));
  }
  assert.doesNotMatch(script, /board\("POST"/);
});

test("QR paints only lime ink, with clear gaps and no backing plate", () => {
  const boxes = [], dots = [], colors = [];
  const gradient = {addColorStop: (_, color) => colors.push(color)};
  const ctx = {
    createLinearGradient: () => gradient,
    save() {}, restore() {}, translate() {}, scale() {},
    beginPath() {}, moveTo() {}, lineTo() {},
    arc: (x, y, r) => dots.push([x, y, r]),
    roundRect: (x, y, w, h) => boxes.push([x, y, w, h]),
    fill() { assert.equal(this.fillStyle, gradient); },
    stroke() { assert.equal(this.strokeStyle, gradient); }
  };
  WrappedCard.drawQR(ctx, 0, 0);
  assert.equal(colors.length, 3);
  assert.ok(colors.every(hex => parseInt(hex.slice(3, 5), 16) > 220));
  assert.deepEqual(boxes, [[4.5,4.5,6,6], [22.5,4.5,6,6], [4.5,22.5,6,6]]);
  assert.ok(dots.length > 100);
  for (const [x, y, r] of dots) {
    assert.ok(r < 2 && x-r >= 4 && y-r >= 4 && x+r <= 29 && y+r <= 29);
  }
});
