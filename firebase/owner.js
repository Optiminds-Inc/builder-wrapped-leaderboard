import { initializeApp } from "firebase/app";
import { initializeAuth, browserLocalPersistence } from "firebase/auth";
import { doc, getDoc, getFirestore, setLogLevel } from "firebase/firestore/lite";
import { accessBoard } from "./standings.js";

// Do not echo denied writes with their private fields to the browser console.
setLogLevel("silent");
let ready;
async function connect() {
  const app = initializeApp(PUBLIC_FIREBASE_CONFIG, "builder-wrapped");
  const auth = initializeAuth(app, { persistence: browserLocalPersistence });
  await auth.authStateReady();
  return { db: getFirestore(app), auth };
}

export async function owner(year, method = "GET", body) {
  let committed = false;
  try {
    const { db, auth } = await (ready ||= connect().catch(error => {
      ready = null;
      throw error;
    }));
    if (method === "GET") {
      if (!auth.currentUser) return;
      const ref = doc(db, "wrappedYears", String(year), "owners", auth.currentUser.uid);
      return (await getDoc(ref)).data()?.id;
    }
    if (method !== "DELETE") throw new Error("Use the local scanner to join.");
    return await accessBoard(db, auth.currentUser?.uid, year, method, body, () => { committed = true; });
  } catch (error) {
    if (committed) throw new Error("Your change was saved. Reload to see the updated board.");
    if (error.code === "permission-denied") {
      throw new Error("Couldn’t access this entry. Reload in the browser you used to join.");
    }
    if (error.name === "FirebaseError") {
      throw new Error("The leaderboard is temporarily unavailable. Check your connection and try again.");
    }
    throw error;
  }
}
