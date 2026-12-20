// TEST-05: automatischer Klicktest im echten Desktopfenster (Tauri/WebView2), nicht im Browser.
// Aufruf: node e2e/desktop.cjs "<Pfad zu komba-factory.exe>" <Ausgabeordner>
// WebView2 öffnet dafür nur für diesen Lauf einen lokalen Debug-Port (Umgebungsvariable, kein Programmcode).
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const exe = process.argv[2];
const out = process.argv[3] || path.join(__dirname, "desktop-out");
const PORT = 9339;
const state = path.join(process.env.LOCALAPPDATA, "cad-workbench", "recent.json");
const log = [];
const note = (s) => { log.push(s); console.log(s); };
const assert = (c, m) => { if (!c) throw new Error(m); };

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const recentBackup = fs.existsSync(state) ? fs.readFileSync(state) : null;   // Nutzerliste „Zuletzt geöffnet“ bleibt unverändert
  const proj = path.join(os.tmpdir(), `kf-desktoptest-${Date.now()}`);
  const t0 = Date.now();
  const app = spawn(exe, [], { env: { ...process.env, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-port=${PORT}` }, stdio: "ignore" });
  let browser;
  try {
    for (let i = 0; i < 60 && !browser; i++) {
      try { browser = await chromium.connectOverCDP(`http://127.0.0.1:${PORT}`); } catch { await new Promise((r) => setTimeout(r, 500)); }
    }
    assert(browser, "Desktopfenster nicht erreichbar");
    let page;
    for (let i = 0; i < 60 && !page; i++) {
      page = browser.contexts().flatMap((c) => c.pages()).find((p) => /^http:\/\/127\.0\.0\.1:\d+\//.test(p.url()));
      if (!page) await new Promise((r) => setTimeout(r, 500));
    }
    assert(page, "Dienstseite im Fenster nicht geladen");
    await page.waitForSelector("[data-testid=start], [data-testid=viewer]", { timeout: 60000 });
    note(`Fenster mit Startseite nach ${((Date.now() - t0) / 1000).toFixed(1)} s · ${page.url().replace(/\?.*/, "")}`);
    await page.screenshot({ path: path.join(out, "desktop-start.png") });
    // Neues Projekt aus Vorlage per Klick
    await page.click("[data-testid=start-plate]");
    await page.fill("[data-testid=project-path]", proj);
    await page.click("[data-testid=project-ok]");
    await page.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 60000 });
    assert(fs.existsSync(path.join(proj, "model.json")), "model.json fehlt");
    note(`Projekt per Klick angelegt: ${proj}`);
    // Parameter per Klick und Tastatur ändern → neues Volumen, Undo
    const vol = () => page.evaluate(async () => { const b = await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()); return Object.values(b.data.parts)[0].metrics.volume; });
    const rev = () => page.evaluate(async () => (await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json())).revision);
    const v0 = await vol(), r0 = await rev();
    const field = page.locator("[data-testid^=param-input-]").first();
    const pname = await field.getAttribute("data-testid");
    const old = await field.inputValue();
    await field.fill(String(Number(String(old).replace(",", ".")) + 10)); await field.press("Enter");
    await page.waitForFunction((r) => fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((x) => x.json()).then((s) => s.revision !== r), r0, { timeout: 60000, polling: 300 });
    const v1 = await vol();
    assert(v1 !== v0, "Volumen unverändert");
    note(`Parameter ${pname.replace("param-input-", "")} ${old} → ${Number(String(old).replace(",", ".")) + 10}: Volumen ${v0.toFixed(1)} → ${v1.toFixed(1)} mm³`);
    const r1 = await rev();
    await page.click("[data-testid=undo]");
    await page.waitForFunction((r) => fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((x) => x.json()).then((s) => s.revision !== r), r1, { timeout: 60000, polling: 300 });
    const v2 = await vol();
    assert(Math.abs(v2 - v0) < 1e-6, `Undo: ${v2} statt ${v0}`);
    note(`Rückgängig per Klick: Volumen wieder ${v2.toFixed(1)} mm³`);
    await page.screenshot({ path: path.join(out, "desktop-werkstueck.png") });
    // Druckreiter öffnen und Schnellprüfung sehen
    const tab = page.locator("[data-testid=tab-print]");
    if (await tab.count()) { await tab.click(); await page.waitForTimeout(800); note("Reiter Drucken per Klick geöffnet"); }
  } finally {
    if (browser) await browser.close().catch(() => undefined);
    const t1 = Date.now();
    try { execFileSync("taskkill", ["/PID", String(app.pid), "/T", "/F"], { stdio: "ignore" }); } catch {}
    await new Promise((r) => setTimeout(r, 3000));
    const rest = execFileSync("powershell", ["-NoProfile", "-Command", "@(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like ($env:KF_DIR + '*') }).Count"], { encoding: "utf8", env: { ...process.env, KF_DIR: path.dirname(exe) } }).trim();
    note(`Fenster beendet, Restprozesse: ${rest || 0} (${((Date.now() - t1) / 1000).toFixed(1)} s)`);
    if (recentBackup) fs.writeFileSync(state, recentBackup);
    fs.rmSync(proj, { recursive: true, force: true });
    fs.writeFileSync(path.join(out, "desktop-test.txt"), log.join("\n") + "\n", "utf8");
  }
})().catch((e) => { note("FEHLER " + e.message); fs.writeFileSync(path.join(out, "desktop-test.txt"), log.join("\n") + "\n", "utf8"); process.exit(1); });
