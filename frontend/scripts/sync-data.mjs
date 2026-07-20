// Copies generated JSON from repo-root /data into frontend/public/data so the
// static site can fetch it in dev and in the Vite build output.
import { cp, mkdir, access } from "node:fs/promises";
import { constants } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const src = resolve(__dirname, "../../data");
const dest = resolve(__dirname, "../public/data");

async function main() {
  try {
    await access(src, constants.F_OK);
  } catch {
    console.warn("[sync-data] No data/ folder yet. Run the jobs pipeline first.");
    await mkdir(dest, { recursive: true });
    return;
  }
  await mkdir(dest, { recursive: true });
  await cp(src, dest, { recursive: true });
  console.log("[sync-data] Copied data/ -> public/data/");
}

main().catch((e) => {
  console.error(e);
  process.exit(0); // never fail the build on missing data
});

