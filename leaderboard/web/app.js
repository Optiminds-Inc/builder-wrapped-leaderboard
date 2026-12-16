"use strict";

const $ = id => document.getElementById(id);
const offline = location.protocol === "file:";
const demo = offline || new URLSearchParams(location.search).has("demo");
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
const command = () => "python3 -m leaderboard --scan --year " + year + " --out my-" + year + ".json";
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
  const url = method === "GET" ? "/api/board?year=" + year : "/api/board";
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
  const winners = rows.filter(row => row.rank === 1);
  const top = winners[0];
  const group = winners.length > 1;
  $("eyebrow").textContent = year + (top ? group ? "   /   Shared first place" : "   /   Token leader" : "   /   Annual tokens");
  const headline = group && winners.length > 2 ? winners.length + " tied leaders" :
    winners.map(e => e.name).join(" & ") || "Open field";
  $("leader").textContent = headline;
  $("leader").classList.toggle("long", headline.length > 10);
  $("score").replaceChildren();
  if (top) {
    $("score").append(element("strong", fmt(top.tokens)), group ? "tokens each" : "tokens");
  } else {
    $("score").textContent = "No shared scores for " + year + " yet.";
  }
  $("open").textContent = mine() ? "My entry" : estimate ? "Edit estimate" : "Check my rank";
  $("count").textContent = rows.length + (rows.length === 1 ? " builder" : " builders");
  $("empty").hidden = !!rows.length;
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
    tr.append(element("td", row.rank), person, scale, amount);
    batch.append(tr);
  }
  tbody.append(batch);
}

async function loadYear() {
  year = Number($("year").value);
  privateReport = null;
  estimate = null;
  $("open").disabled = $("year").disabled = true;
  message("feedback");
  try {
    rows = await board();
    draw();
    $("open").disabled = false;
  } catch {
    rows = [];
    draw();
    $("leader").textContent = "Unavailable";
    $("score").textContent = "";
    $("empty").hidden = true;
    message("feedback", "Could not load this board. Check the local server and reload.");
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
    demo ? "Show this demo entry until I reload." : "This is only my own usage. Show my entry on this board.";
  $("description").textContent = sharing ?
    (named ? "Shown on the board: your chosen name, " : "Shown on the board: a random alias, ") +
    "the cutoff date and token total. A yearly profile code prevents duplicate entries and is never displayed." :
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
$("open").onclick = edit;
$("forget").onclick = () => { estimate = privateReport = null; draw(); };
$("rules").onclick = () => {
  $("howto").textContent = command();
  $("example").textContent = JSON.stringify({ year, codex: 2400000, claudeCode: 1700000, cursor: 900000 }, null, 2);
  $("help").showModal();
};
for (const button of document.querySelectorAll(".close")) {
  button.onclick = () => button.closest("dialog").close();
}

document.body.classList.toggle("demo", demo);
$("source").textContent = demo ? "Sample data" : "Local board";
$("seal").innerHTML = engraving();
$("management").textContent = demo ?
  "This demo uses fictional data. Changes disappear when you reload and never reach the local board." :
  "One entry per year per local profile. Use My entry to change your name or withdraw. Keep your browser cookie to manage it. Clearing it or using another browser loses access.";
if (!offline) {
  $("switch").hidden = false;
  $("switch").textContent = demo ? "Local board" : "Try demo";
  $("switch").href = demo ? "/" : "/?demo";
}
if (demo) $("notice").textContent = "Fictional entries. Reload to reset.";
for (let y = current; y >= 2020; y--) $("year").add(new Option(y, y));
$("year").onchange = loadYear;
loadYear();
