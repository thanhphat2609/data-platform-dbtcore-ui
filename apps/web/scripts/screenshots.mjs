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
import { misalignedRows } from "./alignment.mjs";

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
    { name: "run-detail", path: `/runs/${shown.id}`, ready: ".step__time" },
    { name: "jobs", path: "/jobs", ready: "table" },
    // The lineage of the shown run's environment, with one model selected (prefers one with a failing test).
    { name: "lineage", path: `/lineage?env=${shown.environment_id}`, ready: ".dag__node", lineage: true },
    { name: "projects", path: "/projects", ready: "h2" },
    { name: "connections", path: "/connections", ready: "text=encrypted" },
    // The new-connection form for SQL Server: the fields change with the database and the sign-in method.
    { name: "connection-form", path: "/connections", ready: "text=encrypted", connectionForm: "Microsoft SQL Server" },
    { name: "settings", path: "/settings", ready: "text=API tokens" },
    // The command palette (Ctrl+K), searching for jobs to run.
    { name: "palette", path: "/", ready: "table", palette: "run" },
  ];
  const email = process.env.DBTUI_UI_EMAIL;
  const password = process.env.DBTUI_UI_PASSWORD;
  if (email && password) {
    pages.push(
      { name: "users", path: "/users", ready: "table" },
      { name: "audit", path: "/audit", ready: "table" },
      // The Studio needs a person: a model of the signed-in user's branch, previewed.
      { name: "studio", path: "/studio", ready: ".studio, .studio-open", studio: true },
      // Its terminal: the opened model built with dbt in the user's schema.
      { name: "studio-terminal", path: "/studio", ready: ".studio, .studio-open", studio: true, terminal: true },
    );
  }
  const misaligned = [];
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
      if (p.studio) await showStudio(page, shown);
      if (p.terminal) await showTerminal(page);
      if (p.connectionForm) {
        await page.getByRole("button", { name: "New connection" }).first().click();
        await page.getByLabel("Database type").selectOption({ label: p.connectionForm });
        await page.getByLabel("Sign in with").selectOption("ActiveDirectoryServicePrincipal");
        await page.getByRole("form", { name: "New connection" }).scrollIntoViewIfNeeded();
      }
      if (p.palette) {
        await page.keyboard.press("Control+k");
        await page.getByRole("dialog").getByRole("combobox").fill(p.palette);
      }
      if (p.lineage) {
        const failing = page.locator(".dag__node", { hasText: "failing" });
        await ((await failing.count()) ? failing : page.locator(".dag__node")).first().click();
        await page.locator(".node-panel").waitFor({ timeout: 15000 });
      }
      await page.waitForTimeout(400);
      for (const row of await misalignedRows(page)) misaligned.push({ page: p.name, ...row });
      const file = `${outDir}/ui-${p.name}-${scheme}.png`;
      await page.screenshot({ path: file });
      console.log(`wrote ${file}`);
    }
    await context.close();
  }
  await browser.close();
  if (misaligned.length) {
    console.error("Form boxes not on one line:", JSON.stringify(misaligned, null, 1));
    process.exitCode = 1;
  }
} finally {
  server.kill();
}

/** Build the opened model from the Studio terminal and wait for dbt to finish. */
async function showTerminal(page) {
  await page.getByRole("button", { name: "Build", exact: true }).click();
  await page.locator(".terminal__status .badge--running").waitFor({ timeout: 15000 });
  await page.locator(".terminal__status .badge--running").waitFor({ state: "detached", timeout: 180000 });
}

/** Open the signed-in user's Studio branch (created once, from the shown run's branch) and preview a model. */
async function showStudio(page, run) {
  if (await page.locator(".studio-open").isVisible()) {
    await page.getByLabel("Branch name").fill(process.env.DBTUI_STUDIO_BRANCH ?? "dev/screenshots");
    await page.getByLabel("Start from", { exact: true }).selectOption(run.git_branch);
    const option = page.getByLabel("Connection from environment").locator("option", { hasText: run.environment_name });
    await page.getByLabel("Connection from environment").selectOption(await option.first().getAttribute("value"));
    await page.getByRole("button", { name: "Create branch" }).click();
  }
  await page.getByRole("tree", { name: "Files" }).waitFor({ timeout: 60000 });
  // The first SQL model under models/, which is open already (its folders open on the way).
  const models = page.locator('.tree__row:has(.tree__name:text-is("models")) + ul');
  for (let i = 0; i < 4 && !(await page.locator(".tree__row", { hasText: /\.sql$/ }).count()); i++)
    await models.locator('[role="treeitem"][aria-expanded="false"] > .tree__row').first().click();
  await page
    .locator(".tree__row", { hasText: /\.sql$/ })
    .first()
    .click();
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  await page.locator(".studio-output__table, .studio-output__errors").first().waitFor({ timeout: 120000 });
}
