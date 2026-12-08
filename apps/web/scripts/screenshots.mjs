// Capture UI screenshots (light + dark) for the README and docs.
// Usage: make screenshots   (or: npm run screenshots)
// Needs a Chromium: npx playwright install chromium (or set CHROMIUM_PATH to an existing binary)
import { spawn } from "node:child_process";
import { chromium } from "playwright";

const outDir = process.argv[2] ?? "../../docs/images";
const url = "http://127.0.0.1:4173";

// Serve the built web app (run `npm run build` first; `make screenshots` does).
const server = spawn("npx", ["vite", "preview", "--host", "127.0.0.1", "--port", "4173", "--strictPort"], {
  stdio: "ignore",
});
try {
  for (let i = 0; i < 30; i++) {
    try { if ((await fetch(url)).ok) break; } catch { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 500));
  }
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
  for (const scheme of ["light", "dark"]) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 760 }, deviceScaleFactor: 2, colorScheme: scheme });
    await page.goto(url, { waitUntil: "networkidle" });
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${outDir}/ui-runs-${scheme}.png` });
    console.log(`wrote ${outDir}/ui-runs-${scheme}.png`);
    await page.close();
  }
  await browser.close();
} finally {
  server.kill();
}
