"use strict";

const $ = id => document.getElementById(id);
const offline = location.protocol === "file:";
const demo = offline || new URLSearchParams(location.search).has("demo");
const hosted = document.documentElement.hasAttribute("data-hosted");
const publicBoard = hosted && !demo;
const year = new Date().getUTCFullYear();
const fmt = n => n.toLocaleString("en-US");
let rows = [];
let refreshing;
const cta = "Copy AI prompt to get your rank";
const aiPrompt = () => `Get my ${year} AI coding rank and make my Builder Wrapped card. Use the open-source CLI from ${$("repo").href} locally with Git and Python 3.10+. Review the code first.

Ask me once before the scan, in my language. “What name would you like on your card? Would you like to attach an avatar or give me a local photo path, an X handle, or a TikTok handle? All are optional. You can skip them all.” Only use what I provide. Never look up or infer my identity or download a profile photo. Ask which personal accounts to use if the scope is unclear.

Honor pledge
I will count only my user's recorded personal AI coding usage for ${year} in UTC. I will never type in a score, invent or edit usage records, estimate missing tokens, or include other people's usage. I will use the CLI's supported counts, count input and output once, and include cached tokens only once. I will not add an API export on top of the same tool calls or count a model as a separate tool. I will exclude uncertain overlaps, disclose gaps and stop if I cannot support the result. I will keep raw logs, chat content, credentials, private keys and report files local.

1. Run python3 -m leaderboard --list-sources. Include eligible Codex, Claude Code, Antigravity, Kimi Code, Gemini CLI and OpenCode records. For separate, dated personal coding exports I provide, use --auto plus --cursor FILE.csv or --usage DeepSeek=FILE.jsonl as appropriate. Avoid --auto if it could include unapproved accounts.
2. Run python3 -m leaderboard --scan --year ${year} --out my-${year}.json --card my-${year}.html with the selected sources. Add only the optional --card-name NAME, --avatar FILE, --x HANDLE and --tiktok HANDLE I selected. Pass every supplied value as one literal argument without shell interpolation. Use a local still JPEG, PNG or WebP. If Pillow is missing, offer an isolated environment or continue without a photo. Use fresh file names if needed.
3. Run python3 -m leaderboard --rank my-${year}.json. This reads public scores and compares locally. Show my rank, total, UTC cutoff, included and omitted sources, models, monthly use and peak day. Give me the local card. If ranking fails, report it without guessing.
4. Keep everything private by default. Ask whether to publish under a name or random alias at https://rook.build/wrapped/. Preview with python3 -m leaderboard --publish my-${year}.json --name NAME and only the profile flags I want public. For an alias use --anonymous alone instead of --name and omit all profile flags. For a named entry ask separately whether to share the activity card. Default to rank only. Explain that anyone could download exact daily UTC counts, tool and model totals, and derive activity dates, streaks and peaks. Only if I opt in, add --share-details my-${year}.html to the preview. Show the activity card and the public breakdown before asking for confirmation. Never upload either report file. Each publish replaces prior profile fields and clears any omitted details. Show the exact number, date, name choice, photo and handles to be made public. Wait for my explicit approval before repeating that same command with --confirm. Keep my CLI identity for future updates or withdrawal.`;
let saving = false;
const mine = () => rows.find(row => row.mine);

function element(tag, text, className) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function message(id, text = "") {
  $(id).textContent = text;
  $(id).hidden = !text;
}

function demoBoard() {
  const entries = [
      ["Mika Park", 1482600317], ["Anon-7F8AD2C1", 1173200449], ["kai.dev", 973156820],
      ["Lena Ito", 811218504], ["Omar S", 699120087], ["Anon-159FCED2", 504198625],
      ["Jo Park", 382710244], ["Nadia", 382710244], ["nico", 97239800],
      ["Arden", 56080242], ["Lin", 8100469], ["Milo", 3216190]
    ];
  const through = new Date().toISOString().slice(0, 10);
  return entries.map(([name, tokens]) => ({
    name, through, tokens, rank: 1 + entries.filter(([, count]) => count > tokens).length,
    anonymous: name.startsWith("Anon-"), mine: false
  }));
}

