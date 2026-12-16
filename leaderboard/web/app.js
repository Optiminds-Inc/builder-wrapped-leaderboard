"use strict";

const $ = id => document.getElementById(id);
const offline = location.protocol === "file:";
const demo = offline || new URLSearchParams(location.search).has("demo");
const hosted = document.documentElement.hasAttribute("data-hosted");
const publicBoard = hosted && !demo;
const current = new Date().getUTCFullYear();
const fmt = n => n.toLocaleString("en-US");
const tools = ["codex", "claudeCode", "cursor"];
let year = current;
let rows = [];
let estimate = null;
let report = null;
let privateReport = null;
let importing = 0;
const cutoff = () => year === current ? new Date().toISOString().slice(0, 10) : year + "-12-31";
const command = () => "python3 -m leaderboard --scan --year " + year + " --out my-" + year + ".json --card my-" + year + ".html";
const quickStart = () => [
  "git clone " + $("repo").href + ".git",
  "cd builder-wrapped-leaderboard",
  command()
].join("\n");
const withdrawCommand = () => `python3 -m leaderboard --withdraw ${year} --confirm`;
const aiPrompt = () => `Make my ${year} Builder Wrapped privately. Use the current open-source CLI from ${$("repo").href} with Git and Python 3.10+. Review the source before running it. Start with python3 -m leaderboard --list-sources. Limit the scan to my personal AI coding activity. If accounts or scope are unclear, ask me first.

Include Codex, Claude Code, Google Antigravity, Kimi Code, Gemini CLI and OpenCode where available. Include personal coding exports I provide for Cursor, DeepSeek and other tools. If none are provided, proceed and list what I can add later. Use --auto with --cursor FILE.csv and/or --usage DeepSeek=FILE.jsonl for non-overlapping dated CSV, JSON or JSONL usage records. A model inside another tool is not a second source. Count each call once. Skip unsupported or missing counts and tell me what was excluded. No estimates, team totals, browser history, credentials or chat content. Use only the CLI to read usage records. If a file already exists, use fresh output names in both the scan and any approved publish command.

Run the following in the project directory, adding selected source flags if needed.
${command()}

Show the UTC cutoff, total, tool and model breakdowns, monthly distribution, first activity, halfway date and peak day from the local summary. Give me the local HTML card with daily, monthly and calendar views and PNG export. Keep logs, detailed data, profile keys and files private.

Only publish if I explicitly approve the exact total, cutoff and a display name or random alias for the public rook.build board. Then run python3 -m leaderboard --publish my-${year}.json --name "NICKNAME" --confirm with the display name as a single literal argument without shell interpolation. For a random alias replace --name "NICKNAME" with --anonymous. I can update from this CLI profile or remove my entry with ${withdrawCommand()}. Do not withdraw anything now.`;
let saving = false;
const mine = () => rows.find(row => row.mine);
const others = () => rows.filter(row => !row.mine);
const rankFor = tokens => 1 + rows.filter(row => !row.mine && row.tokens > tokens).length;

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

