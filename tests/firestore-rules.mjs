// Run with Node 20+ and Java 21+ on PATH. FIRESTORE_EMULATOR_JAR can override the JAR.
// This test starts a fresh, loopback-only demo project. It never needs credentials.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createServer } from "node:net";
import { homedir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const project = "demo-builder-wrapped";
const host = "127.0.0.1";
const jar = process.env.FIRESTORE_EMULATOR_JAR ||
  join(homedir(), ".cache/firebase/emulators/cloud-firestore-emulator-v1.22.0.jar");
const rules = fileURLToPath(new URL("../firebase/firestore.rules", import.meta.url));
const listener = createServer().listen(0, host);
await once(listener, "listening");
const { port } = listener.address();
listener.close();
await once(listener, "close");
const emulator = spawn(process.env.JAVA || "java", [
  "-jar", jar, "--host", host, "--port", String(port),
  "--project_id", project, "--rules", rules
], { stdio: ["ignore", "pipe", "pipe"] });
let logs = "";
for (const stream of [emulator.stdout, emulator.stderr]) {
  stream.on("data", chunk => { logs = (logs + chunk).slice(-6000); });
}
const docs = "projects/" + project + "/databases/(default)/documents";
const endpoint = "http://" + host + ":" + port + "/v1/" + docs;
const base = "wrappedYears/2024/";
const a = "member-1";
const b = "member-2";
const aid = "a".repeat(32);
const bid = "b".repeat(32);
const ap = "c".repeat(64);
const bp = "d".repeat(64);
const day = "2024-05-12T00:00:00Z";
const s = stringValue => ({ stringValue });
const score = (name, anonymous = false) => ({
  name: s(name), nameKey: s(name.toLowerCase()), anonymous: { booleanValue: anonymous },
  tokens: { integerValue: "10000" }, through: { timestampValue: day }
});
// Synthetic JPEG marker bytes only. Rules validate the transport encoding.
const avatar = length => Buffer.concat([Buffer.from([255,216,255]), Buffer.alloc(length), Buffer.from([255,217])]).toString("base64");
const owner = (id, profile, name) => ({ id: s(id), profile: s(profile), nameKey: s(name.toLowerCase()) });
const put = (path, fields) => ({ update: { name: docs + "/" + base + path, fields } });
const del = path => ({ delete: docs + "/" + base + path });
const create = (uid, id, profile, name, extra = {}) => [
  put("scores/" + id, { ...score(name), ...extra }),
  put("owners/" + uid, owner(id, profile, name)),
  put("profiles/" + profile, { uid: s(uid) }),
  put("names/" + name.toLowerCase(), { uid: s(uid) })
];
const leave = (uid, id, profile, name) => [
  del("scores/" + id), del("owners/" + uid), del("profiles/" + profile), del("names/" + name.toLowerCase())
];

// Unsigned identities supported only by the local Firestore emulator.
function headers(uid, provider) {
  if (!uid) return {};
  const encode = obj => Buffer.from(JSON.stringify(obj)).toString("base64url");
  const now = Math.floor(Date.now() / 1000);
  const claims = { sub: uid, user_id: uid, iat: now, exp: now + 300, aud: project, auth_time: now,
    iss: "https://securetoken.google.com/" + project, firebase: { sign_in_provider: provider } };
  return { Authorization: "Bearer " + encode({ alg: "none", typ: "JWT" }) + "." + encode(claims) + "." };
}

let checks = 0;
async function check(label, uid, target, status = 403, provider = "anonymous") {
  const write = Array.isArray(target);
  const res = await fetch(endpoint + (write ? ":commit" : "/" + base + target), {
    method: write ? "POST" : "GET", redirect: "error", signal: AbortSignal.timeout(12000),
    headers: { ...headers(uid, provider), "Content-Type": "application/json" },
    body: write ? JSON.stringify({ writes: target }) : undefined
  });
  const data = await res.json();
  assert.equal(res.status, status, label + " " + JSON.stringify(data));
  checks++;
  return data;
}

try {
  for (let i = 0; i < 220; i++) {
    if (emulator.exitCode !== null) throw new Error("Cannot start Firestore emulator.");
    if (logs.includes("Dev App Server is now running") || logs.includes("API endpoint:")) break;
    if (i === 219) throw new Error("Emulator startup timed out.");
    await sleep(100);
  }
  const first = create(a, aid, ap, "Rook");
  await check("no auth", null, first);
  await check("non-anonymous provider", a, first, 403, "password");
  for (let i = 0; i < first.length; i++) {
    await check("orphan create " + i, a, [first[i]]);
    await check("missing document " + i, a, first.filter((_, j) => i !== j));
  }
  for (const extra of [
    { nameKey: s("other") }, { nameKey: s("Rook") }, { nameKey: { nullValue: null } },
    { owner: s(a) }, { tokens: { integerValue: "0" } }, { tokens: { doubleValue: 4.5 } },
    { tokens: { integerValue: "9007199254740992" } }, { through: { timestampValue: "2023-05-01T00:00:00Z" } },
    { through: { timestampValue: "2024-01-01T12:00:00Z" } }, { anonymous: { booleanValue: true } }
  ]) {
    await check("invalid score fields", a, create(a, aid, ap, "Rook", extra));
  }
  const missingKey = create(a, aid, ap, "Rook");
  delete missingKey[0].update.fields.nameKey;
  await check("missing public name key", a, missingKey);
  for (const invalid of ["Anon-12345678", "anon-lower", " leading", "trailing ", "Rook@", "a".repeat(33)]) {
    await check("invalid name", a, create(a, aid, ap, invalid));
  }

  await check("create", a, first, 200);
  await check("read own owner", a, "owners/" + a, 200);
  await check("public score", null, "scores/" + aid, 200);
  const result = await check("public leaderboard", null, "scores", 200);
  assert.deepEqual(result.documents[0].fields, score("Rook"));
  const updateProfile = fields => [put("scores/" + aid, { ...score("Rook"), ...fields })];
  const breakdown = {days: {"2024-05-01": 6000, "2024-05-12": 4000}, tools: [["Codex",10000]], models:[["GPT-5.2",7500],["Other",2500]]};
  const details = s(JSON.stringify(breakdown));
  await check("named aggregate data", a, updateProfile({details}), 200);
  const activity = s("0".repeat(121) + "5" + "0".repeat(10) + "5");
  await check("named activity data", a, updateProfile({details, activity}), 200);
  const mixed = s("6" + "0".repeat(120) + "5" + "0".repeat(10) + "5");
  await check("activity-only days with usage", a, updateProfile({details, activity:mixed}), 200);
  await check("activity-only dates need opt-in details", a, updateProfile({activity:mixed}));
  await check("cannot send activity without aggregate data", a, updateProfile({activity}));
  for (const invalid of [
    s(""), s("5".repeat(132)), s("5".repeat(134)), s("5".repeat(367)),
    s("0".repeat(133)), s("6".repeat(133)), s("6".repeat(132) + "4"),
    s("5".repeat(132) + "7"), s("5".repeat(132) + "x"), {integerValue:"5"}
  ]) await check("invalid activity data", a, updateProfile({details, activity:invalid}));
  for(const invalid of ["", "{}", "x".repeat(14001), JSON.stringify({...breakdown, sources:["private"]}),
      JSON.stringify({...breakdown,activeOnly:["2024-01-01"]}),
      JSON.stringify({...breakdown,days:{"2023-01-01":10000}}),
      JSON.stringify({...breakdown,tools:[["<script>",10000]]})]){
    await check("invalid aggregate data", a, updateProfile({details:s(invalid)}));
  }
  const profile = { details, activity, x: s("A_1"), xKey: s("a_1"),
    tiktok: s("Example.Name"), tiktokKey: s("example.name"), avatar: s(avatar(2)) };
  for (const key of ["x", "tiktok"]) {
    const field = key + "Key";
    await check("missing " + field, a, updateProfile({ [key]: profile[key] }));
    await check("orphaned " + field, a, updateProfile({ [field]: profile[field] }));
    await check("spoofed " + field, a, updateProfile({ ...profile, [field]: s("other") }));
    await check("mixed case " + field, a, updateProfile({ ...profile, [field]: profile[key] }));
    await check("valid isolated " + field, a,
      updateProfile({ [key]: profile[key], [field]: profile[field] }), 200);
  }
  for (const extra of [
    { x: s("") }, { x: s("@rook") }, { x: s("a".repeat(16)) }, { x: s("x\n") }, { x: { integerValue: "33" } },
    { tiktok: s("a") }, { tiktok: s("x".repeat(25)) }, { tiktok: s("a..b") }, { tiktok: s(".abc") },
    { tiktok: s("abc.") }, { tiktok: s("https://tiktok.com/@abc") }, { tiktok: { nullValue: null } },
    { avatar: s("https://example.org/face.jpg") }, { avatar: s("data:image/jpeg;base64," + avatar(2)) },
    { avatar: s(avatar(12284)) }, { avatar: s("/9j/AAAA") }, { avatar: s("/9j//9k") },
    { avatar: s("/9j/A/9k=") }, { avatar: s("/9j/<p>!/9k=") }, { avatar: { integerValue: "3" } },
    { ...profile, email: s("user@example.org") }
  ]) {
    // Include the matching index where possible so malformed handles exercise
    // the handle format check, not just the missing-key check above.
    for (const field of ["x", "tiktok"]) {
      if (field in extra) extra[field + "Key"] = s(extra[field].stringValue?.toLowerCase() ?? "");
    }
    await check("invalid profile", a, updateProfile(extra));
  }
  for (const bytes of [12281,12282,12283]) {
    await check("base64 boundary and padding", a, updateProfile({avatar: s(avatar(bytes))}), 200);
  }
  await check("add named profile", a, updateProfile(profile), 200);
  assert.deepEqual((await check("public profile", null, "scores/" + aid, 200)).fields,
    { ...score("Rook"), ...profile });
  await check("another user cannot change profile", b, updateProfile({x: s("new"), xKey: s("new")}));
  await check("clear optional fields", a, updateProfile({}), 200);
  for (const path of ["owners", "owners/" + a, "profiles/" + ap, "names/rook", "profiles", "names"]) {
    await check("private read by another participant", b, path);
    await check("private read without auth", null, path);
  }
  await check("duplicate name", b, create(b, bid, bp, "ROOK"));
  await check("duplicate profile", b, create(b, bid, ap, "Other"));
  await check("steal existing ID", b, create(b, aid, bp, "Other"));
  await check("profile swap", a, create(a, aid, bp, "Rook"));
  await check("score ID swap", a, create(a, bid, ap, "Rook"));
  await check("stale cutoff", a, [put("scores/" + aid, { ...score("Rook"), through: { timestampValue: "2024-05-11T00:00:00Z" } })]);
  await check("new total", a, [put("scores/" + aid, { ...score("Rook"), tokens: { integerValue: "42" } })], 200);
  await check("rename without lock", a, [put("scores/" + aid, score("Other"))]);
  const alias = "Anon-12ABC456";
  const rename = [
    put("scores/" + aid, score(alias, true)), put("owners/" + a, owner(aid, ap, alias)),
    del("names/rook"), put("names/" + alias.toLowerCase(), { uid: s(a) })
  ];
  await check("orphan old name", a, rename.filter((_, i) => i !== 2));
  await check("deny anonymous activity", a,
    [put("scores/" + aid, { ...score(alias, true), details, activity }), ...rename.slice(1)]);
  for (const key of Object.keys(profile)) {
    const withField = put("scores/" + aid, { ...score(alias, true), [key]: profile[key] });
    await check("deny profile on anonymous " + key, a, [withField, ...rename.slice(1)]);
  }
  await check("switch to anonymous", a, rename, 200);
  await check("reuse released name", b, create(b, bid, bp, "Rook"), 200);
  const remove = leave(a, aid, ap, alias);
  for (let i = 0; i < remove.length; i++) {
    await check("standalone deletion " + i, a, [remove[i]]);
    await check("incomplete removal " + i, a, remove.filter((_, j) => i !== j));
  }
  await check("cross-owner update", b, [put("scores/" + aid, score(alias, true))]);
  await check("cross-owner delete", b, remove);
  await check("leave", a, remove, 200);
  await check("second leave", b, leave(b, bid, bp, "Rook"), 200);
  await check("Unicode name", b, create(b, bid, bp, "小明"), 200);
  if (process.argv.includes("--sdk")) {
    const { integration } = await import("../firebase/check-standings.mjs");
    await integration(port, project);
  }
  // Run the actual REST reader with unprivileged requests against a fresh emulator year.
  const id = i => i.toString(16).padStart(32, "0");
  const writes = Array.from({ length: 103 }, (_, i) => {
    const fields = score("Builder " + i);
    fields.through = { timestampValue: day.replace("2024", "2022") };
    fields.tokens.integerValue = String(1000 - (i === 50 ? 49 : i));
    if (i === 102) Object.assign(fields, { x: s("Zee"), xKey: s("zee"), tiktok: s("Zi.X"), tiktokKey: s("zi.x") });
    return { update: { name: docs + "/wrappedYears/2022/scores/" + id(i), fields } };
  });
  const seed = await fetch(endpoint + ":commit", {
    method:"POST", headers: { Authorization: "Bearer owner", "Content-Type":"application/json" },
    body: JSON.stringify({ writes })
  });
  assert.equal(seed.status, 200);
  const { publicBoard } = await import("../firebase/public.js");
  const realFetch = globalThis.fetch;
  try {
    globalThis.fetch = (url, init) => {
      assert.ok(url.startsWith("https://firestore.googleapis.com/v1/" + docs + "/wrappedYears/2022"));
      return realFetch("http://" + host + ":" + port + new URL(url).pathname + new URL(url).search, init);
    };
    const reader = publicBoard({projectId:project}, 2022, null);
    const firstPage = await reader.board(2022);
    assert.equal(firstPage.length, 50);
    assert.equal(await reader.total(2022), 103);
    assert.equal(firstPage[49].rank, 50);
    const secondPage = await reader.more(2022);
    assert.equal(secondPage[0].rank, 50);
    assert.equal(secondPage[1].rank, 52);
    const last = await reader.more(2022);
    assert.equal(last.length, 3);
    assert.equal(new Set([...firstPage,...secondPage,...last].map(reader.id)).size, 103);
    assert.equal(reader.hasMore(2022), false);
    for (const q of ["bUIlder 102","@zee","@Zi."]) {
      const results = await reader.find(2022, q);
      assert.equal(results[0].id, id(102));
    }
    assert.equal((await reader.lookup(2022, id(102))).rank, 103);
    assert.equal((await reader.lookup(2022, reader.id(secondPage[0]))).rank, 50);
    console.log("Public queries passed across three pages with a boundary tie, name and handle lookup, and global ranks.");
  } finally { globalThis.fetch = realFetch; }
  console.log(checks + " Firestore emulator checks passed.");
} catch (err) {
  console.error(logs);
  throw err;
} finally {
  emulator.kill();
}
