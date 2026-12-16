"use strict";

const $ = id => document.getElementById(id);
const publicBoard = document.documentElement.hasAttribute("data-hosted");
const year = new Date().getUTCFullYear();
const fmt = n => n.toLocaleString("en-US");
let rows = [];
let refreshing;
const cta = "Copy AI prompt to get your rank";
const aiPrompt = () => `Get my ${year} AI coding rank and make my Builder Wrapped card. Use the open-source CLI from ${$("repo").href} locally with Git and Python 3.10+. Review the code first.

Ask in my language before scanning. Confirm which personal accounts and local histories belong to me. Ask what name to use and whether I want to provide a local avatar, X handle or TikTok handle. All profile fields are optional. If I have a personal Codex login, ask whether to use the account's daily counts online to fill missing Codex dates. Confirm that these counts reflect my own coding. Explain that calendar boundaries can differ and account usage may overlap local logs across days. Default to offline. Only use what I provide. Never infer my identity or download a profile picture.

Honor pledge
I will count only my user's recorded personal AI coding usage for ${year}. I will use UTC timestamps and keep original dates for date-only summaries. I will never type in a score, invent or edit usage records, estimate missing tokens, or include other people's usage. I will use the CLI's supported counts, count input and output once, and include cached tokens only once. I will not add an API export on top of the same tool calls or count a model as a separate tool. I will use local counts first for each tool and date, disclose possible overlap across dates and any gaps and stop if I cannot support the result. I will keep raw logs, chat content, credentials, private keys and report files local.

1. Run python3 -m leaderboard --list-sources. Check for personal Codex (including compressed archives), Claude Code, Antigravity, Kimi Code, Gemini CLI and OpenCode records. For separate personal coding exports I supply, use --cursor FILE.csv or --usage DeepSeek=FILE.jsonl. Confirm there is no double counting. Never scan unapproved or shared accounts.
2. Start with Activity. If all automatic sources and histories are mine, run python3 -m leaderboard --scan --year ${year} --auto --include-activity --out my-${year}.json --card my-${year}.html. Only with my explicit consent and a compatible, already signed-in personal Codex CLI, add --codex-cloud to that command. For mixed histories use only approved source flags instead of --auto --include-activity and explain the narrower coverage. Add only my chosen --card-name NAME, --avatar FILE, --x HANDLE or --tiktok HANDLE. Use literal arguments and fresh output paths. Use a local still JPEG, PNG or WebP. Use Python 3.14 or zstandard for compressed Codex files and Pillow for photos.
3. Check coverage month by month, including early gaps. Keep every day with recorded personal activity lit, even if no token count survived. The CLI checks dated Cursor conversations, Claude activity records and Codex history. A mint square counts toward active days and streaks only. Review the private monthly coverage table for partial Cursor and Claude input/output and optional Codex account days without local counts. The CLI fills each tool's missing dates once. Use the resulting totals directly, never the difference on overlapping days. Show dated tokens separately from any undated cache. Keep source comparisons private. Never guess a count, use file modification times as evidence or hand-edit the report. For unsupported evidence, explain the gap and ask about a supported personal export.
4. If there is only a private coverage report, explain the gaps and stop. Otherwise run python3 -m leaderboard --rank my-${year}.json. This compares locally. Show the private Activity card, rank, tokens, cutoff, measured days, activity-only days, sources, gaps, recovered counts by source, model mix, monthly use and peak day. If a step fails, say which one. Do not guess.
5. Ask me to choose before publishing. Recommend the named Activity card at https://rook.build/wrapped/ and explain that anyone can download daily counts including recovered tokens, additional activity dates, tool and model totals and infer streaks and peaks. Offer named rank only, anonymous rank or staying private. No answer means private.
6. Preview the selected public option with python3 -m leaderboard --publish my-${year}.json --name NAME plus only approved profile flags. For Activity add --share-details my-${year}.html. For anonymous use --anonymous instead of --name with no profile or details. Show the exact public preview, including exposure of dates, photo and handles. Republishing removes omitted fields. Wait for explicit approval before repeating that same command with --confirm. Never upload either report file. Preserve my CLI identity locally for changes or withdrawal.`;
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