// Each year's sample standings exist only in memory. This mode never calls the API.
const samples = new Map();
function demoBoard(method, body) {
  if (!samples.has(year)) {
    const entries = [
      ["Mika Park", 1482600317], ["Anon-7F8AD2C1", 1173200449], ["kai.dev", 973156820],
      ["Lena Ito", 811218504], ["Omar S", 699120087], ["Anon-159FCED2", 504198625],
      ["Jo Park", 382710244], ["Nadia", 382710244], ["nico", 97239800],
      ["Arden", 56080242], ["Lin", 8100469], ["Milo", 3216190]
    ];
    const offset = current - year;
    samples.set(year, entries.map((item, i) => {
      const name = entries[(i + offset) % entries.length][0];
      return { name, through: cutoff(), tokens: Math.round(item[1] / (1 + offset)), anonymous: name.startsWith("Anon-"), mine: false };
    }));
  }
  let entries = samples.get(year);
  if (method !== "GET") {
    const previous = entries.find(row => row.mine);
    entries = entries.filter(row => !row.mine);
    if (method === "POST") {
      const anonymous = body.visibility === "anonymous";
      const name = anonymous ? (previous?.anonymous ? previous.name :
        "Anon-" + crypto.getRandomValues(new Uint32Array(1))[0].toString(16).toUpperCase().padStart(8, "0")) : body.name;
      if (entries.some(e => e.name.toLowerCase() === name.toLowerCase())) {
        throw new Error("That display name is taken.");
      }
      const source = body.report || previous;
      if (!source) throw new Error("Import a scan first.");
      entries.push({ name, through: source.through, tokens: source.tokens, anonymous, mine: true });
    }
    samples.set(year, entries);
  }
  entries.sort((a, b) => b.tokens - a.tokens || a.name.localeCompare(b.name));
  entries.forEach((e, i) => {
    e.rank = i && e.tokens === entries[i - 1].tokens ? entries[i - 1].rank : i + 1;
  });
  return entries;
}

async function board(method = "GET", body) {
  if (demo) return demoBoard(method, body);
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
  $("eyebrow").textContent = year + "   /   AI coding";
  $("open").textContent = mine() ? "My entry" : demo ? "Try a sample" : "Import report";
  $("count").textContent = rows.length + (rows.length === 1 ? " builder" : " builders");
  $("empty").hidden = !!rows.length;
  if (publicBoard) $("empty").textContent = "No public entries for " + year + " yet. Only personal scans can join.";
  $("results").hidden = !rows.length;
  $("estimate").hidden = !estimate;
  if (estimate) {
    $("estimate").firstElementChild.textContent = "Private estimate   ·   " + fmt(estimate) +
      " tokens   ·   You’d rank #" + rankFor(estimate) + " of " + (others().length + 1) + ".";
  }
  const tbody = $("results").tBodies[0];
  tbody.replaceChildren();
  const batch = document.createDocumentFragment();
  for (const row of rows) {
    const tr = element("tr");
    tr.classList.toggle("mine", row.mine);
    tr.classList.toggle("winner", row.rank === 1);
    const builder = element("div", null, "builder");
    builder.append(emblem(row.name), element("span", row.name));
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
    card.setAttribute("aria-label", "Share card for " + row.name);
    card.onclick = () => showShare(row);
    action.append(card);
    tr.append(element("td", row.rank), person, scale, amount, action);
    batch.append(tr);
  }
  tbody.append(batch);
}

async function loadYear() {
  year = Number($("year").value);
  privateReport = null;
  estimate = null;
  $("inline-total").value = "";
  $("rank-error").hidden = true;
  $("open").disabled = $("rank-it").disabled = $("year").disabled = true;
  $("feedback").hidden = true;
  if (publicBoard) {
    $("quick").hidden = false;
    $("prompt").textContent = aiPrompt();
    $("quick-commands").textContent = quickStart();
    $("copy-prompt").textContent = "Copy AI prompt";
    $("withdraw").textContent = withdrawCommand();
    $("copy").textContent = "Copy commands";
  }
  try {
    rows = await board();
    draw();
    $("open").disabled = $("rank-it").disabled = false;
  } catch (error) {
    rows = [];
    draw();
    $("empty").hidden = true;
    $("count").textContent = "Unavailable";
    $("failure").textContent = publicBoard ? error.message : "Couldn’t load this board. Check the local server.";
    $("feedback").hidden = false;
  } finally {
    $("year").disabled = false;
  }
}

function getTokens() {
  if ($("tools").hidden) return Usage.parseCount($("total").value);
  return Usage.total(Object.fromEntries(tools.map(key => [key, Usage.parseCount($(key).value)])));
}

function byTool(on) {
  $("tools").hidden = !on;
  $("total").hidden = on;
  $("toggleTools").textContent = on ? "Enter one total" : "Enter by tool";
  $("unit").textContent = year + (on ? " tokens by tool" : " total tokens");
  $("unit").htmlFor = on ? "codex" : "total";
}

