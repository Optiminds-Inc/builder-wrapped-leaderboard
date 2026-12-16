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

test("activity-only dates extend a streak without changing recorded token metrics", () => {
  const data = {tokens: 12400, days: {"2024-03-01":11900, "2024-02-28":500}};
  const before = WrappedCard.timeline(data);
  const activeOnly = ["2024-02-29","2024-02-27","2024-02-29","2024-03-01"];
  const t = WrappedCard.timeline({...data, activeOnly});
  assert.deepEqual(t.days, ["2024-02-27","2024-02-28","2024-02-29","2024-03-01"]);
  assert.equal(t.longest, 4);
  assert.deepEqual(t.activeOnly, new Set(["2024-02-27","2024-02-29"]));
  for (const key of ["peak", "half", "months", "milestones"]) assert.deepEqual(t[key], before[key]);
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
  assert.match(html, /Paste into Codex, Claude Code, Antigravity, or any coding agent/);
  assert.match(html, /Use your main computer for the most complete report/);
  assert.doesNotMatch(html, /<footer|<select|id="(count|year|eyebrow|notice)"|>Rankings</i);
  assert.match(html, /<button id="rules"[^>]*aria-controls="help">How it works<\/button>/);
  assert.doesNotMatch(html, /id="sample"|Try demo|id="switch"/);
  const script = read("app.js");
  for (const token of ["Honor pledge","--include-activity","--share-details","activity-only days","--avatar","--x","--tiktok","--rank","--anonymous","explicit approval"]) {
    assert.ok(script.includes(token));
  }
  assert.doesNotMatch(script, /board\("POST"/);
});

function paintCard(data, mode) {
  const lines = [], boxes = [], dots = [];
  const ctx = new Proxy({
    fillText(text, x, y, maxWidth) { lines.push({text, x, y, maxWidth, color:this.fillStyle}); },
    fillRect(x, y, w, h) { boxes.push({x, y, w, h, color:this.fillStyle}); },
    arc(x,y) { dots.push({x, y, color:this.fillStyle}); },
    createLinearGradient: () => ({addColorStop() {}})
  }, {get: (target, key) => target[key] ?? (() => {})});
  const canvas = {getContext: () => ctx};
  WrappedCard.paint(canvas, data, mode);
  return {canvas, lines, boxes, dots};
}

test("Activity is the default and distinguishes unknown, absent and counted days", () => {
  const data = {year:2026, through:"2026-01-04", tokens:1200, tools:[], models:[],
    days:{"2026-01-02":200,"2026-01-04":1000}};
  const extra = {...data, activeOnly:["2026-01-01"]};
  const cells = card => card.boxes.filter(b => b.y>=705 && b.y<858).map(b => b.color);
  const original = paintCard(data);
  const calendar = paintCard(extra);
  const labels = calendar.lines.map(l => l.text);
  assert.ok(labels.includes("ACTIVITY"));
  assert.ok(labels.includes("3 active days   /   2-day best streak"));
  assert.equal(labels[labels.indexOf("FIRST ACTIVE")+1], "Jan 1");
  assert.ok(labels.includes("Active · tokens unknown"));
  assert.ok(!original.lines.some(l => l.text.includes("unknown")));
  assert.equal(cells(calendar)[0], "#65d6b2");
  assert.equal(cells(calendar)[2], "#242720");
  assert.deepEqual(cells(calendar).slice(1), cells(original).slice(1));
  const daily = paintCard(extra, "day");
  assert.equal(daily.dots.filter(d => d.color === "#65d6b2").length, 1);
  assert.ok(daily.boxes.every(b => Number.isFinite(b.h)));
});

test("Monthly separates measured, incomplete, unrecorded and future months", () => {
  const data = {year:2026, through:"2026-05-10", tokens:11000, tools:[], models:[],
    days:{"2026-03-05":10000,"2026-04-10":1000},
    activeOnly:["2026-01-01","2026-01-02","2026-03-06","2026-03-05","2026-03-06"]};
  const t = WrappedCard.timeline(data);
  assert.deepEqual(t.monthDays.slice(0,6), [2,0,2,1,0,0]);
  assert.deepEqual(t.missingDays.slice(0,6), [2,0,1,0,0,0]);
  const {lines,boxes} = paintCard(data,"month");
  const at = month => {
    const x = lines.find(l => l.text===month).x;
    return lines.filter(l => l.x===x && l.y>=660 && l.y<=922);
  };
  const mint = "#65d6b2";
  assert.deepEqual(at("JAN").map(l => l.text), ["JAN","2d","N/A"]);
  assert.deepEqual(at("FEB").map(l => l.text), ["FEB","—"]);
  assert.deepEqual(at("MAR").map(l => l.text), ["MAR","2d","10K"]);
  assert.deepEqual(at("APR").map(l => l.text), ["APR","1d","1K"]);
  assert.deepEqual(at("JUN").map(l => l.text), ["JUN"]);
  assert.equal(at("JAN")[1].color, mint);
  assert.equal(at("MAR")[1].color, mint);
  assert.notEqual(at("APR")[1].color, mint);
  assert.equal(lines.filter(l => l.text==="•").length, 2);
  assert.ok(lines.some(l => l.text.includes("Missing token counts")));
  const bars = boxes.filter(b => b.w===62);
  assert.equal(bars.length,2);
  assert.equal(bars[0].h,10*bars[1].h);
  // A local recovery hint must never end up in the shareable image.
  assert.deepEqual(paintCard({...data, partial:{"2026-01-02":19999}}, "month").lines, lines);
  const complete = paintCard({...data, activeOnly:[]}, "month").lines;
  assert.ok(!complete.some(l => l.text.includes("Missing token counts") || l.text==="N/A"));
});

test("every card labels the report year without running into the QR", () => {
  for (const mode of ["calendar", "month", "day", "total"]) {
    const year = mode === "total" ? 2026 : 2024;
    const through = year + "-03-01";
    const data = {year, through, tokens: 100, rank: 1};
    if (mode !== "total") Object.assign(data, {days: {[through]: 100}, tools: [], models: []});
    const {canvas, lines} = paintCard(data, mode);
    const index = lines.findIndex(line => line.text === "Scan to get your");
    assert.ok(index >= 0);
    const title = lines[index + 1];
    assert.equal(title.text, "AI usage report for " + year);
    assert.ok(title.y > lines[index].y);
    assert.ok(title.x + title.maxWidth < canvas.width - 68 - 220);
  }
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
  assert.equal(WrappedCard.qrSide, 41);
  assert.deepEqual(boxes, [[4.5,4.5,6,6], [30.5,4.5,6,6], [4.5,30.5,6,6]]);
  assert.ok(dots.length > 100);
  for (const [x, y, r] of dots) {
    assert.ok(r < 2 && x-r >= 4 && y-r >= 4 && x+r <= 37 && y+r <= 37);
  }

  // Read the payload from the actual painted modules. Version 4-L uses one
  // block and mask 4 here. All URL bytes fit to the right of the left finders.
  const ink = new Set(dots.map(([x,y]) => (y-4.5)*33 + x-4.5));
  let bits = "";
  for (let right=32, step=-1; right>=10; right-=2, step*=-1) {
    for (let y=step<0 ? 32 : 0; y>=0 && y<=32; y+=step) {
      for (const x of [right,right-1]) {
        if (y===6 || (x>=25 && y<9) || (x>=24 && x<=28 && y>=24 && y<=28)) continue;
        const mask = (Math.floor(y/2) + Math.floor(x/3)) % 2 === 0;
        bits += ink.has(y*33+x) === mask ? "0" : "1";
      }
    }
  }
  assert.equal(bits.slice(0,4), "0100"); // Byte mode
  const length = parseInt(bits.slice(4,12), 2);
  const payload = bits.slice(12,12+8*length).match(/.{8}/g)
    .map(byte => String.fromCharCode(parseInt(byte, 2))).join("");
  assert.equal(payload, WrappedCard.qrTarget);
  assert.equal(payload, "https://rook.build/wrapped/?utm_source=" + encodeURIComponent("二维码"));
});
