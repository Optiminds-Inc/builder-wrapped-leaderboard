import { collection, deleteField, doc, getDoc, getDocs, Timestamp, writeBatch } from "firebase/firestore/lite";

function hex(bytes) {
  return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
}

function randomId(length) {
  return hex(crypto.getRandomValues(new Uint8Array(length)));
}

const profileFields = ["avatar", "x", "tiktok"];

function validProfileField(key, value) {
  if (typeof value !== "string") return false;
  if (key === "x") return /^[A-Za-z0-9_]{1,15}$/.test(value);
  if (key === "tiktok") return value.length >= 2 && value.length <= 24 && /^[A-Za-z0-9_]+(?:[.][A-Za-z0-9_]+)*$/.test(value);
  return key === "avatar" && value.length <= 16384 && value.length % 4 === 0 &&
    /^\/9j\/[A-Za-z0-9+/]*([Pfv/]\/Z|[DHLPTXbfjnrvz37/]\/2Q==|\/9k=)$/.test(value);
}

function publicProfile(row) {
  if (!row || row.anonymous) return {};
  return Object.fromEntries(profileFields.filter(key => validProfileField(key, row[key])).map(key => [key, row[key]]));
}

function profileForWrite(profile, old, anonymous) {
  if (anonymous) return {};
  if (profile === undefined) return publicProfile(old);
  if (!profile || typeof profile !== "object" || Array.isArray(profile) ||
      !Object.entries(profile).every(([key, value]) => validProfileField(key, value))) {
    throw new Error("Check your avatar and social handles.");
  }
  return publicProfile(profile);
}

async function profileHash(year, report) {
  // The UI already validated the file. Never send it or its original ID to Firestore.
  if (report.year !== year || report.format !== "bw-personal-v1" ||
      !/^[0-9a-f]{64}$/.test(report.participant) || !Number.isSafeInteger(report.tokens) ||
      report.tokens <= 0) throw new Error("Choose a personal scan for this year.");
  const input = new TextEncoder().encode("wrapped|" + year + "|" + report.participant);
  return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", input)));
}

export async function accessBoard(db, uid, year, method, body, onSaved = () => {}) {
  if (!Number.isInteger(year) || year < 2020 || year > new Date().getUTCFullYear()) {
    throw new Error("Choose a valid year.");
  }
  const base = doc(db, "wrappedYears", String(year));
  const owner = uid ? doc(base, "owners", uid) : null;
  let previous = owner && (await getDoc(owner)).data();
  let myId = previous?.id;
  if (method !== "GET") {
    if (!owner || body?.year !== year) throw new Error("Reload the board and try again.");
    const batch = writeBatch(db);
    if (method === "DELETE") {
      if (!previous) throw new Error("This browser has no entry for this year.");
      batch.delete(doc(base, "scores", previous.id));
      batch.delete(doc(base, "profiles", previous.profile));
      batch.delete(doc(base, "names", previous.nameKey));
      batch.delete(owner);
      myId = null;
    } else if (method === "POST") {
      const { report, visibility, consent, personal } = body;
      const anonymous = visibility === "anonymous";
      if (personal !== true || consent !== true || (!anonymous && visibility !== "named")) {
        throw new Error("Confirm your own usage before sharing.");
      }
      if (!previous && !report) throw new Error("Import a personal scan first.");
      const profile = report ? await profileHash(year, report) : previous.profile;
      if (previous && previous.profile !== profile) {
        throw new Error("This report belongs to a different scan profile.");
      }
      myId ||= randomId(16);
      const ref = doc(base, "scores", myId);
      const old = previous && (await getDoc(ref)).data();
      const name = anonymous ? (old?.anonymous ? old.name : "Anon-" + randomId(4).toUpperCase()) : body.name;
      if (!name || !/^[\p{L}\p{N}_. -]{1,32}$/u.test(name) || name.trim() !== name ||
          name === "." || name === ".." || /^__.*__$/.test(name) || (!anonymous && /^anon-/i.test(name))) {
        throw new Error("Choose a valid display name.");
      }
      const nameKey = name.toLowerCase();
      const publicFields = profileForWrite(body.profile, old, anonymous);
      if (report) {
        const through = Timestamp.fromDate(new Date(report.through + "T00:00:00Z"));
        if (old && through.seconds < old.through.seconds) throw new Error("Use a scan at least as recent as your last one.");
        batch.set(ref, { name, anonymous, tokens: report.tokens, through, ...publicFields });
      } else {
        // Do not overwrite a concurrently refreshed total during profile edits.
        const patch = { name, anonymous };
        if (anonymous || body.profile !== undefined) {
          for (const field of profileFields) patch[field] = publicFields[field] ?? deleteField();
        }
        batch.update(ref, patch);
      }
      if (!previous) batch.set(doc(base, "profiles", profile), { uid });
      if (nameKey !== previous?.nameKey) {
        if (previous) batch.delete(doc(base, "names", previous.nameKey));
        batch.set(doc(base, "names", nameKey), { uid });
        batch.set(owner, { id: myId, nameKey, profile });
      }
    } else {
      throw new Error("Unsupported action.");
    }
    await batch.commit();
    onSaved();
  }

  const snapshot = await getDocs(collection(base, "scores"));
  const rows = snapshot.docs.map(record => {
    const data = record.data();
    const { anonymous, name, tokens, through } = data;
    return { anonymous, name, tokens, through: through.toDate().toISOString().slice(0, 10),
      mine: record.id === myId, ...publicProfile(data) };
  });
  rows.sort((a, b) => b.tokens - a.tokens || a.name.localeCompare(b.name, "en"));
  rows.forEach((row, index) => {
    row.rank = index && rows[index - 1].tokens === row.tokens ? rows[index - 1].rank : index + 1;
  });
  return rows;
}
