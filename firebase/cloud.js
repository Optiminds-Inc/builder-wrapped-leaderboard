import { publicBoard } from "./public.js";

if (location.protocol !== "file:" && !new URLSearchParams(location.search).has("demo")) {
  window.WrappedCloud = publicBoard(PUBLIC_FIREBASE_CONFIG, new Date().getUTCFullYear(),
    () => import("./owner.js"));
}