function preview() {
  const mode = $("form").elements.mode.value;
  const named = mode === "named";
  const sharing = mode !== "private";
  const remove = !sharing && mine();
  const name = $("alias").value.trim();
  $("named").hidden = !named;
  $("confirm").hidden = !sharing && !remove;
  $("confirm").lastElementChild.textContent = remove ? "Remove my current entry from this board." :
    demo ? "Show this demo entry until I reload." :
    publicBoard ? "This is my personal usage. I agree to publish this entry on the internet." :
    "This is only my own usage. Show my entry on this board.";
  $("description").textContent = sharing ?
    (publicBoard ? "Anyone online can see " : "This board will show ") +
    (named ? "your chosen name" : "a random alias") + ", scan date and token total. " +
    (publicBoard ? "Sharing sends a yearly profile ID to prevent duplicates. Your logs stay local. You need site storage to edit or delete your entry. Clearing this browser’s site data loses that access." :
      demo ? "Your changes stay in this tab." : "A yearly profile code prevents duplicate entries and is never displayed.") :
    remove ? "This deletes your shared entry for " + year + ". Only the private estimate will remain in this tab." :
    "Your total stays in this tab. You won’t appear on the board.";
  const verb = mine() ? "Update entry" : named ? "Join with name" : "Join anonymously";
  $("save").textContent = sharing ? verb : remove ? "Leave and compare privately" : "Compare privately";
  $("save").disabled = true;
  message("error");
  const source = report || mine();
  $("inputs").hidden = sharing || !!report || !!mine();
  $("sample").hidden = !demo || !!report;
  $("command").textContent = command();
  $("command").hidden = !!source || demo;
  $("report-note").textContent = source ?
    (demo && (!report || report.sample) ? "Demo scan" : "Personal scan") + " · through " + source.through + " UTC" :
    demo ? "Try a fictional scan to join this demo. Manual totals are private." :
    "To join, load a file from this command. Manual totals stay private.";
  $("pick").textContent = source ? "Load another report" : "Import personal report";
  let tokens;
  try {
    tokens = source ? source.tokens : sharing ? 0 : getTokens();
  } catch (error) {
    $("projection").textContent = "Check your token total.";
    message("error", error.message);
    return;
  }
  $("projection").textContent = tokens ?
    fmt(tokens) + " tokens  ·  Projected #" + rankFor(tokens) + " of " + (others().length + 1) :
    sharing ? "Import a personal scan to join." : "Enter your tokens to see a private estimate.";
  if (named && (name === "." || name === ".." || /^__.*__$/.test(name))) {
    message("error", "That display name is reserved. Choose another name.");
    return;
  }
  if (named && name && (!/^[\p{L}\p{N}_. -]{1,32}$/u.test(name) || /^anon-/i.test(name))) {
    message("error", "Use letters, numbers, spaces, periods, underscores or hyphens. Anon- is reserved.");
    return;
  }
  $("save").disabled = saving || !tokens || (named && !name) || (!$("confirm").hidden && !$("consent").checked);
}

function edit() {
  report = privateReport;
  $("form").reset();
  const entry = mine();
  $("entry-title").textContent = entry ? "Manage my entry" : "Check my rank";
  $("total").value = entry || estimate ? fmt(entry?.tokens || estimate) : "";
  $("alias").value = entry && !entry.anonymous ? entry.name : "";
  $("form").elements.mode.value = !entry ? "private" : entry.anonymous ? "anonymous" : "named";
  $("remove").hidden = !entry;
  byTool(false);
  preview();
  $("entry").showModal();
}

function changed() {
  $("consent").checked = false;
  preview();
}