async function board(method = "GET", body) {
  if (publicBoard) {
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

// Each character is a day from Jan 1. A missing strip means rank-only.
function activityCells(row, identity) {
  const chart = element("td", null, "activity");
  const days = element("td", "—", "days");
  const streak = element("td", "—", "streak");
  const strip = row.activity;
  if (row.anonymous || !strip) {
    chart.textContent = "—";
    chart.title = "Activity not shared";
    return [chart, days, streak];
  }
  const colors = ["#242720","#425534","#65864c","#89b662","#a9d77a","#d2fa91","#65d6b2"];
  const paths = colors.map(() => "");
  const start = Date.UTC(year, 0, 1);
  const offset = (new Date(start).getUTCDay() + 6) % 7;
  const length = (Date.UTC(year + 1, 0, 1) - start) / 86400000;
  let active = 0, best = 0, run = 0, unmeasured = 0;
  for (let i = 0; i < strip.length; i++) {
    const shade = Number(strip[i]);
    if (shade) {
      active++;
      if (shade === 6) unmeasured++;
      best = Math.max(best, ++run);
    } else run = 0;
    const slot = offset + i;
    paths[shade] += "M" + Math.floor(slot / 7) * 6 + " " + slot % 7 * 6 + "h5v5h-5z";
  }
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 " + (Math.ceil((offset + length) / 7) * 6 - 1) + " 41");
  svg.setAttribute("role", "img");
  chart.title = (active - unmeasured) + " days with tokens · " + unmeasured + " days with activity only";
  svg.setAttribute("aria-label", chart.title);
  paths.forEach((d,i) => {
    if (!d) return;
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("fill", colors[i]);
    path.setAttribute("d", d);
    svg.append(path);
  });
  chart.append(svg);
  days.textContent = active;
  streak.textContent = best + (best === 1 ? " day" : " days");
  const compact = element("small", active + "d · " + best + "d streak", "mobile-activity");
  compact.setAttribute("aria-label", active + " active days, best streak " + streak.textContent);
  identity.append(compact);
  return [chart, days, streak];
}

function draw() {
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
    const amount = element("td", fmt(row.tokens));
    const stamp = element("time", "through " + row.through.slice(5));
    stamp.dateTime = row.through;
    stamp.title = "Scan cutoff · " + row.through + " UTC";
    amount.append(stamp);
    const action = element("td", null, "export");
    const card = element("button", null, "card-button");
    card.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="M12 15V3m-4.5 4.5L12 3l4.5 4.5M4 13v5a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-5"/></svg>';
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
    tr.append(element("td", row.rank), person, ...activityCells(row, identity), amount, action);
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
  $("share-more").setAttribute("aria-expanded", "false");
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

async function publicDetails(row, index) {
  if (row.anonymous) return null;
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
  const score = { year, name, anonymous, rank, through, tokens };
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
function composeURL(platform, score) {
  if (platform === "tiktok") return "https://www.tiktok.com/upload";
  const name = score.name;
  const caption = name + " · #" + score.rank + " on the " + score.year +
    " AI Coding Leaderboard. " + fmt(score.tokens) + " tokens through " + score.through + ".";
  const page = new URL(WrappedCard.board);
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

async function shareCard(platform) {
  const file = currentFile();
  if (!file) return;
  cancelShare();
  const action = shareAction;
  const current = () => action === shareAction && file === renderedFile && $("share").open;
  const expand = platform === "more" && $("share-options").hidden;
  shareMessage();
  if (platform === "more") {
    $("share-options").hidden = !expand;
    $("share-more").setAttribute("aria-expanded", String(expand));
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
  shareMessage(copied ? copiedHint(platform, label) : "Couldn’t copy the image. Opening " + label + "…");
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
$("results").setAttribute("aria-label", year + " AI coding rankings");
$("prompt").textContent = aiPrompt();
loadBoard();