async function board(method = "GET", body) {
  if (demo) return demoBoard();
  if (hosted) {
    if (!window.WrappedCloud?.board) throw new Error("The public board couldn’t start. Reload the page to try again.");
    try {
      return await window.WrappedCloud.board(year, method, body);
    } catch (error) {
      if (error?.name === "SecurityError" || error?.name === "QuotaExceededError") {
        throw new Error("Enable site storage in this browser to manage your public entry.");
      }
      if (error instanceof TypeError || !error?.message) {
        throw new Error("Couldn’t reach the public board. Check your connection and try again.");
      }
      throw error;
    }
  }
  const url = method === "GET" ? "./api/board?year=" + year : "./api/board";
  const options = method === "GET" ? {} : {
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
  };
  const res = await fetch(url, options);
  const result = await res.json();
  if (!res.ok) throw new Error(result.error || "Could not load the board.");
  return result.entries;
}

// A decorative line engraving inspired by the Nocturne report.
function engraving() {
  const parts = [];
  for (let i = 0; i < 112; i++) {
    const a = i * Math.PI / 112;
    const radius = 149 + 37 * Math.sin(4 * a + .7) + 17 * Math.sin(6 * a - .65);
    const height = 92 + 21 * Math.cos(4 * a + 1.4);
    parts.push('<ellipse rx="' + radius + '" ry="' + height + '" transform="rotate(' + i * 180 / 112 + ')"/>');
  }
  return '<g transform="rotate(-16) scale(1.19 .86)" fill="none" stroke="currentColor" stroke-width=".77" opacity=".73">' +
    parts.join("") + '</g><g fill="currentColor">' +
    [[0,0,18],[-189,-72,7],[188,84,9],[200,-110,4],[-179,110,4]].map(([x,y,r]) =>
      '<path transform="translate(' + x + ' ' + y + ') scale(' + r + ')" d="M0 -1Q.04 -.04 1 0Q.04 .04 0 1Q-.04 .04 -1 0Q-.04 -.04 0 -1Z"/>'
    ).join("") + '</g>';
}

function emblem(name) {
  let seed = 0;
  for (const ch of name) seed = (seed * 31 + ch.codePointAt(0)) >>> 0;
  const n = 5 + seed % 10;
  const shape = ['<ellipse cy="-5" rx="3.5" ry="8"/>', '<path d="M0 -14L3 -5L0 0L-3 -5Z"/>',
    '<path d="M-1 -3L-3 -13L2 -10L2 -4Z" fill="currentColor"/>'][seed % 3];
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "-16 -16 32 32");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = '<g fill="none" stroke="currentColor" stroke-width="1.1">' +
    Array.from({ length: n }, (_, i) => '<g transform="rotate(' + i * 360 / n + ')">' + shape + '</g>').join("") + '</g>';
  return svg;
}