async function save(withdrawOnly = false) {
  if (saving || (!withdrawOnly && $("save").disabled)) return;
  const mode = $("form").elements.mode.value;
  const tokens = withdrawOnly ? 0 : ((report || mine())?.tokens ?? getTokens());
  saving = true;
  $("form").inert = true;
  try {
    if (withdrawOnly || mode === "private") {
      if (mine()) rows = await board("DELETE", { year });
      estimate = withdrawOnly ? null : tokens;
      privateReport = withdrawOnly ? null : report;
    } else {
      const payload = { year, visibility: mode, consent: $("consent").checked, personal: true };
      if (report) payload.report = report;
      if (mode === "named") payload.name = $("alias").value.trim();
      rows = await board("POST", payload);
      privateReport = null;
      estimate = null;
    }
    $("inline-total").value = estimate ? fmt(estimate) : "";
    $("rank-error").hidden = true;
    draw();
    $("entry").close();
  } catch (error) {
    message("error", error.message);
  } finally {
    saving = false;
    $("form").inert = false;
  }
}

$("form").oninput = e => e.target === $("consent") ? preview() : changed();
$("form").onsubmit = e => { e.preventDefault(); save(); };
$("entry").oncancel = e => { if (saving) e.preventDefault(); };
$("entry").onclose = () => {
  importing++;
  report = null;
  $("form").reset();
  $("projection").textContent = "";
};
$("remove").onclick = () => {
  if (confirm("Delete your " + year + " entry? The board will be ranked again.")) save(true);
};
$("toggleTools").onclick = () => {
  if ($("tools").hidden) {
    byTool(true);
  } else {
    try { $("total").value = fmt(getTokens()); }
    catch { $("total").value = ""; }
    byTool(false);
  }
  changed();
};
async function parseReport(data) {
  const fields = ["format", "year", "through", "participant", "tokens"];
  if (Object.keys(data).length !== 6 || data.format !== "bw-personal-v1" || data.year !== year ||
      !Number.isSafeInteger(data.tokens) || data.tokens < 1 ||
      typeof data.participant !== "string" || !/^[0-9a-f]{64}$/.test(data.participant) ||
      typeof data.through !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(data.through) ||
      !data.through.startsWith(year + "-") || data.through > cutoff() ||
      !Number.isFinite(Date.parse(data.through)) || new Date(data.through).toISOString().slice(0, 10) !== data.through) {
    throw new Error("Use an unmodified personal scan for the selected year.");
  }
  const text = fields.map(k => data[k]).join("|");
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  const digest = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
  if (digest !== data.checksum) throw new Error("Report changed. Generate a fresh copy.");
  return data;
}

$("sample").onclick = () => {
  if (!demo) return;
  report = { sample: true, tokens: 1605732041, through: cutoff() };
  changed();
};
$("pick").onclick = () => $("file").click();
$("file").onchange = async () => {
  const file = $("file").files[0];
  if (!file) return;
  const ticket = ++importing;
  $("file").value = "";
  $("consent").checked = false;
  $("save").disabled = true;
  try {
    if (file.size > 4096) throw new Error("Choose a Builder Wrapped summary under 4 KB.");
    const text = await file.text();
    const data = JSON.parse(text);
    const scan = data?.format ? await parseReport(data) : null;
    if (ticket !== importing || !$("entry").open) return;
    if (!scan) {
      if (mine()) throw new Error("Use a personal scan to replace an existing score.");
      const parts = Usage.parseSummary(text, year);
      $("form").elements.mode.value = "private";
      byTool(true);
      for (const key of tools) $(key).value = fmt(parts[key]);
    }
    report = scan;
    changed();
  } catch (error) {
    if (ticket !== importing) return;
    report = null;
    changed();
    $("save").disabled = true;
    message("error", error instanceof SyntaxError ? "Choose a valid Builder Wrapped JSON file." : error.message);
  }
};
function showShare(row) {
  const alias = $("card-alias");
  alias.hidden = !!row.rank;
  alias.value = "";
  const render = () => WrappedCard.paint($("card-canvas"), {
    ...row, name: row.name || alias.value.trim(), year, demo
  });
  alias.oninput = render;
  render();
  $("share").showModal();
}
$("download").onclick = () => WrappedCard.download($("card-canvas"), year);
$("estimate-card").onclick = () => showShare({ tokens: estimate, through: privateReport?.through || cutoff() });
$("rank-form").onsubmit = event => {
  event.preventDefault();
  if ($("rank-it").disabled) return;
  const error = $("rank-error");
  try {
    const total = Usage.parseCount($("inline-total").value);
    if (!total) throw new Error("Enter a token total greater than zero.");
    estimate = total;
    privateReport = null;
    $("inline-total").value = fmt(total);
    error.hidden = true;
    draw();
  } catch (reason) {
    error.textContent = reason.message;
    error.hidden = false;
    $("inline-total").focus();
  }
};
$("open").onclick = edit;
$("retry").onclick = loadYear;
function setPanel(id) {
  for (const button of document.querySelectorAll(".quick-options button")) {
    const panel = $(button.getAttribute("aria-controls"));
    panel.hidden = panel.id !== id;
    button.setAttribute("aria-expanded", String(!panel.hidden));
  }
}
for (const button of document.querySelectorAll(".quick-options button")) {
  button.onclick = () => setPanel(button.getAttribute("aria-expanded") === "true" ? null : button.getAttribute("aria-controls"));
}

