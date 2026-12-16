import { initializeApp } from "firebase/app";
import { initializeAuth, browserLocalPersistence } from "firebase/auth";
import { getFirestore, setLogLevel } from "firebase/firestore/lite";
import { accessBoard } from "./standings.js";

// Do not echo denied writes with their private fields to the browser console.
setLogLevel("silent");
let ready;
async function connect() {
  const response = await fetch("./config.json", { credentials: "omit" });
  if (!response.ok) throw new Error("Couldn’t load the public board configuration.");
  const config = await response.json();
  const app = initializeApp(config, "builder-wrapped");
  const auth = initializeAuth(app, { persistence: browserLocalPersistence });
  await auth.authStateReady();
  return { db: getFirestore(app), auth };
}

async function board(year, method = "GET", body) {
  let committed = false;
  try {
    const { db, auth } = await (ready ||= connect().catch(error => {
      ready = null;
      throw error;
    }));
    // No web creation or score updates. Existing web owners can still withdraw.
    if (method !== "GET" && method !== "DELETE") throw new Error("Use the local scanner to join.");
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

window.WrappedCloud = Object.freeze({ board });
