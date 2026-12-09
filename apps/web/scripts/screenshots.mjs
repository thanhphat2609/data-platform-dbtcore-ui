// Capture UI screenshots (light + dark) of every page for the README and docs.
// Usage: make screenshots   (or: npm run screenshots)
//
// Needs:
// - the API running on :8000 (or DBTUI_API_URL) with some data: a connection, a project with
//   environments, a few jobs and runs, and an API token. See docs/getting-started/codespaces.md for sample data.
// - an API token: DBTUI_API_TOKEN, else the first of DBTUI_API_TOKENS (set in Codespaces), to find a run to show.
// - an admin to sign in as: DBTUI_UI_EMAIL and DBTUI_UI_PASSWORD (environment, never arguments).
//   Without them the browser uses the API token instead (no user menu, no sign-in page).
// - a Chromium: npx playwright install chromium (or set CHROMIUM_PATH to an existing binary).
import { spawn } from "node:child_process";
import { chromium } from "playwright";

const outDir = process.argv[2] ?? "../../docs/images";
const url = "http://127.0.0.1:4173";
const token = process.env.DBTUI_API_TOKEN ?? (process.env.DBTUI_API_TOKENS ?? "").split(",")[0].trim();
if (!token) {
  console.error("Set DBTUI_API_TOKEN (or DBTUI_API_TOKENS) to an API token.");
  process.exit(1);
}

async function api(path) {
  const res = await fetch(`${url}/api/v1${path}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) throw new Error(`GET ${path}: ${res.status}`);
  return res.json();
}

// Serve the built web app (run `npm run build` first; `make screenshots` does).
const server = spawn("npx", ["vite", "preview", "--host", "127.0.0.1", "--port", "4173", "--strictPort"], {
  stdio: "ignore",
});
try {
  for (let i = 0; i < 30; i++) {
    try {
      if ((await fetch(url)).ok) break;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  const runs = await api("/runs?limit=50");
  // Prefer a successful pull request run of a multi-step job: it shows the most of the run view.
  const shown =
    runs.find((r) => r.status === "success" && r.pull_request && r.steps.length > 1) ??
    runs.find((r) => r.status === "success" && r.steps.length > 1) ??
    runs.find((r) => r.status === "success") ??
    runs[0];
  if (!shown) throw new Error("No runs yet: start one so the screenshots show real data.");

  const pages = [
    { name: "runs", path: "/", ready: "table" },
    { name: "run-detail", path: `/runs/${shown.id}`, ready: "text=Finished:" },
    { name: "jobs", path: "/jobs", ready: "table" },
    // The lineage of the shown run's environment, with one model selected (prefers one with a failing test).
    { name: "lineage", path: `/lineage?env=${shown.environment_id}`, ready: ".dag__node", lineage: true },
    { name: "projects", path: "/projects", ready: "h2" },
    { name: "connections", path: "/connections", ready: "text=encrypted" },
    { name: "settings", path: "/settings", ready: "text=API tokens" },
  ];
  const email = process.env.DBTUI_UI_EMAIL;
  const password = process.env.DBTUI_UI_PASSWORD;
  if (email && password) {
    pages.push({ name: "users", path: "/users", ready: "table" }, { name: "audit", path: "/audit", ready: "table" });
  }
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
  for (const scheme of ["light", "dark"]) {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 860 },
      deviceScaleFactor: 2,
      colorScheme: scheme,
    });
    const page = await context.newPage();
    if (email && password) {
      await page.goto(url + "/", { waitUntil: "networkidle" });
      await page.getByRole("heading", { name: "Sign in" }).waitFor({ timeout: 15000 });
      await page.screenshot({ path: `${outDir}/ui-signin-${scheme}.png` });
      console.log(`wrote ${outDir}/ui-signin-${scheme}.png`);
      const res = await context.request.post(`${url}/api/v1/auth/login`, { data: { email, password } });
      if (!res.ok()) throw new Error(`sign-in as ${email}: ${res.status()}`);
    } else {
      await context.addInitScript((t) => localStorage.setItem("dbtui.apiToken", t), token);
    }
    for (const p of pages) {
      await page.goto(url + p.path, { waitUntil: "networkidle" });
      await page.locator(p.ready).first().waitFor({ timeout: 15000 });
      if (p.lineage) {
        const failing = page.locator(".dag__node", { hasText: "failing" });
        await ((await failing.count()) ? failing : page.locator(".dag__node")).first().click();
        await page.locator(".node-panel").waitFor({ timeout: 15000 });
      }
      await page.waitForTimeout(400);
      const file = `${outDir}/ui-${p.name}-${scheme}.png`;
      await page.screenshot({ path: file });
      console.log(`wrote ${file}`);
    }
    await context.close();
  }
  await browser.close();
} finally {
  server.kill();
}