async function copyText(button, source, panel) {
  const text = source.textContent;
  try {
    await navigator.clipboard.writeText(text);
    if (text === source.textContent) {
      button.textContent = "Copied";
      setTimeout(() => {
        if (button.textContent === "Copied") {
          button.textContent = panel === "prompt" ? "Copy AI prompt" : "Copy commands";
        }
      }, 2000);
    }
  } catch {
    setPanel(panel);
    const range = document.createRange();
    range.selectNodeContents(source);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    button.textContent = "Copy selected text";
    source.scrollIntoView({ block: "nearest" });
  }
}
$("copy-prompt").onclick = () => copyText($("copy-prompt"), $("prompt"), "prompt");
$("copy").onclick = () => copyText($("copy"), $("quick-commands"), "manual");
$("forget").onclick = () => { estimate = privateReport = null; $("inline-total").value = ""; $("rank-error").hidden = true; draw(); };
$("rules").onclick = () => {
  $("howto").textContent = hosted ? quickStart() : command();
  $("example").textContent = JSON.stringify({ year, codex: 2400000, claudeCode: 1700000, cursor: 900000 }, null, 2);
  $("help").showModal();
};
for (const button of document.querySelectorAll(".close")) {
  button.onclick = () => button.closest("dialog").close();
}

document.body.classList.toggle("demo", demo);
$("source").textContent = demo ? "Sample data" : hosted ? "Public board" : "Local board";
$("readme").href = $("repo").href + "#readme";
$("seal").innerHTML = engraving();
$("cli-management").hidden = !publicBoard;
$("management").textContent = demo ?
  "This demo uses fictional data. Changes disappear on reload. Nothing reaches the leaderboard service." :
  hosted ? "Anyone on the internet can read the public board. A yearly profile ID helps prevent duplicate scores. Your prompts, code and raw logs stay local. Browser entries require site storage. Use My entry in the original browser to edit or delete them. Clearing site data removes your access and leaves the entry online." :
  "One entry per year per local profile. Use My entry to change your name or withdraw. Keep your browser cookie to manage it. Clearing it or using another browser loses access.";
if (!offline) {
  $("switch").hidden = false;
  $("switch").textContent = demo ? hosted ? "Public board" : "Local board" : "Try demo";
  $("switch").href = location.pathname + (demo ? "" : "?demo");
}
if (demo) $("notice").textContent = "Fictional entries. Reload to reset.";
if (publicBoard) $("notice").textContent = "Self-reported · Opt-in only · UTC";
for (let y = current; y >= 2020; y--) $("year").add(new Option(y, y));
$("year").onchange = loadYear;
loadYear();
