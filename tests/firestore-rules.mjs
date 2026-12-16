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
  name: s(name), anonymous: { booleanValue: anonymous },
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
    { owner: s(a) }, { tokens: { integerValue: "0" } }, { tokens: { doubleValue: 4.5 } },
    { tokens: { integerValue: "9007199254740992" } }, { through: { timestampValue: "2023-05-01T00:00:00Z" } },
    { through: { timestampValue: "2024-01-01T12:00:00Z" } }, { anonymous: { booleanValue: true } }
  ]) {
    await check("invalid score fields", a, create(a, aid, ap, "Rook", extra));
  }
  for (const invalid of ["Anon-12345678", "anon-lower", " leading", "trailing ", "Rook@", "a".repeat(33)]) {
    await check("invalid name", a, create(a, aid, ap, invalid));
  }

  await check("create", a, first, 200);
  await check("read own owner", a, "owners/" + a, 200);
  await check("public score", null, "scores/" + aid, 200);
  const result = await check("public leaderboard", null, "scores", 200);
  assert.deepEqual(Object.keys(result.documents[0].fields).sort(), ["anonymous", "name", "through", "tokens"]);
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
  const profile = { details, activity, x: s("a_1"), tiktok: s("example.name"), avatar: s(avatar(2)) };
  for (const extra of [
    { x: s("") }, { x: s("@rook") }, { x: s("a".repeat(16)) }, { x: s("x\n") }, { x: { integerValue: "33" } },
    { tiktok: s("a") }, { tiktok: s("x".repeat(25)) }, { tiktok: s("a..b") }, { tiktok: s(".abc") },
    { tiktok: s("abc.") }, { tiktok: s("https://tiktok.com/@abc") }, { tiktok: { nullValue: null } },
    { avatar: s("https://example.org/face.jpg") }, { avatar: s("data:image/jpeg;base64," + avatar(2)) },
    { avatar: s(avatar(12284)) }, { avatar: s("/9j/AAAA") }, { avatar: s("/9j//9k") },
    { avatar: s("/9j/A/9k=") }, { avatar: s("/9j/<p>!/9k=") }, { avatar: { integerValue: "3" } },
    { ...profile, email: s("user@example.org") }
  ]) await check("invalid profile", a, updateProfile(extra));
  for (const bytes of [12281,12282,12283]) {
    await check("base64 boundary and padding", a, updateProfile({avatar: s(avatar(bytes))}), 200);
  }
  await check("add named profile", a, updateProfile(profile), 200);
  assert.deepEqual((await check("public profile", null, "scores/" + aid, 200)).fields,
    { ...score("Rook"), ...profile });
  await check("another user cannot change profile", b, updateProfile({x: s("new")}));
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
  console.log(checks + " Firestore emulator checks passed.");
} catch (err) {
  console.error(logs);
  throw err;
} finally {
  emulator.kill();
}
