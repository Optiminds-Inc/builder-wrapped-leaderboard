import { createHash } from "node:crypto";
import { build } from "esbuild";
import { mkdir, readFile, writeFile, copyFile } from "node:fs/promises";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "../leaderboard/web");
const out = join(here, "dist");
if (!process.argv[2]) throw new Error("Pass the path to your public Firebase Web SDK configuration JSON.");
const web = JSON.parse(await readFile(resolve(process.argv[2]), "utf8"));
const config = {};
for (const field of ["apiKey", "projectId", "appId", "authDomain"]) {
  if (typeof web[field] !== "string" || !web[field]) throw new Error("Missing web configuration field " + field);
  config[field] = web[field];
}
await mkdir(out, { recursive: true });
const common = {
  bundle: true, target: "es2020", minify: true, legalComments: "inline",
  define: { PUBLIC_FIREBASE_CONFIG: JSON.stringify(config) }
};
await build({
  ...common, entryPoints: [join(here, "cloud.js")], format: "iife",
  external: ["./owner.js"], outfile: join(out, "cloud.js")
});
await build({
  ...common, entryPoints: [join(here, "owner.js")], format: "esm", outfile: join(out, "owner.js")
});
const template = await readFile(join(root, "index.html"), "utf8");
const script = '<script src="./card.js" defer></script>';
if (!template.includes(script) || !template.includes('<html lang="en">')) throw new Error("Check hosted markup.");
let html = template.replace('<html lang="en">', '<html lang="en" data-hosted>')
  .replace(script, '<script src="./cloud.js" defer></script>\n  ' + script);
for (const name of ["usage.js", "app.js", "style.css", "card.js"]) {
  await copyFile(join(root, name), join(out, name));
  const tag = createHash("sha256").update(await readFile(join(out, name))).digest("hex").slice(0, 12);
  html = html.replace(`"./${name}"`, `"./${name}?v=${tag}"`);
}
await writeFile(join(out, "index.html"), html);
await writeFile(join(out, "config.json"), JSON.stringify(config) + "\n");