function draw() {
  const top = rows[0];
  $("manage").hidden = !mine();
  $("empty").hidden = !!rows.length;
  $("results").hidden = !rows.length;
  const tbody = $("results").tBodies[0];
  tbody.replaceChildren();
  const batch = document.createDocumentFragment();
  for (const [index, row] of rows.entries()) {
    const tr = element("tr");
    tr.classList.toggle("mine", row.mine);
    tr.classList.toggle("winner", row.rank === 1);
    const builder = element("div", null, "builder");
    const photo = !row.anonymous && WrappedCard.avatarURL(row.avatar);
    if (photo) {
      const img = element("img");
      img.alt = "";
      img.loading = "lazy";
      img.onerror = () => img.replaceWith(emblem(row.name));
      img.src = photo;
      builder.append(img);
    } else {
      builder.append(emblem(row.name));
    }
    const identity = element("div", null, "identity");
    identity.append(element("span", row.name));
    const links = element("div", null, "social");
    for (const [network, handle, url] of WrappedCard.socials(row)) {
      const link = element("a", network + " ↗");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer nofollow ugc";
      link.title = link.ariaLabel = network + " @" + handle;
      links.append(link);
    }
    if (links.childElementCount) identity.append(links);
    builder.append(identity);
    if (row.mine) builder.append(element("span", "You", "you"));
    const person = element("td");
    person.append(builder);
    const scale = element("td", null, "scale");
    const bar = element("div", null, "track");
    const fill = element("i");
    const percent = 100 * row.tokens / top.tokens;
    fill.style.width = percent + "%";
    bar.title = percent.toFixed(1) + "% of the top total";
    bar.append(fill);
    scale.append(bar);
    const amount = element("td", fmt(row.tokens));
    const stamp = element("time", "through " + row.through.slice(5));
    stamp.dateTime = row.through;
    stamp.title = "Scan cutoff · " + row.through + " UTC";
    amount.append(stamp);
    const action = element("td", null, "export");
    const card = element("button", "↗", "card-button");
    card.setAttribute("aria-label", "View " + row.name + "’s public card");
    card.setAttribute("aria-haspopup", "dialog");
    card.setAttribute("aria-controls", "share");
    // Keep the native button as the keyboard target and the table semantics intact.
    tr.onclick = event => {
      if (event.defaultPrevented || event.target.closest("a")) return;
      if (!card.contains(event.target) && window.getSelection()?.isCollapsed === false) return;
      card.focus({ preventScroll: true });
      showShare(row, index);
    };
    action.append(card);
    tr.append(element("td", row.rank), person, scale, amount, action);
    batch.append(tr);
  }
  tbody.append(batch);
}

async function identifyOwner(active) {
  if (!publicBoard || !window.WrappedCloud?.identify) return;
  try {
    const own = await window.WrappedCloud.identify(year, active);
    if (rows !== active || !own) return;
    own.mine = true;
    draw();
  } catch {
    if (rows !== active) return;
    $("failure").textContent = "Couldn’t check this browser’s entry.";
    $("feedback").hidden = false;
  }
}

async function loadBoard() {
  $("feedback").hidden = true;
  const cached = publicBoard && window.WrappedCloud?.cached?.(year);
  rows = cached || [];
  if (cached) {
    draw();
  } else {
    $("results").tBodies[0].replaceChildren();
    $("results").hidden = false;
    $("empty").hidden = $("manage").hidden = true;
  }
  $("results").setAttribute("aria-busy", "true");
  try {
    refreshing = board();
    rows = await refreshing;
    if (!cached || JSON.stringify(rows) !== JSON.stringify(cached)) {
      if ($("share").open) $("share").close();
      draw();
    }
    identifyOwner(rows);
  } catch (error) {
    if (!cached) $("results").hidden = true;
    $("failure").textContent = publicBoard
      ? (cached ? "Showing saved results. " : "") + error.message
      : "Couldn’t load the local board.";
    $("feedback").hidden = false;
  } finally {
    $("results").removeAttribute("aria-busy");
  }
}

$("manage").onclick = () => {
  if (!mine()) return;
  $("remove-note").textContent = "Remove " + mine().name + " from the " + year + " board? You’ll need a new scan to join again.";
  $("consent").checked = false;
  $("remove").disabled = true;
  message("error");
  $("entry").showModal();
};
$("consent").onchange = () => { $("remove").disabled = !$("consent").checked; };
$("entry").oncancel = e => { if (saving) e.preventDefault(); };
$("remove").onclick = async () => {
  if (saving || !mine() || !$("consent").checked) return;
  saving = true;
  $("entry").inert = true;
  try {
    rows = await board("DELETE", { year });
    refreshing = Promise.resolve(rows);
    draw();
    $("entry").close();
  } catch (error) {
    message("error", error.message);
  } finally {
    saving = false;
    $("entry").inert = false;
  }
};

let preview = 0;
let activeCard, renderedFile;
const dots = Array.from($("card-nav").querySelectorAll("button"));
const views = dots.map(button => button.dataset.view);
const cardLabels = Object.fromEntries(dots.map(button => [button.dataset.view, button.getAttribute("aria-label")]));
const actions = Array.from($("share").querySelectorAll(".card-controls button"));

