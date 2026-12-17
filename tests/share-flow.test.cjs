const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const { readFileSync } = require("node:fs");
const app = readFileSync(require.resolve("../leaderboard/web/app.js"), "utf8");

// Exercise the real button handlers without a system clipboard, browser or network.
async function card() {
  const timers = new Set(), copied = [], shared = [], visits = [];
  const nodes = new Map();
  function node() {
    return Object.assign(new EventTarget(), {
      children: [], append(...items) { this.children.push(...items); },
      classList: { remove() {}, toggle() {} }, style: { removeProperty() {} },
      querySelectorAll: () => [], setAttribute() {}, removeAttribute() {},
      replaceChildren() {}, showModal() { this.open = true; },
      close() { this.open = false; this.dispatchEvent(new Event("close")); }
    });
  }
  function get(id) {
    if (!nodes.has(id)) nodes.set(id, node());
    return nodes.get(id);
  }
  const dots = ["calendar", "month", "day", "total"].map(view => ({
    dataset: {view}, getAttribute: () => view, setAttribute() {}
  }));
  get("card-nav").querySelectorAll = () => dots;
  get("results").tBodies = [node()];
  get("card-canvas").toBlob = done => done(new Blob([get("card-canvas").view]));
  const row = {name:"Ada", through:"2026-02-01", rank:2, tokens:12345};
  const context = {
    URL, URLSearchParams, File, matchMedia: () => ({matches:true}),
    location: {protocol:"https:", search:"", assign: href => visits.push(new URL(href))},
    setTimeout(fn) { timers.add(fn); return fn; }, clearTimeout: fn => timers.delete(fn),
    addEventListener() {},
    document: {
      documentElement: {hasAttribute: () => true}, getElementById:get, querySelectorAll:() => [],
      createElement:node, createElementNS:node, createDocumentFragment:node
    },
    WrappedCloud: {board:async () => [row], id:value => value === row ? "a".repeat(32) : null, details:async () => ({})},
    WrappedCard: {
      board:"https://rook.build/wrapped/", avatarURL:() => null, socials:() => [], photo:async () => null,
      paint(canvas, score, view) { canvas.view = view; }
    },
    ClipboardItem: class { constructor(data) { this.png = data["image/png"]; } },
    navigator: {
      platform:"MacIntel", userAgent:"Macintosh", maxTouchPoints:0,
      clipboard:{write:async ([item]) => copied.push(item.png)},
      canShare: () => true, share:async ({files}) => shared.push(files[0])
    }
  };
  context.window = context;
  vm.runInNewContext(app, context);
  await new Promise(resolve => setImmediate(resolve));
  await context.showShare(row, 0);
  return {
    get, dots, copied, shared, visits, navigator:context.navigator, status:get("share-status"),
    activity: row => context.activityCells(row, node()),
    click: platform => get("share-" + platform).onclick(),
    advance() { for (const fn of timers) { timers.delete(fn); fn(); } }
  };
}

for (const [platform, destination] of Object.entries({
  x:"https://x.com/intent/tweet", tiktok:"https://www.tiktok.com/upload",
  bluesky:"https://bsky.app/intent/compose", threads:"https://www.threads.com/intent/post",
  linkedin:"https://www.linkedin.com/sharing/share-offsite/"
})) {
  test(platform + " copies the selected PNG and shows feedback before navigating", async () => {
    const page = await card();
    page.dots[1].onclick();
    await page.click(platform);
    assert.equal(page.shared.length, 0);
    assert.equal(page.copied.length, 1);
    assert.equal(page.copied[0].type, "image/png");
    assert.equal(await page.copied[0].text(), "month");
    assert.equal(page.status.hidden, false);
    assert.match(page.status.textContent, /copied/i);
    if (platform === "x") assert.match(page.status.textContent, /⌘V/);
    assert.equal(page.visits.length, 0);
    page.advance();
    assert.equal(page.visits.length, 1);
    const [url] = page.visits;
    assert.equal(url.origin + url.pathname, destination);
    if (platform !== "tiktok") {
      const link = new URL(url.searchParams.get("url") || url.searchParams.get("text").split("\n").pop());
      assert.equal(link.searchParams.get("utm_source"), platform);
      assert.equal(link.searchParams.get("year"), String(new Date().getUTCFullYear()));
      assert.equal(link.searchParams.get("id"), "a".repeat(32));
    }
  });
}

test("More toggles the additional platforms without a system sheet", async () => {
  const page = await card();
  await page.click("more");
  assert.equal(page.get("share-options").hidden, false);
  await page.click("more");
  assert.equal(page.get("share-options").hidden, true);
  page.advance();
  assert.equal(page.visits.length + page.copied.length + page.shared.length, 0);
});

test("mobile clipboard denial still opens X directly without claiming success", async () => {
  const page = await card();
  page.navigator.userAgent = "iPhone";
  page.navigator.clipboard.write = async () => { throw Error("Permission denied"); };
  await page.click("x");
  assert.match(page.status.textContent, /Couldn’t copy/);
  page.advance();
  assert.equal(page.visits[0].hostname, "x.com");
  assert.equal(page.shared.length, 0);
});

test("a late clipboard result cannot open a composer for another view", async () => {
  const page = await card();
  let finish;
  page.navigator.clipboard.write = () => new Promise(resolve => { finish = resolve; });
  const pending = page.click("x");
  page.advance();
  assert.equal(page.visits.length, 0);
  page.dots[2].onclick();
  finish();
  await pending;
  page.advance();
  assert.equal(page.visits.length, 0);
  assert.equal(page.status.hidden, true);
});

test("only the latest destination opens when a previous copy is still pending", async () => {
  const page = await card();
  page.navigator.platform = "Win32";
  let finish;
  const write = page.navigator.clipboard.write;
  page.navigator.clipboard.write = () => new Promise(resolve => { finish = resolve; });
  const pending = page.click("x");
  page.navigator.clipboard.write = write;
  await page.click("threads");
  finish();
  await pending;
  assert.match(page.status.textContent, /Ctrl\+V/);
  page.advance();
  assert.deepEqual(page.visits.map(url => url.hostname), ["www.threads.com"]);
});

test("closing or switching the card cancels pending navigation", async () => {
  for (const cancel of [p => p.get("share").close(), p => p.dots[3].onclick()]) {
    const page = await card();
    await page.click("x");
    cancel(page);
    page.advance();
    assert.equal(page.visits.length, 0);
  }
});

test("rankings count mint days once and keep rank-only rows private", async () => {
  const page = await card();
  const [mini, days, streak] = page.activity({activity:"006526060"});
  assert.equal(days.textContent, 5);
  assert.equal(streak.textContent, "4 days");
  assert.equal(mini.children.length, 1);
  assert.match(mini.title, /2 days with tokens · 3 days with activity only/);
  for (const row of [{}, {anonymous:true,activity:"0665"}]) {
    const [cell, count, best] = page.activity(row);
    assert.equal(cell.children.length, 0);
    assert.equal(count.textContent, "—");
    assert.equal(best.textContent, "—");
  }
});
