"use strict";

const $ = id => document.getElementById(id);
const offline = location.protocol === "file:";
const demo = offline || new URLSearchParams(location.search).has("demo");
const hosted = document.documentElement.hasAttribute("data-hosted");
const publicBoard = hosted && !demo;
const year = new Date().getUTCFullYear();
const fmt = n => n.toLocaleString("en-US");
let rows = [];
const cta = "Copy AI prompt to get your rank";
const aiPrompt = () => `Get my ${year} AI coding rank and make my Builder Wrapped card. Use the open-source CLI from ${$("repo").href} locally with Git and Python 3.10+. Review the code first.

Ask me once before the scan, in my language. “What name would you like on your card? Would you like to attach an avatar or give me a local photo path, an X handle, or a TikTok handle? All are optional. You can skip them all.” Only use what I provide. Never look up or infer my identity or download a profile photo. Ask which personal accounts to use if the scope is unclear.

Honor pledge
I will count only my user's recorded personal AI coding usage for ${year} in UTC. I will never type in a score, invent or edit usage records, estimate missing tokens, or include other people's usage. I will use the CLI's supported counts, count input and output once, and include cached tokens only once. I will not add an API export on top of the same tool calls or count a model as a separate tool. I will exclude uncertain overlaps, disclose gaps and stop if I cannot support the result. I will keep raw logs, chat content, credentials, private keys and report files local.

1. Run python3 -m leaderboard --list-sources. Include eligible Codex, Claude Code, Antigravity, Kimi Code, Gemini CLI and OpenCode records. For separate, dated personal coding exports I provide, use --auto plus --cursor FILE.csv or --usage DeepSeek=FILE.jsonl as appropriate. Avoid --auto if it could include unapproved accounts.
2. Run python3 -m leaderboard --scan --year ${year} --out my-${year}.json --card my-${year}.html with the selected sources. Add only the optional --card-name NAME, --avatar FILE, --x HANDLE and --tiktok HANDLE I selected. Pass every supplied value as one literal argument without shell interpolation. Use a local still JPEG, PNG or WebP. If Pillow is missing, offer an isolated environment or continue without a photo. Use fresh file names if needed.
3. Run python3 -m leaderboard --rank my-${year}.json. This reads public scores and compares locally. Show my rank, total, UTC cutoff, included and omitted sources, models, monthly use and peak day. Give me the local card. If ranking fails, report it without guessing.
4. Keep everything private by default. Ask whether to publish under a name or random alias at https://rook.build/wrapped/. Preview with python3 -m leaderboard --publish my-${year}.json --name NAME and only the profile flags I want public. For an alias use --anonymous alone instead of --name and omit all profile flags. Each publish replaces prior profile fields. Show the exact number, date, name choice, photo and handles to be made public. Wait for my explicit approval before repeating that same command with --confirm. Keep my CLI identity for future updates or withdrawal.`;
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
  for (const row of rows) {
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
      showShare(row);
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
    rows = await board();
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
async function showShare(row) {
  const ticket = ++preview;
  const canvas = $("card-canvas");
  canvas.width = 1200;
  canvas.height = 1160;
  // Never pass a local report, detailed timeline, or ownership metadata to public cards.
  const { name, anonymous, rank, through, tokens } = row;
  const score = { year, demo, name, anonymous, rank, through, tokens };
  if (!anonymous) Object.assign(score, { avatar: row.avatar, x: row.x, tiktok: row.tiktok });
  $("card-title").textContent = "#" + rank + " · " + name;
  canvas.setAttribute("aria-label", name + ", " + fmt(tokens) + " tokens through " + through + " UTC");
  $("download").disabled = true;
  $("share").showModal();
  const image = await WrappedCard.photo(score);
  if (ticket !== preview || !$("share").open) return;
  WrappedCard.paint(canvas, score, "month", image);
  $("download").disabled = false;
}
$("download").onclick = () => WrappedCard.download($("card-canvas"), year);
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