let shareAction = 0;
let redirectTimer, noticeTimer;
function cancelShare() {
  shareAction++;
  clearTimeout(redirectTimer);
  clearTimeout(noticeTimer);
}
function shareMessage(text = "") {
  message("share-status", text);
  $("share-options").hidden = true;
}
function setReady(ready) {
  for (const button of actions) button.disabled = !ready;
}
function renderCard() {
  const { score, image, details, view } = activeCard;
  cancelShare();
  const ticket = ++preview;
  const canvas = $("card-canvas");
  renderedFile = null;
  setReady(false);
  shareMessage();
  if (details) {
    for (const button of dots) button.setAttribute("aria-current", String(button.dataset.view === view));
    $("card-position").textContent = cardLabels[view] + ", " + (views.indexOf(view) + 1) + " of " + views.length;
  }
  const summary = view === "total";
  $("share").classList.toggle("details", !!details);
  canvas.setAttribute("aria-label", score.name + ", " + fmt(score.tokens) + " tokens through " +
    score.through + " UTC, " + cardLabels[view]);
  WrappedCard.paint(canvas, summary ? score : {...score, ...details}, view, image);
  setReady(true);
  // Prepare the PNG without blocking interaction. Never reuse a stale view.
  canvas.toBlob(blob => {
    if (blob && ticket === preview && !renderedFile && $("share")?.open) {
      renderedFile = pngFile(blob, view);
    }
  }, "image/png");
}
function pngFile(bytes, view) {
  return new File([bytes], "builder-wrapped-" + year + "-" + view + ".png", {type:"image/png"});
}
function currentFile() {
  if (!activeCard || !$("share").open) return null;
  // If the user acts before toBlob finishes, preserve the share gesture.
  if (!renderedFile) {
    const url = $("card-canvas").toDataURL("image/png");
    const data = atob(url.slice(url.indexOf(",") + 1));
    const bytes = Uint8Array.from(data, c => c.charCodeAt(0));
    renderedFile = pngFile(bytes, activeCard.view);
  }
  return renderedFile;
}

// Fictional examples only ever appear on the explicitly marked demo board.
function sampleActivity({through, tokens, rank}) {
  const days = {};
  const weights = [];
  for (let ms = Date.UTC(year, 0, 1); ms <= Date.parse(through); ms += 86400000) {
    const weight = (ms / 86400000 * 37 + rank) % 107;
    if (weight >= 28 || !weights.length) weights.push([new Date(ms).toISOString().slice(0, 10), weight + 1]);
  }
  const sum = weights.reduce((n, [, w]) => n + w, 0);
  let left = tokens;
  for (const [date, w] of weights) {
    days[date] = Math.floor(tokens * w / sum);
    left -= days[date];
  }
  days[weights[0][0]] += left;
  const split = Math.round(tokens * .62);
  return {days, tools:[["Claude Code",split],["Codex",tokens-split]],
    models:[["Claude Sonnet",split],["GPT",tokens-split]]};
}

async function publicDetails(row, index) {
  if (row.anonymous) return null;
  if (demo) return sampleActivity(row);
  if (!publicBoard || !window.WrappedCloud?.details) return null;
  // A cached row lacks a document reference. Use its position only if the
  // refreshed list still matches. A changed list dismisses the old dialog.
  const live = (await refreshing)[index];
  if (live && live.name === row.name && live.through === row.through && live.tokens === row.tokens) {
    return window.WrappedCloud.details(live);
  }
  return null;
}

