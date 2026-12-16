import assert from "node:assert/strict";
import { initializeApp, deleteApp } from "firebase/app";
import { getFirestore, connectFirestoreEmulator, setLogLevel } from "firebase/firestore/lite";
import { accessBoard } from "./standings.js";

// Exercise the production data adapter on an isolated year within the test emulator.
export async function integration(port, projectId) {
  setLogLevel("silent");
  assert.equal(projectId, "demo-builder-wrapped");
  const apps = [];
  function person(uid) {
    const app = initializeApp({ projectId, apiKey: "demo", appId: "demo" }, uid || "visitor");
    apps.push(app);
    const db = getFirestore(app);
    const options = uid ? { mockUserToken: { sub: uid, firebase: { sign_in_provider: "anonymous" } } } : {};
    connectFirestoreEmulator(db, "127.0.0.1", port, options);
    return (method = "GET", body) => accessBoard(db, uid, 2023, method, body);
  }
  const guest = person(null);
  const a = person("sdk-user-1"), b = person("sdk-user-2"), c = person("sdk-user-3");
  function entry(id, tokens, name) {
    const report = { format: "bw-personal-v1", year: 2023, participant: id.repeat(64), through: "2023-09-12", tokens };
    return { year: 2023, visibility: name ? "named" : "anonymous", name, personal: true, consent: true, report };
  }
  try {
    assert.deepEqual(await guest(), []);
    await assert.rejects(a("POST", { ...entry("a", 100), consent: false }));
    const [first] = await a("POST", entry("a", 100));
    assert.match(first.name, /^Anon-[0-9A-F]{8}$/);
    assert.equal(first.mine, true);
    assert.equal((await guest())[0].mine, false);
    await assert.rejects(b("POST", entry("a", 100)), { code: "permission-denied" });
    await b("POST", entry("b", 200, "Kai"));
    await assert.rejects(c("POST", entry("c", 200, "kAI")), { code: "permission-denied" });
    const ranks = await c("POST", entry("c", 200, "Robin"));
    assert.deepEqual(ranks.map(r => r.rank), [1, 1, 3]);
    assert.equal((await a("POST", entry("a", 250)))[0].name, first.name);
    const [renamed] = await a("POST", { ...entry("a", 0, "小明"), report: null });
    assert.equal(renamed.name, "小明");
    assert.equal(renamed.tokens, 250);
    const named = { ...entry("a", 0, "小明"), report: null };
    const profile = { x: "sample_13", tiktok: "my.example", avatar: "/9j//9k=" };
    for (const bad of [
      { avatar: "https://example.org/picture.jpg" }, { x: "@bob" }, { tiktok: "a..b" },
      { x: "x".repeat(16) }, { avatar: "/9j/" + "AAAA".repeat(4096) + "/9k=" },
      { privateNotes: "never store" }, { name: "different name" }, null, []
    ]) await assert.rejects(a("POST", { ...named, profile: bad }), /avatar and social/);
    const [withProfile] = await a("POST", { ...named, profile });
    assert.deepEqual(withProfile, { ...renamed, ...profile });
    const [publicRow] = await guest();
    assert.deepEqual(publicRow, { ...withProfile, mine: false });
    assert.deepEqual((await a("POST", entry("a", 250, named.name)))[0], withProfile);
    assert.deepEqual((await a("POST", { ...named, profile: {} }))[0], renamed);
    assert.deepEqual((await a("POST", { ...entry("a", 250, named.name), profile }))[0], withProfile);
    const [anon] = await a("POST", { ...entry("a", 0), report: null, profile });
    assert.ok(anon.anonymous);
    for (const key in profile) assert.ok(!(key in anon));
    assert.deepEqual((await a("POST", named))[0], renamed);
    await assert.rejects(a("POST", entry("d", 999)));
    const after = await a("DELETE", { year: 2023 });
    assert.equal(after.length, 2);
    assert.ok(after.every(row => row.rank === 1 && !row.mine));
    await b("DELETE", { year: 2023 });
    await c("DELETE", { year: 2023 });
    assert.deepEqual(await guest(), []);
    console.log("Firestore SDK checks passed for opt-in, profiles, anonymity, duplicates, ties, edits and withdrawal.");
  } finally {
    await Promise.all(apps.map(app => deleteApp(app)));
  }
}