async function showShare(row, index) {
  cancelShare();
  const ticket = ++preview;
  const canvas = $("card-canvas");
  const { name, anonymous, rank, through, tokens } = row;
  const score = { year, demo, name, anonymous, rank, through, tokens };
  if (!anonymous) Object.assign(score, { avatar: row.avatar, x: row.x, tiktok: row.tiktok });
  $("card-title").textContent = "#" + rank + " · " + name;
  $("card-nav").hidden = true;
  $("share").classList.remove("details");
  renderedFile = activeCard = null;
  setReady(false);
  shareMessage();
  $("share").showModal();
  let failed = false;
  const pending = publicDetails(row, index).catch(() => { failed = true; return null; });
  const image = await WrappedCard.photo(score);
  if (ticket !== preview || !$("share").open) return;
  canvas.setAttribute("aria-label", name + ", " + fmt(tokens) + " tokens through " + through + " UTC");
  WrappedCard.paint(canvas, score, "total", image);
  const details = await pending;
  if (ticket !== preview || !$("share").open) return;
  activeCard = {score, image, details, view: details ? "calendar" : "total"};
  $("card-nav").hidden = !details;
  renderCard();
  if (failed) shareMessage("Showing rank only. Reopen the card to retry loading activity.");
}
$("share").addEventListener("close", () => {
  if (!$("share") || $("share").open) return;
  cancelShare();
  preview++;
  endDrag();
  activeCard = renderedFile = null;
  $("card-canvas").width = 1200;
});
function stepCard(offset) {
  if (!activeCard?.details || !$("share").open || !offset) return;
  const index = (views.indexOf(activeCard.view) + offset + views.length) % views.length;
  activeCard.view = views[index];
  renderCard();
  if (dots.includes(document.activeElement)) dots[index].focus({preventScroll:true});
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
    canvas.animate([{transform:"translateX(" + (Math.sign(offset) * 24) + "px)", opacity:.75},
      {transform:"translateX(0)", opacity:1}], {duration:160, easing:"ease-out"});
  }
}
dots.forEach((button, index) => {
  button.onclick = () => stepCard(index - views.indexOf(activeCard?.view));
});
$("share").addEventListener("keydown", event => {
  if (!activeCard?.details || event.altKey || event.metaKey || event.ctrlKey || event.shiftKey) return;
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  event.preventDefault();
  stepCard(event.key === "ArrowLeft" ? -1 : 1);
});

// Capture the pointer only on the image. Vertical scrolling and pinch zoom
// remain native, and a cancelled gesture must never switch the shared PNG.
const canvas = $("card-canvas");
let swipe;
function endDrag() {
  swipe = null;
  canvas.style.removeProperty("transform");
}
canvas.addEventListener("pointerdown", event => {
  if (!activeCard?.details || !event.isPrimary || event.button !== 0) return endDrag();
  swipe = {id:event.pointerId, x:event.clientX, y:event.clientY, ticket:preview};
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener("pointermove", event => {
  if (event.pointerId !== swipe?.id) return;
  const dx = event.clientX - swipe.x;
  if (Math.abs(dx) > Math.abs(event.clientY - swipe.y)) {
    canvas.style.transform = "translateX(" + Math.max(-40, Math.min(40, dx * .4)) + "px)";
  }
});
canvas.addEventListener("lostpointercapture", endDrag);
canvas.addEventListener("pointercancel", endDrag);
canvas.addEventListener("pointerup", event => {
  if (event.pointerId !== swipe?.id) return;
  const dx = event.clientX - swipe.x, dy = event.clientY - swipe.y;
  const sameCard = preview === swipe.ticket;
  endDrag();
  if (sameCard && Math.abs(dx) >= 40 && Math.abs(dx) > 1.5 * Math.abs(dy)) stepCard(dx < 0 ? 1 : -1);
});

function downloadCard() {
  if (!currentFile()) return;
  cancelShare();
  shareMessage();
  const a = element("a");
  a.href = URL.createObjectURL(renderedFile);
  a.download = renderedFile.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
async function copyPNG(file) {
  try {
    await navigator.clipboard.write([new ClipboardItem({"image/png":file})]);
    return true;
  } catch { return false; }
}
function nativeImage(file) {
  try { return !!navigator.share && !!navigator.canShare?.({files:[file]}); }
  catch { return false; }
}
function composeURL(platform, score) {
  if (platform === "tiktok") return "https://www.tiktok.com/upload";
  const name = demo ? "Demo" : score.name;
  const caption = name + " · #" + score.rank + " on the " + score.year +
    " AI Coding Leaderboard. " + fmt(score.tokens) + " tokens through " + score.through + ".";
  const page = new URL(WrappedCard.board);
  if (demo) page.searchParams.set("demo","1");
  page.searchParams.set("utm_source",platform);
  page.searchParams.set("utm_medium","social");
  page.searchParams.set("utm_campaign","wrapped");
  const url = new URL({
    x: "https://x.com/intent/tweet", bluesky:"https://bsky.app/intent/compose",
    threads:"https://www.threads.com/intent/post", linkedin:"https://www.linkedin.com/sharing/share-offsite/"
  }[platform]);
  if (platform === "linkedin") url.searchParams.set("url", page.href);
  else url.searchParams.set("text", caption + "\n\n" + page.href);
  return url.href;
}
function copiedHint(platform, label) {
  if (platform === "tiktok") return "Image copied. Opening TikTok upload…";
  const mac = /Mac/i.test(navigator.platform);
  if (/Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (mac && navigator.maxTouchPoints > 1)) {
    return "Image copied. Paste it in " + label + ".";
  }
  return "Image copied. Press " + (mac ? "⌘V" : "Ctrl+V") + " to paste in " + label + ".";
}

function manualShare(href, label) {
  shareMessage("Couldn’t copy the image. Download it to attach manually.");
  const link = element("a", "Open " + label + " ↗");
  link.href = href;
  link.rel = "noopener noreferrer";
  $("share-status").append(" ", link);
}

async function shareCard(platform) {
  const file = currentFile();
  if (!file) return;
  cancelShare();
  const action = shareAction;
  const current = () => action === shareAction && file === renderedFile && $("share").open;
  shareMessage();
  if (platform === "more") {
    if (!nativeImage(file)) {
      $("share-options").hidden = false;
      return;
    }
    try {
      await navigator.share({files:[file]});
    } catch (error) {
      if (current() && error?.name !== "AbortError") $("share-options").hidden = false;
    }
    return;
  }

  // Start the clipboard write while the original click still has user activation.
  const copied = await copyPNG(file);
  if (!current()) return;
  if (platform === "copy") {
    shareMessage(copied ? "Image copied." : "Couldn’t copy the image. Use download instead.");
    noticeTimer = setTimeout(() => shareMessage(), 2400);
    return;
  }
  const label = {x:"X", tiktok:"TikTok", bluesky:"Bluesky", threads:"Threads", linkedin:"LinkedIn"}[platform];
  const href = composeURL(platform, activeCard.score);
  if (!copied) return manualShare(href, label);
  shareMessage(copiedHint(platform, label));
  // Give the paste hint time to appear, then navigate without a popup.
  redirectTimer = setTimeout(() => {
    if (!current()) return;
    window.location.assign(href);
  }, 1250);
}

window.addEventListener("pagehide", () => {
  cancelShare();
  shareMessage();
});
$("download").onclick = downloadCard;
$("copy-image").onclick = () => shareCard("copy");
for (const name of ["x","tiktok","more","bluesky","threads","linkedin"]) {
  $("share-" + name).onclick = () => shareCard(name);
}

$("retry").onclick = loadBoard;
function reveal(open) {
  $("prompt").hidden = !open;
  $("review").setAttribute("aria-expanded", String(open));
  $("review").textContent = open ? "Hide prompt" : "View prompt";
}
$("review").onclick = () => reveal($("prompt").hidden);
$("copy-prompt").onclick = async () => {
  const source = $("prompt"), button = $("copy-prompt"), text = source.textContent;
  try {
    await navigator.clipboard.writeText(text);
    if (text !== source.textContent) return;
    button.textContent = "Copied! Paste into your agent";
    setTimeout(() => {
      if (button.textContent.startsWith("Copied!")) button.textContent = cta;
    }, 2700);
  } catch {
    reveal(true);
    const range = document.createRange();
    range.selectNodeContents(source);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    button.textContent = "Copy selected text";
    source.scrollIntoView({ block: "nearest" });
  }
};
$("rules").onclick = () => $("help").showModal();
for (const button of document.querySelectorAll(".close")) {
  button.onclick = () => button.closest("dialog").close();
}
$("readme").href = $("repo").href + "#readme";
$("seal").innerHTML = engraving();
if (!offline) {
  $("switch").hidden = false;
  $("switch").textContent = demo ? "Live board" : "Try demo";
  $("switch").href = location.pathname + (demo ? "" : "?demo");
}
$("sample").hidden = !demo;
$("results").setAttribute("aria-label", (demo ? "Sample" : year) + " AI coding rankings");
$("prompt").textContent = aiPrompt();
loadBoard();
