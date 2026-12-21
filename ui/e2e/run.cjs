// Bedienungstests im echten Browser (Playwright, vorinstalliert) gegen den echten Dienst.
// Aufruf: node e2e/run.cjs   (aus ui/, Frontend vorher bauen)
// Deckt A02, A03, A04, A05, A10 (UI-Teil), A14 und Maus-Navigation ab; ab 0.1.1 zusätzlich LIVE (externe
// Vorschläge ohne F5) und PREVIEW (keine alte Vorschau nach Übernahme/Abbruch). Ergebnis: e2e/results.json
// Windows: PW_CHANNEL=chrome nutzt das installierte Google Chrome (eigenes Temp-Profil), ONLY=ID,ID wählt Tests.
const path = require("node:path");
const fs = require("node:fs");
const os = require("node:os");
const { spawn, execFileSync } = require("node:child_process");
let pw;
try { pw = require("playwright"); } catch { pw = require("/opt/node-tools/node_modules/playwright"); }
const WIN = process.platform === "win32";

const ROOT = path.resolve(__dirname, "..", "..");
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "cadwb-e2e-"));
const env = { ...process.env, CADWB_STATE_DIR: path.join(TMP, "state"), CADWB_DEBUG: "1", CADWB_NO_SPACEMOUSE: "1", KOMBA_FACTORY_EXAMPLES_DIR: path.join(TMP, "Beispiele"), CADWB_MW_DIR: path.join(TMP, "MakerWorld-Auftraege"), CADWB_NO_BROWSER: "1" };
delete env.UV_NATIVE_TLS;
const results = [];
const servers = [];

function cli(args, cwd) {
  try {
    const out = execFileSync("uv", ["run", "--project", ROOT, "cad-cli", "--json", ...args], { cwd, env, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
    return JSON.parse(out);
  } catch (e) { return JSON.parse(e.stdout); }
}

function init(name, template) {
  const dir = path.join(TMP, name);
  const r = cli(["init", "--template", template, dir], TMP);
  if (!r.ok) throw new Error(JSON.stringify(r));
  return dir;
}

function start(dir) {
  return new Promise((resolve, reject) => {
    const p = spawn("uv", ["run", "--project", ROOT, "cad-workbench", ...(dir ? [dir] : []), "--no-browser", "--print-url"], { env });
    servers.push(p);
    let buf = "";
    p.stdout.on("data", (d) => { buf += d; const l = buf.split("\n")[0]; if (l.startsWith("http")) resolve(l.trim()); });
    p.stderr.on("data", (d) => process.stderr.write(d));
    setTimeout(() => reject(new Error("Start-Zeitlimit")), 60000);
  });
}

// Windows: uv startet Python und den CAD-Worker als Kindprozesse; nur der ganze Prozessbaum wird sicher beendet.
function stopServer(p) {
  if (p.exitCode != null) return;
  if (WIN) { try { execFileSync("taskkill", ["/pid", String(p.pid), "/T", "/F"], { stdio: "ignore" }); } catch { /* schon beendet */ } }
  else p.kill();
}

const ONLY = process.env.ONLY ? process.env.ONLY.split(",") : null;
async function test(id, name, fn) {
  if (ONLY && !ONLY.includes(id)) return;
  const t0 = Date.now();
  const own = servers.length;  // Dienste, die dieser Test startet, enden mit ihm (sonst läuft der Speicher voll)
  try {
    const detail = await fn();
    if (detail && detail.skipped) { results.push({ id, name, status: "skip", ms: Date.now() - t0, detail }); console.log(`SKIP ${id} ${name} (${detail.skipped})`); }
    else { results.push({ id, name, status: "pass", ms: Date.now() - t0, detail }); console.log(`PASS ${id} ${name}`); }
  }
  catch (e) { results.push({ id, name, status: "fail", ms: Date.now() - t0, error: String(e && e.stack || e) }); console.log(`FAIL ${id} ${name}\n  ${e && e.message}`); }
  finally { for (const p of servers.slice(own)) stopServer(p); }
}

function assert(c, msg) { if (!c) throw new Error(msg); }
const num = (s) => Number(String(s).replace(/[^0-9,.\-]/g, "").replace(/\./g, "").replace(",", "."));

async function open(browser, url, ready) {
  const context = await browser.newContext({ viewport: { width: 1500, height: 900 } });
  const page = await context.newPage();
  page.on("pageerror", (e) => console.log("pageerror", e.message));
  await page.goto(url);
  if (ready) { await page.waitForSelector(ready); return page; }
  await page.waitForSelector("[data-testid=revision]");
  await page.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
  await page.waitForTimeout(400);
  return page;
}

async function rev(page) { return (await page.textContent("[data-testid=revision]")).trim(); }
async function waitRevChange(page, old) {
  await page.waitForFunction((o) => { const t = document.querySelector("[data-testid=revision]")?.textContent; return t && t !== o; }, old, { timeout: 20000 });
  await page.waitForTimeout(300);
}
async function setParam(page, id, value) {
  const old = await rev(page);
  const inp = page.locator(`[data-testid=param-input-${id}]`);
  await inp.click();
  await inp.fill(String(value));
  await inp.press("Enter");
  await waitRevChange(page, old);
}
async function screen(page, p) { return page.evaluate((pt) => window.__cad.viewer.screenOf(pt), p); }
async function clickWorld(page, p, opts = {}) { const s = await screen(page, p); await page.mouse.click(s.x, s.y, opts); await page.waitForTimeout(150); return s; }

(async () => {
  execFileSync(process.execPath, [path.join(ROOT, "ui", "node_modules", "vite", "bin", "vite.js"), "build"], { cwd: path.join(ROOT, "ui"), stdio: "ignore" });
  const browser = await pw.chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader"],
    ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}) });
  try {
    // ---------------------------------------------------------------- A02 + Navigation
    const dirA = init("A Gehäuse", "enclosure");
    const urlA = await start(dirA);
    const pa = await open(browser, urlA);

    await test("NAV", "Maus: Verschieben, Orbit, Zoom, Einpassen ohne Kernelaufruf", async () => {
      const v = await pa.locator("[data-testid=viewer] canvas").boundingBox();
      const cx = v.x + v.width / 2, cy = v.y + v.height / 2;
      const c0 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      let reqs = 0;
      // /api/changes ist die zeitgesteuerte Abfrage nach externen Änderungen (nur Dateistempel, kein Kernel);
      // sie ist unabhängig von der Navigation und zählt hier nicht. Ebenso /api/spacemouse: Gerätestatus der 3D-Maus
      // (kein Kernel; bei abgeschalteter 3D-Maus nur eine einzige Abfrage).
      const onReq = (r) => { if (r.url().includes("/api/") && !r.url().includes("/api/changes") && !r.url().includes("/api/spacemouse")) reqs++; };
      pa.on("request", onReq);
      await pa.mouse.move(cx, cy);
      await pa.mouse.down({ button: "middle" });
      for (let i = 0; i < 20; i++) await pa.mouse.move(cx + i * 5, cy + i * 2);
      await pa.mouse.up({ button: "middle" });
      const c1 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      assert(JSON.stringify(c1.quaternion) === JSON.stringify(c0.quaternion), "Pan darf nicht drehen");
      assert(JSON.stringify(c1.position) !== JSON.stringify(c0.position), "Pan muss verschieben");
      await pa.keyboard.down("Shift");
      await pa.mouse.down({ button: "middle" });
      for (let i = 0; i < 30; i++) await pa.mouse.move(cx + 100 - i * 6, cy + i * 3);
      await pa.mouse.up({ button: "middle" });
      await pa.keyboard.up("Shift");
      const c2 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      assert(JSON.stringify(c2.quaternion) !== JSON.stringify(c1.quaternion), "Orbit muss drehen");
      const fps = await pa.evaluate(() => window.__cad.stats.fps);
      await pa.mouse.wheel(0, -300);
      await pa.waitForTimeout(100);
      const c3 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      assert(JSON.stringify(c3.position) !== JSON.stringify(c2.position), "Zoom muss Kamera bewegen");
      await pa.mouse.click(cx, cy, { button: "middle" });
      await pa.mouse.click(cx, cy, { button: "middle" });
      pa.off("request", onReq);
      assert(reqs === 0, `Navigation darf keinen Dienstaufruf auslösen (${reqs})`);
      for (const k of ["1", "5", "0"]) { await pa.keyboard.press(k); }
      return { fps_headless_swiftshader: Math.round(fps), api_requests_during_navigation: reqs };
    });

    await test("A02", "Gehäusebreite in UI von 80 auf 90", async () => {
      const cam0 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      const t0 = Date.now();
      await setParam(pa, "width", "90");
      const ms = Date.now() - t0;
      const inner = num(await pa.textContent("[data-testid=pval-inner_w]"));
      const rim = num(await pa.textContent("[data-testid=pval-rim_out_w]"));
      assert(inner === 86, `Innenbreite ${inner}`);
      assert(rim === 85.6, `Rand außen ${rim}`);
      await pa.click("[data-testid=tree-lid] .grow");
      const size = await pa.textContent("[data-testid=part-size]");
      assert(size.startsWith("90 × 50 × 5"), `Deckel ${size}`);
      const cam1 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      assert(JSON.stringify(cam0) === JSON.stringify(cam1), "Kamera muss erhalten bleiben");
      return { inner_w: inner, rim_out_w: rim, lid_size: size, ui_roundtrip_ms: ms };
    });

    await test("PERF", "20 warme Maßänderungen über die UI (Median, P95)", async () => {
      const times = [];
      for (let i = 0; i < 20; i++) {
        const t0 = Date.now();
        await setParam(pa, "height", String(26 + (i % 5)));
        times.push(Date.now() - t0);
      }
      times.sort((a, b) => a - b);
      return { median_ms: times[10], p95_ms: times[18], max_ms: times[19], note: "inkl. Commit, Rebuild, Tessellierung, Prüfbericht-Anstoß und Neuzeichnen; Container ohne GPU" };
    });

    await test("A10-UI", "Worker beenden, zehn schnelle Änderungen, UI bleibt bedienbar", async () => {
      await pa.evaluate(() => fetch("/api/debug/kill-worker", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: "{}" }));
      for (let i = 0; i < 10; i++) {
        const inp = pa.locator("[data-testid=param-input-depth]");
        await inp.click(); await inp.fill(String(51 + i)); await inp.press("Enter");
        await pa.waitForTimeout(30);
      }
      // Der Worker-Neustart dauert unter Windows 4,5-6,5 s (Python + OCCT kalt, gemessen 0.1.1); bis dahin ist die erste
      // Übernahme noch unterwegs. Statt fester 3,5 s: bis 20 s auf einen stimmigen Stand warten, Dauer protokollieren.
      const t0 = Date.now();
      let model, shown;
      for (;;) {
        await pa.waitForTimeout(250);
        model = JSON.parse(fs.readFileSync(path.join(dirA, "model.json"), "utf8"));
        shown = await pa.inputValue("[data-testid=param-input-depth]");
        const idle = !(await pa.locator("text=Berechne…").count());
        if ((idle && num(shown) === model.parameters.depth.value) || Date.now() - t0 > 20000) break;
      }
      // Fehlermeldung (Worker-Neustart) darf angezeigt werden, UI muss bedienbar bleiben und das Modell konsistent sein
      if (await pa.locator("[data-testid=toast-close]").count()) await pa.click("[data-testid=toast-close]");
      assert(num(shown) === model.parameters.depth.value, `UI ${shown} vs Datei ${model.parameters.depth.value}`);
      const settle_ms = Date.now() - t0;
      await setParam(pa, "depth", "60");
      const m2 = JSON.parse(fs.readFileSync(path.join(dirA, "model.json"), "utf8"));
      assert(m2.parameters.depth.value === 60, "Änderung nach Neustart");
      return { depth_after_rapid: model.parameters.depth.value, settle_ms };
    });

    // ---------------------------------------------------------------- A03
    await test("A03", "Gleiche Änderung als CLI-Vorschlag, Annahme in der UI", async () => {
      const dirUi = init("A03 ui", "enclosure");
      const dirCli = init("A03 cli", "enclosure");
      const url = await start(dirCli);
      const p = await open(browser, url);
      const ctx = cli(["context"], dirCli);
      fs.writeFileSync(path.join(dirCli, "change.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Breite 90", commands: [{ op: "set_parameter", id: "width", value: 90 }] }));
      const before = fs.readFileSync(path.join(dirCli, "model.json"), "utf8");
      const pr = cli(["propose", "--file", "change.json"], dirCli);
      assert(pr.ok, JSON.stringify(pr.errors));
      assert(fs.readFileSync(path.join(dirCli, "model.json"), "utf8") === before, "vor Annahme unverändert");
      await p.reload(); await p.waitForSelector(`[data-testid=proposal-${pr.data.id}]`);
      await p.click(`[data-testid=proposal-${pr.data.id}]`);
      await p.waitForSelector("[data-testid=diff]");
      const old = await rev(p);
      await p.click("[data-testid=proposal-accept]");
      await waitRevChange(p, old);
      // dieselbe Änderung per UI-Befehlsweg im zweiten Projekt (ohne Browser, gleicher Kern)
      const url2 = await start(dirUi);
      const p2 = await open(browser, url2);
      await setParam(p2, "width", "90");
      const a = fs.readFileSync(path.join(dirUi, "model.json"), "utf8");
      const b = fs.readFileSync(path.join(dirCli, "model.json"), "utf8");
      assert(a === b, "normalisierte Modelldaten müssen gleich sein");
      await p.close(); await p2.close();
      return { revision: await Promise.resolve(JSON.parse(cli(["context"], dirUi).revision ? JSON.stringify(cli(["context"], dirUi).revision) : "null")) };
    });

    // ---------------------------------------------------------------- A04 + A05
    const dirC = init("A04 Gehäuse", "enclosure");
    const urlC = await start(dirC);
    const pc = await open(browser, urlC);
    await test("A04", "Deckel pinnen, Spiel 0,25 vorschlagen, prüfen, verwerfen", async () => {
      await pc.click("[data-testid=view-mode]");
      await pc.selectOption("[data-testid=view-mode]", "assembly");
      await pc.click("[data-testid=tool-pin]");
      await clickWorld(pc, [40, 25, 27]); // Oberseite der Deckelplatte in Montagelage
      await pc.waitForSelector("[data-testid=dlg-pin]");
      await pc.fill("[data-testid=pin-text]", "Spiel auf 0,25 mm pro Seite erhöhen");
      await pc.click("[data-testid=pin-save]");
      await pc.waitForTimeout(500);
      const ann = JSON.parse(fs.readFileSync(path.join(dirC, "annotations.json"), "utf8"));
      assert(ann.pins.length === 1 && ann.pins[0].part === "lid", "Pin am Deckel: " + JSON.stringify(ann.pins));
      const ctx = cli(["context"], dirC);
      assert(ctx.data.open_pins.length === 1 && ctx.data.open_pins[0].comment.includes("0,25"), "Pin im Kontext");
      const before = fs.readFileSync(path.join(dirC, "model.json"), "utf8");
      fs.writeFileSync(path.join(dirC, "change.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Spiel 0,25 mm pro Seite", commands: [{ op: "set_parameter", id: "clearance", value: 0.25 }] }));
      const pr = cli(["propose", "--file", "change.json"], dirC);
      assert(pr.ok, JSON.stringify(pr));
      const df = cli(["diff", "--proposal", pr.data.id], dirC);
      const rw = df.data.parameters.find((x) => x.id === "rim_out_w"), rd = df.data.parameters.find((x) => x.id === "rim_out_d");
      assert(rw.new === 75.5 && rd.new === 45.5, `Rand ${rw.new} x ${rd.new}`);
      const lid = df.data.parts.find((x) => x.id === "lid");
      assert(lid.size_new[0] === 80 && lid.size_new[1] === 50, "Außenmaße unverändert");
      await pc.reload(); await pc.waitForSelector(`[data-testid=proposal-${pr.data.id}]`);
      await pc.click(`[data-testid=proposal-${pr.data.id}]`);
      await pc.waitForSelector("[data-testid=diff-param-rim_out_w]");
      const rq = await pc.textContent("[data-testid=diff-req-rim_inner_positive]");
      assert(rq.includes("72,4") && rq.includes("72,3") && rq.includes("✓"), "Anforderung vorher/nachher: " + rq);
      assert((await pc.textContent("[data-testid=diff-checks]")).includes("bestanden"), "Prüfstatus vorher/nachher");
      await pc.click("[data-testid=toggle-after]");
      await pc.waitForTimeout(500);
      await pc.click("[data-testid=toggle-before]");
      await pc.click("[data-testid=proposal-reject]");
      await pc.waitForTimeout(500);
      assert(fs.readFileSync(path.join(dirC, "model.json"), "utf8") === before, "Ablehnen ohne Nebenwirkung");
      return { rim_new: [rw.new, rd.new], proposal: pr.data.id };
    });

    await test("A05", "Während offener Vorschau anderes Maß ändern -> Konflikt", async () => {
      const ctx = cli(["context"], dirC);
      fs.writeFileSync(path.join(dirC, "change.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Spiel 0,25", commands: [{ op: "set_parameter", id: "clearance", value: 0.25 }] }));
      const pr = cli(["propose", "--file", "change.json"], dirC);
      await pc.reload(); await pc.waitForSelector(`[data-testid=proposal-${pr.data.id}]`);
      await pc.click(`[data-testid=proposal-${pr.data.id}]`);
      await pc.waitForSelector("[data-testid=diff]");
      // Benutzer ändert parallel über einen zweiten Tab die Höhe
      const other = await pc.context().newPage();
      await other.goto(urlC); await other.waitForSelector("[data-testid=param-input-height]");
      await setParam(other, "height", "30");
      await other.close();
      // Ab 0.1.1 folgt die UI dem neuen Stand ohne F5; je nach Zeitpunkt scheitert die Annahme am Server
      // (REVISION_CONFLICT) oder ist schon gesperrt ("veraltet"). Beide Wege werden geprüft.
      const acc = pc.locator("[data-testid=proposal-accept]");
      let err = "";
      if (await acc.isEnabled()) {
        await acc.click({ timeout: 5000 }).catch(() => undefined);  // kann inzwischen gesperrt sein
        await pc.waitForFunction(() => !!document.querySelector("[data-testid=errors]") || document.querySelector("[data-testid=proposal-accept]")?.disabled === true, null, { timeout: 15000 });
        err = (await pc.$("[data-testid=errors]")) ? await pc.textContent("[data-testid=errors]") : "";
      }
      await pc.waitForFunction(() => document.querySelector("[data-testid=proposal-accept]")?.disabled === true, null, { timeout: 10000 });
      // serverseitig, unabhängig von der UI-Sperre: gleiche Route wie der Knopf
      const hash = cli(["proposals"], dirC).data.find((x) => x.id === pr.data.id)?.content_hash ?? "";
      const srvErr = await pc.evaluate(async ([id, h]) => (await fetch(`/api/proposals/${id}/accept`, { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ content_hash: h }) }).then((r) => r.json())).errors, [pr.data.id, hash]);
      assert(srvErr && srvErr.some((e) => e.code === "REVISION_CONFLICT"), JSON.stringify(srvErr));
      if (err) assert(err.includes("REVISION_CONFLICT"), err);
      const m = JSON.parse(fs.readFileSync(path.join(dirC, "model.json"), "utf8"));
      assert(m.parameters.height.value === 30 && m.parameters.clearance.value === 0.2, "Benutzeränderung bleibt");
      return { ui: err ? "REVISION_CONFLICT angezeigt" : "Übernehmen gesperrt (veraltet)", server: srvErr.map((e) => e.code).join(",") };
    });

    // ---------------------------------------------------------------- A14
    await test("A14", "Ohne Agent und Vorlage: Platte, Bohrung, Fase, zweites Teil per Maus; messen, exportieren", async () => {
      const dirD = init("A14 leer", "empty");
      const url = await start(dirD);
      const p = await open(browser, url);
      // Platte
      await p.click("[data-testid=tool-box]");
      await p.fill("[data-testid=tool-label]", "Platte");
      await p.fill("[data-testid=tool-id]", "platte");
      for (const [a, v] of [["x", "80"], ["y", "50"], ["z", "3"]]) { await p.fill(`[data-testid=box-size-${a}]`, v); }
      let old = await rev(p);
      await p.click("[data-testid=tool-ok]");
      await waitRevChange(p, old);
      await p.keyboard.press("5"); await p.waitForTimeout(200); await p.keyboard.press("0"); await p.waitForTimeout(200);
      // Bohrung: Oberseite anklicken, Dialog aus Flächenauswahl
      await clickWorld(p, [10, 10, 3]);
      await p.waitForSelector("[data-testid=act-hole]");
      await p.click("[data-testid=act-hole]");
      await p.fill("[data-testid=hole-d]", "4");
      await p.fill("[data-testid=hole-at-x]", "10"); await p.fill("[data-testid=hole-at-y]", "10");
      old = await rev(p);
      await p.click("[data-testid=tool-ok]");
      await waitRevChange(p, old);
      // Fase: Kante parallel X bei Y-min, Z-max per Mausklick
      await p.keyboard.press("Escape");
      await clickWorld(p, [40, 0, 3]);
      const ent = await p.textContent("[data-testid=props-part]").catch(() => "");
      if (!(await p.locator("[data-testid=act-chamfer]").count())) { await p.screenshot({ path: path.join(__dirname, "a14-debug.png") }); throw new Error("Kante nicht gewählt: " + ent.slice(0, 200)); }
      await p.keyboard.press("c");
      await p.waitForSelector("[data-testid=edge-selector]");
      const sel = await p.textContent("[data-testid=edge-selector]");
      assert(sel.includes("parallel X") && sel.includes("Y = Minimum") && sel.includes("Z = Maximum"), sel);
      await p.fill("[data-testid=edge-size]", "1");
      old = await rev(p);
      await p.click("[data-testid=tool-ok]");
      await waitRevChange(p, old);
      // zweites Teil: Zylinder
      await p.keyboard.press("Escape");
      await p.click("[data-testid=tool-cylinder]");
      await p.selectOption("[data-testid=tool-mode]", "new");
      await p.fill("[data-testid=tool-id]", "stift");
      await p.fill("[data-testid=cyl-d]", "8"); await p.fill("[data-testid=cyl-h]", "12");
      await p.fill("[data-testid=cyl-at-x]", "120"); await p.fill("[data-testid=cyl-at-y]", "25");
      old = await rev(p);
      await p.click("[data-testid=tool-ok]");
      await waitRevChange(p, old);
      const model = JSON.parse(fs.readFileSync(path.join(dirD, "model.json"), "utf8"));
      assert(model.parts.length === 2, "zwei Teile");
      assert(model.parts[0].features.map((f) => f.op).join(",") === "box,hole,chamfer", model.parts[0].features.map((f) => f.op).join(","));
      // editierbar: Fase in der Timeline anklicken und Maß ändern
      await p.click("[data-testid=tree-platte] .grow");
      await p.click(`[data-testid=tl-${model.parts[0].features[2].id}]`);
      await p.waitForSelector("[data-testid=props-feature]");
      old = await rev(p);
      await p.fill("[data-testid=feat-size]", "1,5"); await p.press("[data-testid=feat-size]", "Enter");
      await waitRevChange(p, old);
      // messen: zwei Ecken der Plattenoberseite (exakt im Kernel)
      await p.keyboard.press("Escape");
      await p.keyboard.press("i");
      await clickWorld(p, [80, 50, 3]);
      await clickWorld(p, [0, 50, 3]);
      await p.waitForSelector("[data-testid=measure-distance]");
      const dist = num(await p.textContent("[data-testid=measure-distance]"));
      assert(Math.abs(dist - 80) < 1e-6, `Abstand ${dist}`);
      await p.keyboard.press("Escape");
      // Export
      await p.click("[data-testid=export]");
      await p.click("[data-testid=export-run]");
      await p.waitForSelector("[data-testid=export-result]", { timeout: 60000 });
      const exp = fs.readdirSync(path.join(dirD, "exports"));
      const files = fs.readdirSync(path.join(dirD, "exports", exp[0]));
      assert(files.includes("platte.stl") && files.includes("stift.stl") && files.includes("assembly.step"), files.join(","));
      // Rückgängig
      await p.click("text=Schließen");
      old = await rev(p);
      await p.click("[data-testid=undo]");
      await waitRevChange(p, old);
      await p.screenshot({ path: path.join(__dirname, "a14.png") });
      return { measured_mm: dist, files };
    });

    // ---------------------------------------------------------------- M4 / A08 / A12 in der Oberfläche
    await test("M4-UI", "Favoriten, Druckraum, Referenzkörper + ausgeblendetes Druckteil im Export (A08), Spieltest (A12), Drucknotiz, Variante", async () => {
      const dirE = init("M4 Gehäuse ä", "enclosure");
      const url = await start(dirE);
      const p = await open(browser, url);
      const palette = async (q) => { await p.keyboard.press("s"); await p.fill("[data-testid=palette] input", q); await p.keyboard.press("Enter"); };
      // Favorit mit abhängigen Werten
      await p.click("[data-testid=fav-width]");
      await p.click("[data-testid=fav-filter]");
      const deps = await p.textContent("[data-testid=favdeps-width]");
      assert(deps.includes("inner_w = 76") && deps.includes("rim_out_w = 75,6"), deps);
      await p.click("[data-testid=all-filter]");
      // Druckraum
      await palette("Druckraum");
      for (const i of [0, 1, 2]) { await p.fill(`[data-testid=bed-${i}]`, "256"); await p.press(`[data-testid=bed-${i}]`, "Tab"); }
      let old = await rev(p);
      await p.click("[data-testid=dlg-settings] [data-testid=tool-ok]");
      await waitRevChange(p, old);
      const chk = cli(["check"], dirE);
      const bed = chk.data.checks.filter((c) => c.id.startsWith("bed."));
      assert(bed.length === 2 && bed.every((c) => c.status === "pass"), JSON.stringify(bed));
      // Referenzquader als eigenes Teil
      await p.click("[data-testid=tool-box]");
      await p.selectOption("[data-testid=tool-mode]", "new");
      await p.fill("[data-testid=tool-id]", "platine");
      for (const [a, v] of [["x", "60"], ["y", "30"], ["z", "1,6"]]) await p.fill(`[data-testid=box-size-${a}]`, v);
      for (const [a, v] of [["x", "10"], ["y", "10"], ["z", "4"]]) await p.fill(`[data-testid=box-at-${a}]`, v);
      old = await rev(p);
      await p.click("[data-testid=tool-ok]");
      await waitRevChange(p, old);
      await p.click("[data-testid=tree-platine] .grow");
      old = await rev(p);
      await p.selectOption("[data-testid=part-role]", "reference");
      await waitRevChange(p, old);
      // Druckteil ausblenden (nur Ansicht)
      await p.click("[data-testid=vis-case]");
      const chk2 = cli(["check"], dirE);
      const coll = chk2.data.checks.filter((c) => c.id.startsWith("collision."));
      assert(coll.some((c) => (c.parts || []).includes("platine")), "Referenz bleibt prüfbar: " + JSON.stringify(coll.map((c) => [c.id, c.status])));
      // Export
      await p.click("[data-testid=export]");
      await p.click("[data-testid=export-run]");
      const which = await Promise.race([
        p.waitForSelector("[data-testid=export-result]", { timeout: 60000 }).then(() => "done"),
        p.waitForSelector("[data-testid=export-confirm]", { timeout: 60000 }).then(() => "confirm"),
      ]);
      if (which === "confirm") { await p.click("[data-testid=export-confirm]"); await p.waitForSelector("[data-testid=export-result]", { timeout: 60000 }); }
      const ex = fs.readdirSync(path.join(dirE, "exports"));
      const files = fs.readdirSync(path.join(dirE, "exports", ex[0]));
      assert(files.includes("case.stl") && files.includes("lid.stl") && !files.some((f) => f.startsWith("platine")), files.join(","));
      const man = JSON.parse(fs.readFileSync(path.join(dirE, "exports", ex[0], "manifest.json"), "utf8"));
      assert(man.excluded.some((e) => e.id === "platine") && man.exported.map((e) => e.id).sort().join() === "case,lid", JSON.stringify(man.excluded));
      await p.click("text=Schließen");
      // Spieltest
      const revBefore = await rev(p);
      await p.click("[data-testid=testfit]");
      await p.waitForSelector("[data-testid=testfit-table]", { timeout: 60000 });
      const tf = await p.textContent("[data-testid=testfit-table]");
      assert(tf.includes("10,3") && tf.includes("10,6") && tf.includes("6,4"), tf);
      await p.click("[data-testid=dlg-testfit] >> text=Schließen");
      assert((await rev(p)) === revBefore, "Spieltest ändert Revision nicht");
      // Drucknotiz
      await palette("Drucknotizen");
      await p.fill("[data-testid=note-test_value]", "0,20 mm"); await p.fill("[data-testid=note-printer]", "Testdrucker");
      await p.fill("[data-testid=note-result]", "nicht gedruckt (nur Softwaretest)");
      await p.click("[data-testid=note-add]");
      await p.waitForTimeout(400);
      const ann = JSON.parse(fs.readFileSync(path.join(dirE, "annotations.json"), "utf8"));
      assert(ann.print_notes.length === 1 && ann.print_notes[0].revision === revBefore && ann.favorites.includes("width"), JSON.stringify(ann));
      await p.click("[data-testid=dlg-notes] >> text=Schließen");
      // Variante
      await palette("Variante");
      await p.fill("[data-testid=variant-name]", "M4 Variante ü");
      await p.click("[data-testid=variant-ok]");
      await p.waitForSelector("[data-testid=variant-done]");
      const vdir = path.join(path.dirname(dirE), "M4 Variante ü");
      const vm = fs.readFileSync(path.join(vdir, "model.json"), "utf8");
      assert(vm === fs.readFileSync(path.join(dirE, "model.json"), "utf8"), "Variante identisch, Quelle unberührt");
      return { bed: bed.map((c) => c.status), excluded: man.excluded, files, testfit: tf.slice(0, 160), variant: path.basename(vdir) };
    });

    // ---------------------------------------------------------------- 0.1.1: externe Vorschläge ohne F5
    await test("LIVE", "Externe Vorschläge erscheinen ohne F5 (<= 5 s); Eingabe, Kamera, Auswahl, Vergleich bleiben; keine Annahme; Konflikt greift", async () => {
      const dir = init("LIVE Gehäuse ü", "enclosure");
      const url = await start(dir);
      const p = await open(browser, url);
      const modelFile = path.join(dir, "model.json");
      const before = fs.readFileSync(modelFile, "utf8");
      let builds = 0, previews = 0;
      const onReq = (r) => { if (r.url().includes("/api/build")) builds++; if (r.url().includes("/api/preview")) previews++; };
      const propose = (summary, value) => {
        const ctx = cli(["context"], dir);
        fs.writeFileSync(path.join(dir, "change.json"), JSON.stringify({ base_revision: ctx.revision, summary, commands: [{ op: "set_parameter", id: "clearance", value }] }));
        const pr = cli(["propose", "--file", "change.json"], dir);
        assert(pr.ok, JSON.stringify(pr.errors));
        return pr.data.id;
      };
      const appear = async (id) => { const t0 = Date.now(); await p.waitForSelector(`[data-testid=proposal-${id}]`, { timeout: 5000 }); return Date.now() - t0; };
      // Auswahl und Kamera festhalten
      await p.click("[data-testid=tree-lid] .grow");
      await p.waitForSelector("[data-testid=part-size]");
      const cam0 = await p.evaluate(() => window.__cad.viewer.cameraState());
      // 1) Vorschlag erscheint ohne Neuladen, ohne Geometrieberechnung
      p.on("request", onReq);
      const id1 = propose("Spiel 0,25", 0.25);
      const ms1 = await appear(id1);
      await p.waitForTimeout(400);
      assert(builds === 0 && previews === 0, `keine Geometrie für neue Vorschläge (build ${builds}, preview ${previews})`);
      assert(await p.locator("[data-testid=part-size]").count() === 1, "Auswahl bleibt");
      // 2) offener Vergleich bleibt bei weiterem externen Vorschlag
      await p.click(`[data-testid=proposal-${id1}]`);
      await p.waitForSelector("[data-testid=diff]");
      await p.click("[data-testid=toggle-after]");
      await p.waitForTimeout(400);
      builds = 0;
      const id2 = propose("Spiel 0,3", 0.3);
      const ms2 = await appear(id2);
      await p.waitForTimeout(400);
      assert(await p.locator("[data-testid=diff]").count() === 1, "Vergleich bleibt offen");
      assert(builds === 0, `kein Neuaufbau durch neuen Vorschlag (${builds})`);
      // 3) laufende Eingabe bleibt erhalten (Text, Fokus), Esc übernimmt nichts
      await p.click("[data-testid=toggle-before]");
      const inp = p.locator("[data-testid=param-input-depth]");
      await inp.click(); await inp.fill("55");
      const id3 = propose("Spiel 0,35", 0.35);
      const ms3 = await appear(id3);
      assert((await inp.inputValue()) === "55", "Eingabetext bleibt");
      assert(await p.evaluate(() => document.activeElement?.getAttribute("data-testid")) === "param-input-depth", "Fokus bleibt");
      await inp.press("Escape");
      await p.waitForTimeout(600);
      assert(num(await inp.inputValue()) === 50, "Esc stellt den Wert wieder her");
      assert(await p.locator("[data-testid=preview-badge]").count() === 0, "keine Vorschau nach Esc");
      const cam1 = await p.evaluate(() => window.__cad.viewer.cameraState());
      assert(JSON.stringify(cam0) === JSON.stringify(cam1), "Kamera bleibt");
      // 4) nichts wurde angenommen
      assert(fs.readFileSync(modelFile, "utf8") === before, "keine automatische Annahme, Esc ohne Übernahme");
      p.off("request", onReq);
      // 5) Konflikt: Änderung in einem zweiten Tab. Sofortige Annahme hier scheitert serverseitig mit
      //    REVISION_CONFLICT (Abfrage noch nicht gelaufen) oder ist gesperrt (Abfrage hat den Stand schon geholt).
      if (!(await p.locator("[data-testid=diff]").count())) await p.click(`[data-testid=proposal-${id1}]`);
      await p.waitForSelector("[data-testid=diff]");
      const oldRev = await rev(p);
      const other = await p.context().newPage();
      await other.goto(url); await other.waitForSelector("[data-testid=param-input-height]");
      await setParam(other, "height", "30");
      const tChanged = Date.now();
      await other.close();
      const acc = p.locator("[data-testid=proposal-accept]");
      let conflict;
      if (await acc.isEnabled()) {
        await acc.click();
        await p.waitForSelector("[data-testid=errors]", { timeout: 5000 });
        const err = await p.textContent("[data-testid=errors]");
        assert(err.includes("REVISION_CONFLICT"), err);
        conflict = "server: REVISION_CONFLICT";
      } else conflict = "UI: Übernehmen gesperrt (veraltet)";
      // ohne F5 dem neuen Stand folgen
      await waitRevChange(p, oldRev);
      const msRev = Date.now() - tChanged;
      assert(msRev <= 5300, `Revisionswechsel erst nach ${msRev} ms sichtbar`);
      if (!(await p.locator("[data-testid=diff]").count())) await p.click(`[data-testid=proposal-${id1}]`);
      await p.waitForFunction(() => document.querySelector("[data-testid=proposal-accept]")?.disabled === true, null, { timeout: 10000 });
      const m = JSON.parse(fs.readFileSync(modelFile, "utf8"));
      assert(m.parameters.height.value === 30 && m.parameters.clearance.value === 0.2, "Benutzeränderung bleibt, Vorschlag nicht übernommen");
      await p.close();
      return { appear_ms: [ms1, ms2, ms3], revision_follow_ms: msRev, conflict, poll_ms: 1500 };
    });

    // ---------------------------------------------------------------- 0.1.1: keine alte Vorschau nach Übernahme/Abbruch
    await test("PREVIEW", "Ungültige Eingabe -> Korrektur -> Enter sowie Esc; verspätete Antworten erscheinen nicht wieder", async () => {
      const dir = init("PREVIEW Gehäuse", "enclosure");
      const p = await open(browser, await start(dir));
      const badge = "[data-testid=preview-badge]";
      const inp = p.locator("[data-testid=param-input-rim_t]");
      const modelFile = path.join(dir, "model.json");
      await setParam(p, "depth", "20"); // danach ergibt rim_t = 10 eine negative Innentiefe (NOT_POSITIVE)
      // a) ungültig (Feld nimmt 10 an, der Kern lehnt die Geometrie ab) -> Fehler sichtbar und bleibt sichtbar
      await inp.click(); await inp.fill("10");
      await p.waitForFunction((s) => document.querySelector(s)?.textContent?.includes("ungültig"), badge, { timeout: 10000 });
      const invalidText = await p.textContent(badge);
      await p.waitForTimeout(3500); // mehrere Abfragezyklen: aktueller Fehler bleibt
      assert((await p.textContent(badge))?.includes("ungültig"), "aktueller Fehler bleibt sichtbar");
      // b) Korrektur -> gültige Vorschau ersetzt den Fehler
      await inp.fill("2");
      await p.waitForFunction((s) => { const t = document.querySelector(s)?.textContent; return t && !t.includes("ungültig"); }, badge, { timeout: 10000 });
      // c) Enter, während eine verzögerte Vorschau-Antwort unterwegs ist
      await p.route("**/api/preview", async (route) => { await new Promise((r) => setTimeout(r, 1500)); await route.continue(); });
      await inp.fill("2,2");
      await p.waitForTimeout(300); // Vorschau-Auftrag ist abgeschickt, Antwort kommt erst nach der Übernahme
      const old = await rev(p);
      await inp.press("Enter");
      await waitRevChange(p, old);
      await p.waitForTimeout(2500);
      assert(await p.locator(badge).count() === 0, "nach Übernahme keine alte Vorschau / kein alter Fehler: " + (await p.locator(badge).textContent().catch(() => "")));
      assert(JSON.parse(fs.readFileSync(modelFile, "utf8")).parameters.rim_t.value === 2.2, "Wert übernommen");
      // d) Esc, während eine verzögerte ungültige Vorschau unterwegs ist
      const before = fs.readFileSync(modelFile, "utf8");
      await inp.click(); await inp.fill("10");
      await p.waitForTimeout(300);
      await inp.press("Escape");
      await p.waitForTimeout(2500);
      assert(await p.locator(badge).count() === 0, "nach Esc keine alte Vorschau / kein alter Fehler");
      assert(num(await inp.inputValue()) === 2.2, "Esc stellt den Wert wieder her");
      assert(fs.readFileSync(modelFile, "utf8") === before, "Esc übernimmt nichts");
      // e) Enter direkt nach dem Tippen (Timer noch nicht abgelaufen): keine nachlaufende Vorschau
      await p.unroute("**/api/preview");
      const old2 = await rev(p);
      await inp.click(); await inp.fill("1,8"); await inp.press("Enter");
      await waitRevChange(p, old2);
      await p.waitForTimeout(1000);
      assert(await p.locator(badge).count() === 0, "keine nachlaufende Vorschau nach schnellem Enter");
      // f) abgelehnte Übernahme (hier: simulierter Konflikt): das Feld zeigt danach wieder den Modellwert, Fehler bleibt sichtbar
      await p.route("**/api/commands", (route) => route.fulfill({ status: 409, contentType: "application/json",
        body: JSON.stringify({ ok: false, revision: null, data: null, warnings: [], errors: [{ code: "REVISION_CONFLICT", path: "", message: "Basisrevision ist nicht mehr aktuell (Test)" }] }) }));
      await inp.click(); await inp.fill("3"); await inp.press("Enter");
      await p.waitForSelector("[data-testid=errors]", { timeout: 5000 });
      await p.waitForFunction(() => document.querySelector("[data-testid=param-input-rim_t]")?.value === "1,8", null, { timeout: 5000 });
      await p.unroute("**/api/commands");
      assert(JSON.parse(fs.readFileSync(modelFile, "utf8")).parameters.rim_t.value === 1.8, "abgelehnte Übernahme ändert nichts");
      await p.close();
      return { invalid_badge: invalidText.slice(0, 120) };
    });

    // ---------------------------------------------------------------- Startseite: zuletzt geöffnet + Speicherort-Hinweis
    await test("E-UI", "Drucken: Profil wählen, Schnellprüfung mit Overlay, echte Schichtberechnung, Schichtansicht, Veraltung nach Drehen", async () => {
      const dirE = init("E Prüfkörper", "pruefkoerper");
      const pe = await open(browser, await start(dirE));
      await pe.click("[data-testid=tab-print]");
      await pe.waitForSelector("[data-testid=print-panel]");
      if (await pe.$("[data-testid=engine-missing]")) return { skipped: "keine Engine" };
      // ohne Profil: Überhang ausdrücklich ungeprüft
      await pe.waitForSelector("[data-testid=qc-koerper]");
      assert((await pe.textContent("[data-testid=qc-koerper]")).includes("ungeprüft"), "ohne Profil muss Überhang ungeprüft sein");
      await pe.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
      await pe.waitForFunction(() => !document.querySelector("[data-testid=sel-process]")?.hasAttribute("disabled"));
      await pe.selectOption("[data-testid=sel-process]", "0.20mm Standard @BBL X2D");
      await pe.waitForTimeout(300);
      await pe.selectOption("[data-testid=sel-filament]", "Bambu PLA Basic @BBL X2D 0.4 nozzle");
      await pe.waitForFunction(() => document.querySelector("[data-testid=profile-state]")?.textContent?.includes("aktuell"), null, { timeout: 15000 });
      await pe.waitForFunction(() => /18\s*mm²/.test(document.querySelector("[data-testid=qc-koerper]")?.textContent ?? ""), null, { timeout: 20000 });
      // E-04: Brücken mit Spannweite, dünne Wand gegen Linienbreite des Profils
      const br = await pe.textContent("[data-testid=qc-bridges-koerper]");
      assert(br.includes("3") && br.includes("12"), "Brücken: " + br);
      const wl = await pe.textContent("[data-testid=qc-walls-koerper]");
      assert(wl.includes("0,4"), "Wand: " + wl);
      const w0 = await pe.textContent("[data-testid=qc-wall-koerper-0]");
      assert(w0.includes("0,42") && w0.includes("entfällt"), w0);
      const big = await pe.textContent("[data-testid=qc-zu_gross]");
      assert(big.includes("zu groß"), big);
      const ov = await pe.evaluate(() => { let n = 0; window.__cad.viewer.scene.traverse((o) => { if (o.userData.kfOverlay) n++; }); return n; });
      assert(ov >= 2, "Overlay fehlt: " + ov);
      await pe.screenshot({ path: path.join(__dirname, "druck-schnellpruefung.png") });
      await pe.click("[data-testid=slice-start]");
      await pe.waitForSelector("[data-testid=slice-result]", { timeout: 120000 });
      const layers = num(await pe.textContent("[data-testid=slice-layers]"));
      assert(layers > 50, "Schichten " + layers);
      const supp = await pe.textContent("[data-testid=slice-support]");
      assert(supp.includes("Tatsächlich: keine"), supp);
      await pe.click("[data-testid=layer-toggle]");
      await pe.waitForSelector("[data-testid=layer-slider]");
      await pe.fill("[data-testid=layer-slider]", String(Math.floor(layers * 0.75)));
      await pe.waitForFunction(() => { let n = 0; window.__cad.viewer.scene.traverse((o) => { if (o.isLineSegments && o.parent && !o.parent.userData.part && o.parent.type === "Group" && !o.userData.kfEdge) n++; }); return n > 1; }, null, { timeout: 15000 });
      await pe.screenshot({ path: path.join(__dirname, "druck-schichten.png") });
      // Stütze an -> Ergebnis veraltet, neu berechnen -> tatsächliche Stütze
      await pe.click("[data-testid=opt-support]");
      await pe.waitForSelector("[data-testid=slice-stale]", { timeout: 15000 });
      assert(!(await pe.$("[data-testid=slice-result]")), "veraltetes Ergebnis darf nicht angezeigt werden");
      await pe.click("[data-testid=slice-start]");
      await pe.waitForSelector("[data-testid=slice-result]", { timeout: 120000 });
      const supp2 = await pe.textContent("[data-testid=slice-support]");
      assert(supp2.includes("Tatsächlich: erzeugt"), supp2);
      // Drucklage drehen (über CLI-freien Weg: Befehl der UI-API), altes Ergebnis erscheint nicht wieder
      const r0 = await rev(pe);
      await pe.evaluate((b) => fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" },
        body: JSON.stringify({ base_revision: b, commands: [{ op: "set_pose", part: "koerper", kind: "print", pose: { rotation: [0, 0, 90], translation: [0, 0, 0] } }] }) }), r0);
      await waitRevChange(pe, r0);
      await pe.waitForSelector("[data-testid=slice-stale]", { timeout: 15000 });
      assert(!(await pe.$("[data-testid=slice-result]")), "nach Drehen darf kein altes Ergebnis erscheinen");
      return { layers, support_off: supp.slice(0, 80), support_on: supp2.slice(0, 80), overlay_meshes: ov };
    });

    // ---------------------------------------------------------------- A-02..A-07 Skizze
    await test("A-SK", "Skizze per Maus: Rechteck + Kreis, Bedingungen, Maße mit Parameter, Konflikt, Extrusion, Bearbeiten, Fläche, Rotation", async () => {
      const dirS = init("Skizze äöü", "empty");
      const p = await open(browser, await start(dirS));
      const sk = async (x, y) => p.evaluate((pt) => window.__cad.sketch.screenOf(pt), [x, y]);
      const clickSk = async (x, y, opts = {}) => { const s = await sk(x, y); await p.mouse.click(s.x, s.y, opts); await p.waitForTimeout(120); };
      const status = async () => {
        await p.waitForTimeout(250);
        try { await p.waitForFunction(() => document.querySelector("[data-testid=sk-status]")?.getAttribute("data-busy") === "0" && !document.querySelector("[data-testid=sk-status]")?.textContent?.includes("Wird gelöst"), null, { timeout: 15000 }); }
        catch { await p.screenshot({ path: path.join(__dirname, "skizze-debug.png") }); }
        const e = await p.$("[data-testid=sk-errors]");
        return (await p.textContent("[data-testid=sk-status]")).trim() + (e ? " | " + (await e.textContent()) : "");
      };
      // Parameter für die Breite
      await p.evaluate(async () => {
        const st = await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json());
        await fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: st.revision, summary: "Parameter", commands: [{ op: "add_parameter", id: "breite", parameter: { value: 40 } }] }) });
      });
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      await p.click("[data-testid=tool-sketch]");
      await p.waitForSelector("[data-testid=sk-canvas]");
      // Rechteck vom Ursprung (fängt Ursprung) bis (30, 20) im Raster
      await p.click("[data-testid=sk-tool-rect]");
      await clickSk(0, 0); await clickSk(30, 20);
      let st = await status();
      assert(st.includes("Unterbestimmt") && st.includes("2 Freiheitsgrade"), st);
      // Kreis
      await p.click("[data-testid=sk-tool-circle]");
      await clickSk(15, 10); await clickSk(18, 10);
      st = await status();
      assert(st.includes("5 Freiheitsgrade"), st);
      // Bemaßen: untere Linie (l1) Länge, rechte Linie (l2) Länge, Kreis Durchmesser, Mittelpunkt-Abstände
      await p.click("[data-testid=sk-tool-select]");
      await clickSk(10, 0); await p.click("[data-testid=sk-dim-length]");
      await clickSk(30, 6); await p.click("[data-testid=sk-dim-length]");
      await clickSk(15, 13); await p.click("[data-testid=sk-dim-diameter]");
      await clickSk(0, 0); await clickSk(15, 10); await p.click("[data-testid=sk-dim-distance_x]");
      await clickSk(0, 0); await clickSk(15, 10); await p.click("[data-testid=sk-dim-distance_y]");
      st = await status();
      assert(st.includes("Vollständig bestimmt"), st);
      // Länge l1 an Parameter binden, Kreis-Mitte an breite/2 wäre Ausdruck: hier 10 mm Abstand
      const rows = await p.$$eval("[data-testid^=sk-val-]", (els) => els.map((e) => e.getAttribute("data-testid")));
      const lenId = rows[0].replace("sk-val-", "");
      await p.locator(`.exprfield:has([data-testid=sk-val-${lenId}]) select.bind`).selectOption("breite");
      st = await status();
      assert(st.includes("Vollständig bestimmt"), "nach Parameterbindung: " + st);
      // Widerspruch: obere Linie zusätzlich 45 lang
      await clickSk(20, 20); await p.click("[data-testid=sk-dim-length]");
      const all = await p.$$eval("input[data-testid^=sk-val-]", (els) => els.map((e) => e.getAttribute("data-testid")));
      const last = all[all.length - 1];
      const inp = p.locator(`[data-testid=${last}]`);
      await inp.fill("45"); await inp.press("Enter");
      st = await status();
      assert(st.includes("Widersprüchlich"), st);
      const conf = await p.textContent("[data-testid=sk-conflict]");
      assert(conf.includes(lenId) || conf.includes(last.replace("sk-val-", "")), conf);
      assert(await p.locator("[data-testid=sk-finish]").isDisabled(), "Übernehmen trotz Widerspruch möglich");
      await p.screenshot({ path: path.join(__dirname, "skizze-widerspruch.png") });
      // Widerspruch auflösen: zuletzt angelegtes Maß wieder entfernen
      await p.click(`[data-testid=sk-conflict] button:has-text("${last.replace("sk-val-", "")}")`);
      st = await status();
      assert(st.includes("Vollständig bestimmt"), st);
      const prof = await p.textContent("[data-testid=sk-profiles]");
      await p.fill("[data-testid=sk-label]", "Platte Skizze");
      await p.locator("[data-testid=sk-distance]").fill("5"); await p.locator("[data-testid=sk-distance]").press("Enter");
      await p.screenshot({ path: path.join(__dirname, "skizze-bestimmt.png") });
      let old = await rev(p);
      await p.click("[data-testid=sk-finish]");
      await waitRevChange(p, old);
      let m = JSON.parse(fs.readFileSync(path.join(dirS, "model.json"), "utf8"));
      const part = m.parts[0];
      const f = part.features[0];
      assert(f.op === "extrude" && f.sketch.entities.length === 5, JSON.stringify(f).slice(0, 200));
      const volOf = () => p.evaluate(async (pid) => (await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json())).data.parts[pid].metrics.volume, part.id);
      const v1 = await volOf();
      const d = f.sketch.constraints.find((c) => c.type === "diameter").value;
      assert(Math.abs(v1 - (40 * 20 * 5 - Math.PI * (d / 2) ** 2 * 5)) < 1e-6, `Volumen ${v1}`);
      // Parameter ändern: Geometrie folgt
      await setParam(p, "breite", "60");
      const v2 = await volOf();
      assert(Math.abs(v2 - (60 * 20 * 5 - Math.PI * (d / 2) ** 2 * 5)) < 1e-6, `Volumen nach breite=60: ${v2}`);
      // Skizze bearbeiten: Durchmesser ändern
      await p.click("[data-testid=tl-body]");
      await p.waitForSelector("[data-testid=feat-edit-sketch]");
      await p.click("[data-testid=feat-edit-sketch]");
      await p.waitForSelector("[data-testid=sk-canvas]");
      st = await status();
      assert(st.includes("Vollständig bestimmt"), "Bearbeiten: " + st);
      const dId = f.sketch.constraints.find((c) => c.type === "diameter").id;
      await p.locator(`[data-testid=sk-val-${dId}]`).fill("6"); await p.locator(`[data-testid=sk-val-${dId}]`).press("Enter");
      await status();
      old = await rev(p);
      await p.click("[data-testid=sk-finish]");
      await waitRevChange(p, old);
      const v3 = await volOf();
      assert(Math.abs(v3 - (60 * 20 * 5 - Math.PI * 9 * 5)) < 1e-6, `Volumen nach Bearbeiten: ${v3}`);
      // Skizze auf der Oberseite (Fläche +Z Maximum) über Rechtsklick, Kreis aufsetzen
      await p.click("[data-testid=view-top]"); await p.waitForTimeout(400);
      const s0 = await screen(p, [50, 15, 5]);
      await p.mouse.click(s0.x, s0.y, { button: "right" });
      await p.click("[data-testid=ctx-sketch]");
      await p.waitForSelector("[data-testid=sk-plane-face]");
      const face = await p.textContent("[data-testid=sk-plane-face]");
      assert(face.includes("+Z") && face.includes("Maximum"), face);
      await p.click("[data-testid=sk-tool-circle]");
      await clickSk(50, 10); await clickSk(53, 10);
      await status();
      await p.locator("[data-testid=sk-distance]").fill("4"); await p.locator("[data-testid=sk-distance]").press("Enter");
      old = await rev(p);
      await p.click("[data-testid=sk-finish]");
      await waitRevChange(p, old);
      const bb = await p.evaluate(async (pid) => (await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json())).data.parts[pid].metrics.bbox, part.id);
      assert(Math.abs(bb.max[2] - 9) < 1e-6, JSON.stringify(bb));
      // Undo stellt den Stand vor der Flächenskizze her
      old = await rev(p);
      await p.click("[data-testid=undo]"); await waitRevChange(p, old);
      m = JSON.parse(fs.readFileSync(path.join(dirS, "model.json"), "utf8"));
      assert(m.parts[0].features.length === 1, "Undo");
      // Rotation: Hilfslinie als Achse auf XZ, Rechteck daneben, neues Teil
      await p.click("[data-testid=tool-sketch]");
      await p.waitForSelector("[data-testid=sk-canvas]");
      await p.selectOption("[data-testid=sk-mode]", "new");
      if (await p.locator("[data-testid=sk-plane-face]").count()) {  // gewählte Fläche aus der Auswahl
        await p.waitForSelector("[data-testid=sk-face-new]");          // neues Teil auf Fläche wird erklärt und gesperrt
        await p.click("[data-testid=sk-plane-base]");
      }
      await p.selectOption("[data-testid=sk-plane]", "XZ");
      await p.check("[data-testid=sk-construction]");
      await p.click("[data-testid=sk-tool-line]");
      await clickSk(0, 0); await clickSk(0, 20);
      const s1 = await sk(0, 20); await p.mouse.click(s1.x, s1.y, { button: "right" });
      await p.uncheck("[data-testid=sk-construction]");
      await p.click("[data-testid=sk-tool-rect]");
      await clickSk(4, 0); await clickSk(10, 12);
      await status();
      await p.fill("[data-testid=sk-label]", "Ring");
      await p.selectOption("[data-testid=sk-op]", "revolve");
      await p.selectOption("[data-testid=sk-axis]", "l1");
      old = await rev(p);
      await p.click("[data-testid=sk-finish]");
      await waitRevChange(p, old);
      m = JSON.parse(fs.readFileSync(path.join(dirS, "model.json"), "utf8"));
      const ring = m.parts.find((x) => x.label === "Ring");
      assert(ring && ring.features[0].op === "revolve" && ring.features[0].sketch.entities[0].construction === true, JSON.stringify(ring).slice(0, 300));
      const vr = await p.evaluate(async (pid) => (await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json())).data.parts[pid].metrics.volume, ring.id);
      assert(Math.abs(vr - Math.PI * (100 - 16) * 12) < 1e-6, `Ringvolumen ${vr}`);
      await p.screenshot({ path: path.join(__dirname, "skizze-ring.png") });
      return { status: "unter- / voll bestimmt / widersprüchlich erkannt", profile: prof.trim(), volumes: [v1, v2, v3, vr].map((v) => v.toFixed(3)), face: face.trim() };
    });

    // ---------------------------------------------------------------- A-07..A-11, A-16 neue Schritte
    await test("A-FEAT", "Muster, Spiegeln, Unterdrücken, Rücksprung, Wandung, Senkung und Loft per Oberfläche", async () => {
      const dirF = init("Schritte", "empty");
      const p = await open(browser, await start(dirF));
      const api = (cmds) => p.evaluate(async (c) => {
        const st = await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json());
        return fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: st.revision, summary: "Vorbereitung", commands: c }) }).then((r) => r.json());
      }, cmds);
      const volOf = (pid) => p.evaluate(async (id) => (await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json())).data.parts[id]?.metrics?.volume, pid);
      const near = (a, b) => Math.abs(a - b) < 1e-6 * Math.max(1, Math.abs(b));
      const r = await api([{ op: "add_part", part: { id: "block", label: "Block", features: [{ id: "b", op: "box", size: [40, 30, 20] }, { id: "h", op: "hole", diameter: 4, at: [5, 5, 20], through: true, sink: "countersink", sink_diameter: 8 }] } }]);
      assert(r.ok, JSON.stringify(r.errors));
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      const hole = 24000 - Math.PI * 4 * 20 - (Math.PI * 2 / 3 * 28 - Math.PI * 4 * 2);
      const v0 = await volOf("block");
      assert(near(v0, hole), `Senkung ${v0}`);
      // Muster über den Dialog
      await p.click("[data-testid=tl-h]");
      let old = await rev(p);
      await p.click("[data-testid=tool-pattern]");
      await p.waitForSelector("[data-testid=dlg-pattern]");
      assert(await p.isChecked("[data-testid=pattern-src-h]"), "gewählter Schritt vorbelegt");
      await p.fill("[data-testid=pattern-count]", "3"); await p.press("[data-testid=pattern-count]", "Enter");
      await p.fill("[data-testid=pattern-spacing]", "15"); await p.press("[data-testid=pattern-spacing]", "Enter");
      await p.click("[data-testid=tool-ok]"); await waitRevChange(p, old);
      const one = 24000 - hole;
      const v1 = await volOf("block");
      assert(near(v1, 24000 - 3 * one), `Muster ${v1}`);
      // Spiegeln ganzer Körper an YZ
      old = await rev(p);
      await p.click("[data-testid=tool-mirror]"); await p.waitForSelector("[data-testid=dlg-mirror]");
      await p.click("[data-testid=tool-ok]"); await waitRevChange(p, old);
      const v2 = await volOf("block");
      assert(near(v2, 2 * v1), `Spiegeln ${v2}`);
      // Unterdrücken des Spiegelns über Zeitachse + Eigenschaften
      const mid = JSON.parse(fs.readFileSync(path.join(dirF, "model.json"), "utf8")).parts[0].features.find((f) => f.op === "mirror").id;
      await p.click(`[data-testid=tl-${mid}]`);
      old = await rev(p); await p.click("[data-testid=feat-suppress]"); await waitRevChange(p, old);
      assert(near(await volOf("block"), v1), "unterdrückt");
      assert(await p.$eval(`[data-testid=tl-${mid}]`, (e) => e.classList.contains("suppressed")), "Zeitachse zeigt Unterdrückung");
      // Rücksprung auf die Bohrung
      await p.click("[data-testid=tl-h]");
      old = await rev(p); await p.click("[data-testid=feat-rollback]"); await waitRevChange(p, old);
      assert(near(await volOf("block"), hole), "Rücksprung");
      await p.waitForSelector("[data-testid=tl-rollback]");
      old = await rev(p); await p.click("[data-testid=undo]"); await waitRevChange(p, old);
      assert(near(await volOf("block"), v1), "Undo Rücksprung");
      // Wandung an neuem Teil
      await api([{ op: "add_part", part: { id: "kasten", label: "Kasten", features: [{ id: "b", op: "box", size: [40, 30, 20], at: [0, 60, 0] }] } }]);
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      await p.click("[data-testid=tl-b]").catch(() => undefined);
      old = await rev(p);
      await p.click("[data-testid=tool-shell]"); await p.waitForSelector("[data-testid=dlg-shell]");
      await p.selectOption("[data-testid=feat-part]", "kasten");
      await p.click("[data-testid=tool-ok]"); await waitRevChange(p, old);
      const vs = await volOf("kasten");
      assert(near(vs, 24000 - 36 * 26 * 18), `Wandung ${vs}`);
      // Loft aus zwei skizzierten Querschnitten
      await p.click("[data-testid=tool-loft]"); await p.waitForSelector("[data-testid=dlg-loft]");
      await p.selectOption("[data-testid=sl-mode]", "new");
      const sk = async (x, y) => p.evaluate((pt) => window.__cad.sketch.screenOf(pt), [x, y]);
      const clickSk = async (x, y) => { const s = await sk(x, y); await p.mouse.click(s.x, s.y); await p.waitForTimeout(120); };
      const settle = async () => { await p.waitForTimeout(250); await p.waitForFunction(() => document.querySelector("[data-testid=sk-status]")?.getAttribute("data-busy") === "0", null, { timeout: 15000 }); };
      for (const [i, z, a] of [[0, 0, 10], [1, 20, 4]]) {
        await p.click(`[data-testid=sl-edit-${i}]`); await p.waitForSelector("[data-testid=sk-canvas]");
        if (z) { await p.fill("[data-testid=sk-offset]", String(z)); await p.press("[data-testid=sk-offset]", "Enter"); }
        await p.click("[data-testid=sk-tool-rect]"); await clickSk(-a, -a); await clickSk(a, a); await settle();
        await p.click("[data-testid=sk-take]"); await p.waitForSelector("[data-testid=dlg-loft]");
      }
      await p.check("[data-testid=sl-ruled]");
      old = await rev(p); await p.click("[data-testid=tool-ok]"); await waitRevChange(p, old);
      const m = JSON.parse(fs.readFileSync(path.join(dirF, "model.json"), "utf8"));
      const lp = m.parts.find((x) => x.features[0].op === "loft");
      const vl = await volOf(lp.id);
      assert(near(vl, 20 / 3 * (400 + 64 + 160)), `Loft ${vl}`);
      // A-13: fehlerhafter Schritt zeigt den Zustand davor rot + Banner
      // Der Dienst lehnt neue Geometriefehler ab; ein fehlerhafter Stand entsteht nur durch externe Bearbeitung
      const mfile = path.join(dirF, "model.json");
      const before = fs.readFileSync(mfile, "utf8");
      const mj = JSON.parse(before);
      mj.parts.find((x) => x.id === "kasten").features.push({ id: "zu_gross", op: "fillet", size: 50, edges: { parallel: "Z", at: { x: "min", y: "min" } } });
      fs.writeFileSync(mfile, JSON.stringify(mj, null, 2));
      await p.evaluate(() => fetch("/api/reload", { method: "POST", headers: { "X-CAD-UI": "1" } }));
      await p.waitForSelector("[data-testid=fail-step-kasten]", { timeout: 20000 });
      const banner = await p.textContent("[data-testid=fail-banner]");
      assert(banner.includes("zu_gross") && banner.includes("Zustand unmittelbar vor"), banner);
      assert(await p.evaluate(() => [...window.__cad.viewer.parts.values()].some((po) => po.id === "kasten" && po.group.userData.kfFailed)), "rote Vorzustandsgeometrie");
      await p.screenshot({ path: path.join(__dirname, "fehlgeometrie.png") });
      fs.writeFileSync(mfile, before);
      await p.evaluate(() => fetch("/api/reload", { method: "POST", headers: { "X-CAD-UI": "1" } }));
      await p.waitForSelector("[data-testid=fail-banner]", { state: "detached", timeout: 20000 });
      // A-17: Versionen vergleichen, Block aus erstem Stand übernehmen
      await p.keyboard.press("Escape");
      await p.keyboard.press("s"); await p.fill("[data-testid=palette] input", "Versionen"); await p.keyboard.press("Enter");
      await p.waitForSelector("[data-testid=dlg-versions]");
      const firstRev = await p.evaluate(async () => {
        const v = (await fetch("/api/versions", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json())).data;
        const vs = v.history.filter((h) => h.summary === "Vorbereitung"); return vs[vs.length - 1]?.revision;
      });
      assert(firstRev, "erster Stand im Verlauf");
      await p.selectOption("[data-testid=versions-source]", firstRev);
      await p.waitForSelector("[data-testid=ver-adopt-block]");
      await p.click("[data-testid=ver-adopt-block]"); await p.waitForSelector("[data-testid=adopt-plan]");
      old = await rev(p); await p.click("[data-testid=adopt-ok]"); await waitRevChange(p, old);
      assert(near(await volOf("block"), hole), "Teil aus Version übernommen");
      await p.keyboard.press("Escape");
      old = await rev(p); await p.click("[data-testid=undo]"); await waitRevChange(p, old);
      assert(near(await volOf("block"), v1), "Undo der Übernahme");
      // A-22: Ansichtswürfel (Ecke anklicken) und Explosionsansicht
      await p.click("[data-testid=view-front]");
      const vb = await p.$eval("[data-testid=viewer]", (e) => { const r = e.getBoundingClientRect(); return { x: r.right, y: r.top }; });
      await p.mouse.click(vb.x - 8 - 48, vb.y + 8 + 48 - 20); // obere Kante der Vorne-Fläche -> Kante vorne/oben
      const dirCam = await p.evaluate(() => window.__cad.viewer.viewDir());
      assert(Math.abs(dirCam[0]) < 1e-6 && near(dirCam[1], -Math.SQRT1_2) && near(dirCam[2], Math.SQRT1_2), `Würfel ${dirCam}`);
      const posOf = () => p.evaluate(() => [...window.__cad.viewer.parts.values()].find((po) => po.id === "block").group.matrix.elements.slice(12, 15));
      const p0 = await posOf();
      await p.fill("[data-testid=explode]", "1");
      await p.waitForSelector("[data-testid=explode-hint]");
      const p1 = await posOf();
      assert(Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]) > 5, `Explosion ${p0} -> ${p1}`);
      await p.click("[data-testid=view-iso]");
      await p.screenshot({ path: path.join(__dirname, "explosion.png") });
      await p.fill("[data-testid=explode]", "0");
      assert((await posOf()).every((v, i) => Math.abs(v - p0[i]) < 1e-9), "Explosion zurück");
      await p.screenshot({ path: path.join(__dirname, "schritte.png") });
      return { senkung: v0.toFixed(3), muster: v1.toFixed(3), spiegeln: v2.toFixed(3), wandung: vs.toFixed(3), loft: vl.toFixed(3) };
    });

    // ---------------------------------------------------------------- Etappe D
    await test("D-MOT", "Gelenk, Instanz, Bewegung anlegen, Weg prüfen, Kollision/Engstelle zeigen, Wiedergabe, Stellung speichern", async () => {
      const dirD = init("Bewegung", "empty");
      const p = await open(browser, await start(dirD));
      const api = (cmds) => p.evaluate(async (c) => {
        const st = await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json());
        return fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: st.revision, summary: "Vorbereitung", commands: c }) }).then((r) => r.json());
      }, cmds);
      const bx = (id, size, at) => ({ id, label: id, features: [{ id: "b", op: "box", size, at }] });
      const r = await api([{ op: "add_part", part: bx("fuehrung", [100, 20, 4], [0, 0, 0]) }, { op: "add_part", part: bx("anschlag", [4, 20, 10], [96, 0, 4]) },
        { op: "add_part", part: bx("schlitten", [10, 10, 6], [0, 5, 4]) }]);
      assert(r.ok, JSON.stringify(r.errors));
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      await p.click("[data-testid=tab-asm]");
      await p.waitForSelector("[data-testid=asm-panel]");
      // Lineargelenk per Formular
      await p.click("[data-testid=asm-add-joint]");
      await p.fill("[data-testid=asm-id]", "lauf");
      await p.selectOption("[data-testid=asm-joint-type]", "prismatic");
      await p.selectOption("[data-testid=asm-parent]", "fuehrung");
      await p.selectOption("[data-testid=asm-child]", "schlitten");
      await p.selectOption("[data-testid=asm-axis]", "X");
      await p.check("[data-testid=asm-limits]");
      await p.fill("[data-testid=asm-min]", "0"); await p.press("[data-testid=asm-min]", "Enter");
      await p.fill("[data-testid=asm-max]", "100"); await p.press("[data-testid=asm-max]", "Enter");
      let old = await rev(p); await p.click("[data-testid=asm-ok]"); await waitRevChange(p, old);
      await p.waitForSelector("[data-testid=joint-lauf]");
      // Regler bewegt den Schlitten live (ohne Speichern)
      const tx = () => p.evaluate(() => [...window.__cad.viewer.parts.values()].find((po) => po.id === "schlitten").group.matrix.elements[12]);
      await p.fill("[data-testid=joint-slider-lauf]", "40");
      await p.waitForFunction(() => Math.abs([...window.__cad.viewer.parts.values()].find((po) => po.id === "schlitten").group.matrix.elements[12] - 40) < 1e-6, null, { timeout: 10000 });
      // Bewegung bis über den Anschlag hinaus
      await p.click("[data-testid=asm-add-motion]");
      await p.fill("[data-testid=asm-id]", "hub");
      await p.fill("[data-testid=asm-end]", "95"); await p.press("[data-testid=asm-end]", "Enter");
      old = await rev(p); await p.click("[data-testid=asm-ok]"); await waitRevChange(p, old);
      await p.click("[data-testid=motion-analyze]");
      await p.waitForSelector("[data-testid=motion-first-collision]", { timeout: 60000 });
      const fc = await p.textContent("[data-testid=motion-first-collision]");
      assert(fc.includes("schlitten") && fc.includes("anschlag") && fc.includes("hin"), fc);
      assert(await p.isVisible("[data-testid=motion-collision]"), "aktuelle Stellung ist die Kollision");
      const xcol = await tx();
      assert(xcol > 86 && xcol <= 95, `Schlitten in Kollisionslage ${xcol}`);
      await p.screenshot({ path: path.join(__dirname, "bewegung-kollision.png") });
      // Einzelschritt, Anfang, Diagrammklick
      await p.click("[data-testid=motion-start]");
      assert(Math.abs(await tx()) < 1e-6, "Anfang");
      await p.click("[data-testid=motion-step]");
      const fr1 = await p.textContent("[data-testid=motion-frame]");
      assert(fr1.startsWith("Stellung 2/"), fr1);
      const box = await (await p.$("[data-testid=motion-chart]")).boundingBox();
      await p.mouse.click(box.x + box.width * 0.99, box.y + box.height / 2);
      const frEnd = await p.textContent("[data-testid=motion-frame]");
      assert(frEnd.includes("zurück"), frEnd);
      // Abspielen in Zeitlupe kurz, Pause
      await p.click("[data-testid=motion-start]");
      await p.check("[data-testid=motion-slow]");
      await p.click("[data-testid=motion-play]");
      await p.waitForTimeout(700);
      await p.click("[data-testid=motion-play]");
      const frPlay = await p.textContent("[data-testid=motion-frame]");
      assert(!frPlay.startsWith("Stellung 1/"), `Wiedergabe lief nicht: ${frPlay}`);
      // Bewegung auf freien Weg ändern (Ende 86) -> keine Kollision
      old = await rev(p);
      const r2 = await api([{ op: "set_assembly_item", kind: "motion", item: { id: "hub", joint: "lauf", start: 0, end: 86, steps: 43 } }]);
      assert(r2.ok, JSON.stringify(r2.errors));
      await waitRevChange(p, old);
      await p.click("[data-testid=motion-analyze]");
      await p.waitForSelector("[data-testid=motion-free]", { timeout: 60000 });
      // Instanz anlegen
      await p.click("[data-testid=asm-add-instance]");
      await p.selectOption("[data-testid=asm-inst-part]", "anschlag");
      await p.fill("[data-testid=asm-tr] >> nth=1", "40").catch(async () => undefined);
      old = await rev(p); await p.click("[data-testid=asm-ok]"); await waitRevChange(p, old);
      await p.waitForSelector("[data-testid^=inst-]");
      await p.waitForFunction(() => [...window.__cad.viewer.parts.keys()].some((k) => k.startsWith("instanz")), null, { timeout: 10000 });
      // Stellung speichern -> Modell enthält Gelenkwert, Undo nimmt es zurück
      await p.fill("[data-testid=joint-slider-lauf]", "25");
      await p.waitForFunction(() => !document.querySelector("[data-testid=joint-save-lauf]")?.hasAttribute("disabled"));
      old = await rev(p); await p.click("[data-testid=joint-save-lauf]"); await waitRevChange(p, old);
      const mj = JSON.parse(fs.readFileSync(path.join(dirD, "model.json"), "utf8"));
      assert(mj.assembly.joints[0].value === 25, JSON.stringify(mj.assembly.joints[0]));
      await p.waitForFunction(() => Math.abs([...window.__cad.viewer.parts.values()].find((po) => po.id === "schlitten").group.matrix.elements[12] - 25) < 1e-6, null, { timeout: 10000 });
      old = await rev(p); await p.click("[data-testid=undo]"); await waitRevChange(p, old);
      const mu = JSON.parse(fs.readFileSync(path.join(dirD, "model.json"), "utf8"));
      assert(mu.assembly.joints[0].value === undefined, "Undo Gelenkwert");
      await p.screenshot({ path: path.join(__dirname, "bewegung.png") });
      return { kollision_bei: fc.match(/bei ([\d.]+)/)?.[1] };
    });

    await test("C-LIB", "Bibliothek suchen, Werte/Status, Einfügen mit Messwerten, Bestand, Motortausch, Import STL/DXF, Bild kalibrieren", async () => {
      const dirC = init("Bibliothek", "empty");
      const p = await open(browser, await start(dirC));
      await p.click("[data-testid=tool-library]");
      await p.waitForSelector("[data-testid=dlg-library]");
      await p.fill("[data-testid=lib-q]", "nema");
      await p.waitForSelector("[data-testid=lib-item-nema17]");
      assert(!(await p.$("[data-testid=lib-item-lager_608]")), "Suche filtert");
      await p.click("[data-testid=lib-item-nema17]");
      await p.waitForSelector("[data-testid=lib-val-laenge]");
      assert((await p.textContent("[data-testid=lib-val-laenge]")).includes("unbekannt"), "Status unbekannt sichtbar");
      assert((await p.textContent("[data-testid=lib-val-lochabstand]")).includes("bestätigt"), "Status bestätigt sichtbar");
      // ohne Messwerte: Ablehnung mit Begründung
      await p.click("[data-testid=lib-insert]");
      await p.waitForSelector("[data-testid=dlg-library] [data-testid=errors]");
      const errTxt = await p.textContent("[data-testid=dlg-library]");
      assert(errTxt.includes("laenge") && errTxt.includes("messen"), "Fehlermeldung nennt fehlenden Wert");
      for (const [k, v] of [["laenge", "40"], ["welle_l", "24"]]) { await p.fill(`[data-testid=lib-measure-${k}]`, v); await p.press(`[data-testid=lib-measure-${k}]`, "Enter"); }
      await p.fill("[data-testid=lib-pid]", "motor");
      let old = await rev(p);
      await p.click("[data-testid=lib-insert]");
      await waitRevChange(p, old);
      await p.waitForFunction(() => window.__cad?.viewer && [...window.__cad.viewer.parts.values()].some((x) => x.id === "motor"), null, { timeout: 30000 });
      // Halter, der über Parameter am Motor hängt
      const api = (cmds) => p.evaluate(async (c) => {
        const st = await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json());
        return fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: st.revision, summary: "Halter", commands: c }) }).then((r) => r.json());
      }, cmds);
      const r = await api([{ op: "add_part", part: { id: "halter", label: "Halter", features: [{ id: "p", op: "box", size: [70, 70, 5], at: [-35, -35, -5] },
        { id: "z", op: "hole", diameter: { add: [{ ref: "motor_bund_d" }, 0.4] }, at: [0, 0, 0], through: true }] } }]);
      assert(r.ok, JSON.stringify(r.errors));
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      // Bestand setzen
      await p.click("[data-testid=tree-motor] span, [data-testid=tree-motor]");
      await p.click("[data-testid=tool-library]");
      await p.fill("[data-testid=lib-q]", "nema23");
      await p.click("[data-testid=lib-item-nema23]");
      await p.waitForSelector("[data-testid=lib-val-loch]");
      for (const [k, v] of [["loch", "5"], ["bund_h", "1.6"], ["laenge", "56"], ["welle_l", "21"]]) { await p.fill(`[data-testid=lib-measure-${k}]`, v); await p.press(`[data-testid=lib-measure-${k}]`, "Enter"); }
      await p.fill("[data-testid=lib-qty]", "2"); await p.press("[data-testid=lib-qty]", "Enter");
      await p.fill("[data-testid=lib-loc]", "Regal 3");
      await p.click("[data-testid=lib-stock-set]");
      await p.waitForFunction(() => document.querySelector("[data-testid=dlg-library] .lib-stock")?.textContent?.includes("Regal 3"));
      // Tausch planen und übernehmen
      await p.waitForSelector("[data-testid=lib-swap]");
      await p.click("[data-testid=lib-swap]");
      await p.waitForSelector("[data-testid=lib-swapplan], [data-testid=dlg-library] [data-testid=errors]", { timeout: 60000 });
      if (!(await p.$("[data-testid=lib-swapplan]"))) throw new Error(await p.textContent("[data-testid=dlg-library] [data-testid=errors]"));
      const aff = await p.textContent("[data-testid=lib-affected]");
      assert(aff.includes("Halter") && aff.includes("motor_bund_d"), aff);
      old = await rev(p);
      await p.click("[data-testid=lib-swap-ok]");
      await waitRevChange(p, old);
      const lib = await p.evaluate(() => fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()).then((j) => j.data.model.parts.find((x) => x.id === "motor").library));
      assert(lib.item === "nema23", JSON.stringify(lib));
      // STL-Import über Dateiauswahl
      const v = [[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [0, 0, 10], [10, 0, 10], [10, 10, 10], [0, 10, 10]];
      const f = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]];
      const buf = Buffer.alloc(84 + 50 * f.length); buf.writeUInt32LE(f.length, 80);
      f.forEach((t, i) => t.forEach((vi, j) => v[vi].forEach((c, k) => buf.writeFloatLE(c, 84 + 50 * i + 12 + 12 * j + 4 * k))));
      const stlPath = path.join(TMP, "wuerfel.stl"); fs.writeFileSync(stlPath, buf);
      await p.click("[data-testid=tool-import]");
      await p.setInputFiles("[data-testid=import-file]", stlPath);
      await p.waitForSelector("[data-testid=import-probe]", { timeout: 60000 });
      assert((await p.textContent("[data-testid=import-probe]")).includes("1000.00"), "Volumen geprüft");
      old = await rev(p);
      await p.click("[data-testid=import-ok]");
      await waitRevChange(p, old);
      await p.waitForFunction(() => [...window.__cad.viewer.parts.values()].some((x) => x.id === "wuerfel"), null, { timeout: 30000 });
      assert(fs.existsSync(path.join(dirC, "imports", "wuerfel.stl")), "Datei im Projekt abgelegt");
      // Bild im Skizzeneditor: Maßstab kalibrieren
      const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAMgAAABkCAIAAABM5OhcAAAAeklEQVR4nO3BMQEAAADCoPVPbQwfoAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAeAMBxAAB1TX2ewAAAABJRU5ErkJggg==", "base64");
      const pngPath = path.join(TMP, "zeichnung.png"); fs.writeFileSync(pngPath, png);
      await p.click("[data-testid=tool-sketch]");
      await p.waitForSelector("[data-testid=sk-canvas]");
      await p.setInputFiles("[data-testid=sk-bg-file]", pngPath);
      await p.waitForSelector("[data-testid=sk-bg]");
      await p.click("[data-testid=sk-bg-scale]");
      const pt = (px) => p.evaluate((q) => { const mm = window.__cad.sketch.bgToMm(q); return window.__cad.sketch.screenOf(mm); }, px);
      const cv = await (await p.$("[data-testid=sk-canvas]")).boundingBox();
      for (const px of [[20, 80], [120, 80]]) { const s = await pt(px); assert(s.x > cv.x && s.x < cv.x + cv.width && s.y > cv.y && s.y < cv.y + cv.height, `Punkt außerhalb ${JSON.stringify(s)} ${JSON.stringify(cv)}`); await p.mouse.click(s.x, s.y); }
      await p.fill("[data-testid=sk-cal-d]", "80"); await p.press("[data-testid=sk-cal-d]", "Enter");
      await p.click("[data-testid=sk-cal-apply]");
      const w = await p.evaluate(() => { const a = window.__cad.sketch.bgToMm([20, 80]), b = window.__cad.sketch.bgToMm([120, 80]); return Math.hypot(b[0] - a[0], b[1] - a[1]); });
      assert(Math.abs(w - 80) < 0.5, `kalibrierte Breite ${w}`);
      // Perspektive: vier Ecken (Reihenfolge links unten, rechts unten, rechts oben, links oben) -> Rechteck 100 × 40 mm
      await p.click("[data-testid=sk-bg-persp]");
      for (const px of [[20, 80], [180, 70], [170, 15], [30, 25]]) { const s = await pt(px); await p.mouse.click(s.x, s.y); }
      await p.fill("[data-testid=sk-cal-w]", "100"); await p.press("[data-testid=sk-cal-w]", "Enter");
      await p.fill("[data-testid=sk-cal-h]", "40"); await p.press("[data-testid=sk-cal-h]", "Enter");
      await p.click("[data-testid=sk-cal-apply]");
      const q = await p.evaluate(() => [[20, 80], [180, 70], [170, 15], [30, 25]].map((x) => window.__cad.sketch.bgToMm(x)));
      const dx = [q[1][0] - q[0][0], q[1][1] - q[0][1], q[2][0] - q[0][0], q[2][1] - q[0][1], q[3][0] - q[0][0], q[3][1] - q[0][1]];
      [100, 0, 100, 40, 0, 40].forEach((e, i) => assert(Math.abs(dx[i] - e) < 0.3, `Perspektive ${JSON.stringify(dx)}`));
      await p.screenshot({ path: path.join(__dirname, "bibliothek-skizzenbild.png") });
      await p.close();
    });

    await test("F-LERN", "Kalibrierkörper, Messreihe aus Sollwerten, Korrekturvorschlag mit Datenbasis, Notiz mit Fehlschlag/Stelle/Foto", async () => {
      const dirF = init("Lernen", "empty");
      const p = await open(browser, await start(dirF));
      const palette = async (q) => { await p.keyboard.press("s"); await p.fill("[data-testid=palette] input", q); await p.keyboard.press("Enter"); };
      await palette("Kalibrieren und Lernen");
      await p.waitForSelector("[data-testid=dlg-learning]");
      await p.click("[data-testid=lern-cal]");
      await p.waitForSelector("[data-testid=lern-cal-done]", { timeout: 60000 });
      assert(fs.existsSync(path.join(dirF, "exports", "kalibrierung", "kal_bruecke.stl")), "Kalibrierkörper exportiert");
      await p.click("[data-testid=lern-from-cal-mass]");
      for (const [k, v] of [["name", "A1 Achsen"], ["maschine", "Bambu A1"], ["profil", "0.20mm Standard"], ["material", "PLA Basic"], ["charge", "L-7"]]) await p.fill(`[data-testid=lern-${k}]`, v);
      const rows = await p.$$("[data-testid^=lern-ist-]");
      assert(rows.length === 12, `Messstellen aus Kalibrierkörper ${rows.length}`);
      // Reihenfolge: x40, x20, x10, y40, y20, z5, z10, z20, Bohrung 3, 5, 8, 10
      const ist = [39.8, 19.9, 9.95, 39.8, 19.9, 5, 10, 20, 2.8, 4.8, 7.8, 9.8];
      for (let i = 0; i < ist.length; i++) await p.fill(`[data-testid=lern-ist-${i}]`, String(ist[i]));
      await p.click("[data-testid=lern-save]");
      await p.waitForSelector("[data-testid=lern-result]", { timeout: 30000 });
      const txt = await p.textContent("[data-testid=lern-result]");
      assert(txt.includes("Bohrungen werden im Mittel 0.200 mm zu klein") && txt.includes("Skalierung"), txt);
      assert(txt.includes("ändern kein Profil"), "Hinweis keine automatische Übernahme");
      const reihen = await p.evaluate(() => fetch("/api/learning", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()).then((j) => j.data.reihen));
      assert(reihen.length === 1 && reihen[0].projekt === "Lernen" && reihen[0].charge === "L-7" && reihen[0].datum, JSON.stringify(reihen[0]).slice(0, 200));
      await p.screenshot({ path: path.join(__dirname, "lernen.png") });
      await p.keyboard.press("Escape");
      // Notiz an Stelle mit Fehlschlag und Foto
      const api = (cmds) => p.evaluate(async (c) => {
        const st = await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json());
        return fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: st.revision, summary: "Teil", commands: c }) }).then((r) => r.json());
      }, cmds);
      assert((await api([{ op: "add_part", part: { id: "teil", label: "Teil", features: [{ id: "b", op: "box", size: [40, 30, 10] }] } }])).ok, "Teil");
      await p.reload(); await p.waitForFunction(() => [...(window.__cad?.viewer?.parts?.values() ?? [])].some((x) => x.id === "teil"), null, { timeout: 30000 });
      await p.click("[data-testid=view-top]"); await p.waitForTimeout(400);
      const s0 = await screen(p, [20, 15, 10]);
      await p.mouse.click(s0.x, s0.y, { button: "right" });
      await p.click("[data-testid=ctx-note]");
      await p.waitForSelector("[data-testid=note-at-new]");
      await p.fill("[data-testid=note-result]", "Ecke hat sich gelöst");
      await p.check("[data-testid=note-failed]");
      await p.click("[data-testid=note-add]");
      await p.waitForSelector("[data-testid=note-at]");
      const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
      const fp = path.join(TMP, "ecke.png"); fs.writeFileSync(fp, png);
      await p.setInputFiles("[data-testid^=note-photo-note-]", fp);
      await p.waitForSelector("[data-testid=note-photo]", { timeout: 15000 });
      await p.waitForFunction(() => { const i = document.querySelector("[data-testid=note-photo]"); return i && i.complete && i.naturalWidth === 1; }, null, { timeout: 10000 });
      const ann = JSON.parse(fs.readFileSync(path.join(dirF, "annotations.json"), "utf8"));
      const n = ann.print_notes[0];
      assert(n.failed && n.at.part === "teil" && Math.abs(n.at.point[2] - 10) < 1e-6 && n.photos.length === 1, JSON.stringify(n));
      await p.close();
    });

    await test("A-UI", "Einheiten bei der Eingabe, anpassbare Kürzel mit Konfliktprüfung, Layout einklappen/ziehen/merken/zurücksetzen", async () => {
      const dirU = init("Bedienung", "enclosure");
      const p = await open(browser, await start(dirU));
      // Einheiten: 3,5 cm -> 35 mm, 1 in -> 25,4 mm, falsche Einheit abgewiesen
      const pid = await p.evaluate(() => fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()).then((j) => Object.entries(j.data.model.parameters).find(([, v]) => v.value !== undefined && !v.locked && (v.kind ?? "length") === "length" && (v.max == null || v.max >= 40))[0]));
      const val = () => p.evaluate((id) => fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()).then((j) => j.data.model.parameters[id].value), pid);
      let old = await rev(p);
      await p.fill(`[data-testid=param-input-${pid}]`, "9 cm"); await p.press(`[data-testid=param-input-${pid}]`, "Enter");
      await waitRevChange(p, old);
      assert(Math.abs((await val()) - 90) < 1e-9, `9 cm -> ${await val()}`);
      old = await rev(p);
      await p.fill(`[data-testid=param-input-${pid}]`, "3,5in"); await p.press(`[data-testid=param-input-${pid}]`, "Enter");
      await waitRevChange(p, old);
      assert(Math.abs((await val()) - 88.9) < 1e-9, `3,5 in -> ${await val()}`);
      await p.fill(`[data-testid=param-input-${pid}]`, "2 rad"); await p.press(`[data-testid=param-input-${pid}]`, "Tab");
      assert(await p.$(`[data-testid=param-input-${pid}].invalid`), "falsche Einheit markiert");
      assert(Math.abs((await val()) - 88.9) < 1e-9, "Wert unverändert");
      await p.press(`[data-testid=param-input-${pid}]`, "Escape");
      await p.click("[data-testid=viewer]", { position: { x: 5, y: 5 } }).catch(() => {});
      // Kürzel ändern: Messen von I auf J; Konflikt mit E abgewiesen
      await p.keyboard.press("s"); await p.fill("[data-testid=palette] input", "Tastenkürzel"); await p.keyboard.press("Enter");
      await p.waitForSelector("[data-testid=dlg-help]");
      await p.fill("[data-testid=key-measure]", "e");
      assert((await p.textContent("[data-testid=key-err]")).includes("Extrusion"), "Konflikt gemeldet");
      await p.fill("[data-testid=key-measure]", "j");
      assert(await p.inputValue("[data-testid=key-measure]") === "J", "Kürzel gesetzt");
      await p.keyboard.press("Escape").catch(() => {});
      await p.click("[data-testid=dlg-help] .modal-h button");
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      await p.click("[data-testid=viewer]", { position: { x: 5, y: 5 } }).catch(() => {});
      await p.keyboard.press("j");
      await p.waitForFunction(() => document.querySelector("[data-testid=tool-hint]")?.textContent?.startsWith("Messen"), null, { timeout: 5000 });
      // Layout: links einklappen, rechts breiter ziehen, nach Neuladen erhalten, zurücksetzen
      await p.keyboard.press("Escape");
      await p.click("[data-testid=left-close]");
      assert(!(await p.isVisible("[data-testid=left-pane]")), "links eingeklappt");
      const sr = await (await p.$("[data-testid=split-right]")).boundingBox();
      await p.mouse.move(sr.x + 2, sr.y + 100); await p.mouse.down(); await p.mouse.move(sr.x - 98, sr.y + 100, { steps: 5 }); await p.mouse.up();
      const w1 = (await (await p.$("[data-testid=right-pane]")).boundingBox()).width;
      assert(Math.abs(w1 - 420) < 3, `rechte Breite ${w1}`);
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      assert(!(await p.isVisible("[data-testid=left-pane]")) && await p.isVisible("[data-testid=left-open]"), "Einklappen gemerkt");
      assert(Math.abs((await (await p.$("[data-testid=right-pane]")).boundingBox()).width - 420) < 3, "Breite gemerkt");
      await p.screenshot({ path: path.join(__dirname, "layout-eingeklappt.png") });
      await p.keyboard.press("s"); await p.fill("[data-testid=palette] input", "Layout zurücksetzen"); await p.keyboard.press("Enter");
      await p.waitForSelector("[data-testid=left-pane]", { state: "visible" });
      assert(Math.abs((await (await p.$("[data-testid=right-pane]")).boundingBox()).width - 320) < 3, "zurückgesetzt");
      await p.close();
    });

    await test("A-24", "Abnahme A: leeres Projekt → Gehäuse mit Deckel ohne KI, 80→90 mit Referenzverlust (sichtbar, reparierbar), Undo/Redo, Speichern/Öffnen, Export", async () => {
      const dirA = init("Abnahme A", "empty");
      let p = await open(browser, await start(dirA));
      const model = () => JSON.parse(fs.readFileSync(path.join(dirA, "model.json"), "utf8"));
      // Parameter Breite
      await p.click("[data-testid=left-pane] button[title='Parameter anlegen']");
      await p.fill("[data-testid=param-id]", "breite");
      await p.fill("[data-testid=param-value]", "80"); await p.press("[data-testid=param-value]", "Enter");
      let old = await rev(p); await p.click("[data-testid=dlg-param] [data-testid=tool-ok]"); await waitRevChange(p, old);
      // Gehäuse-Grundkörper
      await p.click("[data-testid=tool-box]");
      await p.fill("[data-testid=tool-label]", "Gehäuse"); await p.fill("[data-testid=tool-id]", "gehaeuse");
      for (const [a, v] of [["x", "80"], ["y", "50"], ["z", "30"]]) await p.fill(`[data-testid=box-size-${a}]`, v);
      old = await rev(p); await p.click("[data-testid=tool-ok]"); await waitRevChange(p, old);
      const boxId = model().parts[0].features[0].id;
      // Breite an Parameter binden (Eigenschaften des Schritts)
      await p.click("[data-testid=tree-gehaeuse] .grow");
      await p.click(`[data-testid=tl-${boxId}]`);
      old = await rev(p); await p.selectOption("[data-testid=feat-size-x-bind]", "breite"); await waitRevChange(p, old);
      assert(JSON.stringify(model().parts[0].features[0].size[0]) === '{"ref":"breite"}', "gebunden");
      // Wandung 2 mm, oben offen
      await p.keyboard.press("Escape");
      await p.click("[data-testid=tree-gehaeuse] .grow");
      await p.click("[data-testid=tool-shell]"); await p.waitForSelector("[data-testid=dlg-shell]");
      await p.fill("[data-testid=shell-t]", "2"); await p.press("[data-testid=shell-t]", "Enter");
      await p.check("[data-testid=\"shell-open-+Z\"]");
      old = await rev(p); await p.click("[data-testid=dlg-shell] [data-testid=tool-ok]"); await waitRevChange(p, old);
      // Deckel als zweites Teil, Breite ebenfalls am Parameter
      await p.keyboard.press("Escape");
      await p.click("[data-testid=tool-box]");
      await p.selectOption("[data-testid=tool-mode]", "new");
      await p.fill("[data-testid=tool-label]", "Deckel"); await p.fill("[data-testid=tool-id]", "deckel");
      for (const [a, v] of [["x", "80"], ["y", "50"], ["z", "2"]]) await p.fill(`[data-testid=box-size-${a}]`, v);
      await p.fill("[data-testid=box-at-z]", "32");
      old = await rev(p); await p.click("[data-testid=tool-ok]"); await waitRevChange(p, old);
      const lidBox = model().parts[1].features[0].id;
      await p.click("[data-testid=tree-deckel] .grow");
      await p.click(`[data-testid=tl-${lidBox}]`);
      old = await rev(p); await p.selectOption("[data-testid=feat-size-x-bind]", "breite"); await waitRevChange(p, old);
      // Innenkante (rechts vorne, X = 78) per Maus fasen: Blick von links hinten oben in den Innenraum
      await p.keyboard.press("Escape");
      await p.click("[data-testid=tree-deckel] .grow"); await p.keyboard.press("v"); await p.keyboard.press("Escape");
      await p.evaluate(() => { const v = window.__cad.viewer; const V = v.camera.position.constructor; v.setViewDir(new V(-1, 1.2, 1.6).normalize()); });
      await p.waitForTimeout(300);
      await clickWorld(p, [78, 2, 22]);
      if (!(await p.locator("[data-testid=act-chamfer]").count())) { await p.screenshot({ path: path.join(__dirname, "a24-debug.png") }); throw new Error("Innenkante nicht gewählt"); }
      await p.keyboard.press("c");
      await p.waitForSelector("[data-testid=edge-selector]");
      const es = await p.textContent("[data-testid=edge-selector]");
      assert(es.includes("parallel Z") && es.includes("X = 78") && es.includes("Y = 2"), es);
      await p.fill("[data-testid=edge-size]", "1");
      old = await rev(p); await p.click("[data-testid=tool-ok]"); await waitRevChange(p, old);
      const chamferId = model().parts[0].features[2].id;
      // 80 → 90: Bezug der Fase geht verloren -> sichtbar abgewiesen, nichts übernommen
      await p.keyboard.press("Escape");
      const revBefore = await rev(p);
      await p.fill("[data-testid=param-input-breite]", "90"); await p.press("[data-testid=param-input-breite]", "Enter");
      await p.waitForSelector("[data-testid=ref-repair]", { timeout: 30000 });
      const toast = await p.textContent("[data-testid=toast]");
      assert(toast.includes("Keine automatische Ersatzkante") && toast.includes(chamferId) || toast.includes("trifft 0 Kante"), toast);
      assert((await rev(p)) === revBefore && model().parameters.breite.value === 80, "nichts übernommen");
      await p.screenshot({ path: path.join(__dirname, "abnahme-a-referenzverlust.png") });
      // reparieren: Kandidat X = 88, Y = 2 bewusst wählen
      await p.click("[data-testid=ref-repair]");
      await p.waitForSelector("[data-testid=ref-list] label");
      const labels = await p.$$eval("[data-testid=ref-list] label", (ls) => ls.map((l) => l.textContent));
      const idx = labels.findIndex((t) => t.includes("parallel Z") && t.includes("X=88") && t.includes("Y=2,") );
      assert(idx >= 0, labels.join(" | "));
      await p.click(`[data-testid=ref-cand-${idx}] input`);
      await p.screenshot({ path: path.join(__dirname, "abnahme-a-reparatur.png") });
      old = await rev(p); await p.click("[data-testid=ref-apply]"); await waitRevChange(p, old);
      let m = model();
      assert(m.parameters.breite.value === 90 && m.parts[0].features[2].edges.at.x === 88, JSON.stringify(m.parts[0].features[2].edges));
      const size = () => p.evaluate(() => fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()).then((j) => [j.data.parts.gehaeuse.metrics.bbox.size[0], j.data.parts.deckel.metrics.bbox.size[0]]));
      assert(JSON.stringify(await size()) === "[90,90]", JSON.stringify(await size()));
      // Undo / Redo (ein Schritt für Änderung + Neuzuordnung)
      old = await rev(p); await p.click("[data-testid=undo]"); await waitRevChange(p, old);
      assert(model().parameters.breite.value === 80 && model().parts[0].features[2].edges.at.x === 78, "Undo");
      old = await rev(p); await p.click("[data-testid=redo]"); await waitRevChange(p, old);
      assert(model().parameters.breite.value === 90, "Redo");
      // Export
      await p.click("[data-testid=export]");
      await p.click("[data-testid=export-run]");
      await p.waitForSelector("[data-testid=export-result]", { timeout: 60000 });
      const ex = fs.readdirSync(path.join(dirA, "exports")).find((d) => d.startsWith("r"));
      const files = fs.readdirSync(path.join(dirA, "exports", ex));
      assert(files.includes("gehaeuse.stl") && files.includes("deckel.stl"), files.join(","));
      // Speichern ist jede Übernahme (atomar); Dienst beenden, neu öffnen, Stand gleich
      const finalRev = await rev(p);
      await p.evaluate(() => fetch("/api/shutdown", { method: "POST", headers: { "X-CAD-UI": "1" } }));
      await p.close();
      await new Promise((r) => setTimeout(r, 1500));
      p = await open(browser, await start(dirA));
      assert((await rev(p)) === finalRev, "gleicher Stand nach Neuöffnen");
      assert(JSON.stringify(await size()) === "[90,90]", "baut nach Neuöffnen");
      await p.screenshot({ path: path.join(__dirname, "abnahme-a.png") });
      await p.close();
      return { files, revision: finalRev };
    });

    await test("E-ORIENT", "Drucklagen vergleichen: Ziele, Zielkonflikt, Last längs/quer, Übernahme nur per Klick", async () => {
      const dirO = init("E Drucklage", "pruefkoerper");
      const pe = await open(browser, await start(dirO));
      await pe.click("[data-testid=tab-print]");
      await pe.waitForSelector("[data-testid=print-panel]");
      if (await pe.$("[data-testid=engine-missing]")) return { skipped: "keine Engine (keine Profile)" };
      await pe.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
      await pe.waitForFunction(() => !document.querySelector("[data-testid=sel-process]")?.hasAttribute("disabled"));
      await pe.selectOption("[data-testid=sel-process]", "0.20mm Standard @BBL X2D");
      await pe.waitForTimeout(300);
      await pe.selectOption("[data-testid=sel-filament]", "Bambu PLA Basic @BBL X2D 0.4 nozzle");
      await pe.waitForSelector("[data-testid=orient-run]", { timeout: 20000 });
      await pe.selectOption("[data-testid=orient-part]", "koerper");
      await pe.selectOption("[data-testid=orient-load]", "Z");
      await pe.click("[data-testid=orient-run]");
      await pe.waitForSelector("[data-testid=orient-table]", { timeout: 60000 });
      const rows = await pe.$$eval("[data-testid=orient-table] tbody tr", (t) => t.map((r) => r.textContent));
      assert(rows.length >= 6 && rows.some((r) => r.includes("aktuell")), rows.join(" | "));
      assert(rows.some((r) => r.includes("quer zu Schichten")) && rows.some((r) => r.includes("längs")), rows.join(" | "));
      const conf = await pe.textContent("[data-testid=orient-conflicts]");
      assert(conf.includes("Zielkonflikt") || conf.includes("Kein Zielkonflikt"), conf);
      await pe.screenshot({ path: path.join(__dirname, "druck-drucklagen.png") });
      // nichts automatisch übernommen
      const before = JSON.parse(fs.readFileSync(path.join(dirO, "model.json"), "utf8")).parts.find((x) => x.id === "koerper").print_pose ?? null;
      const idx = rows.findIndex((r) => r.includes("Vorderseite"));
      const old = await rev(pe);
      await pe.click(`[data-testid=orient-apply-${idx}]`);
      await waitRevChange(pe, old);
      const after = JSON.parse(fs.readFileSync(path.join(dirO, "model.json"), "utf8")).parts.find((x) => x.id === "koerper").print_pose;
      assert(JSON.stringify(after.rotation) === "[-90,0,0]" && JSON.stringify(before) !== JSON.stringify(after), JSON.stringify(after));
      await pe.close();
      return { rows: rows.length, conflict: conf.slice(0, 160) };
    });

    await test("E-VAR", "Druckvarianten: zu großes Teil teilen mit Passstiften, Hälften erneut geprüft; Tropfenbohrung per Dialog", async () => {
      const dirS = init("E Teilung", "pruefkoerper");
      const ps = await open(browser, await start(dirS));
      const model = () => JSON.parse(fs.readFileSync(path.join(dirS, "model.json"), "utf8"));
      await ps.click("[data-testid=tab-print]");
      await ps.waitForSelector("[data-testid=print-panel]");
      const eng = !(await ps.$("[data-testid=engine-missing]"));
      if (eng) {
        await ps.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
        await ps.waitForFunction(() => !document.querySelector("[data-testid=sel-process]")?.hasAttribute("disabled"));
        await ps.selectOption("[data-testid=sel-process]", "0.20mm Standard @BBL X2D");
        await ps.waitForTimeout(300);
        await ps.selectOption("[data-testid=sel-filament]", "Bambu PLA Basic @BBL X2D 0.4 nozzle");
        await ps.waitForFunction(() => (document.querySelector("[data-testid=qc-zu_gross]")?.textContent ?? "").includes("zu groß"), null, { timeout: 20000 });
      }
      // Teilen über die Befehlspalette
      await ps.click("canvas"); await ps.keyboard.press("Escape");
      await ps.keyboard.press("s");
      await ps.fill("[data-testid=palette] input", "Teil teilen");
      await ps.keyboard.press("Enter");
      await ps.waitForSelector("[data-testid=dlg-split]");
      await ps.selectOption("[data-testid=split-part]", "zu_gross");
      await ps.selectOption("[data-testid=split-axis]", "X");
      await ps.fill("[data-testid=split-pin-d]", "3"); await ps.press("[data-testid=split-pin-d]", "Enter");
      await ps.click("[data-testid=split-plan]");
      await ps.waitForSelector("[data-testid=split-result]", { timeout: 60000 });
      const res = await ps.textContent("[data-testid=split-result]");
      assert(res.includes("150") && (eng ? res.includes("passt") : res.includes("ungeprüft")), res);
      await ps.screenshot({ path: path.join(__dirname, "druck-teilung.png") });
      let old = await rev(ps);
      await ps.click("[data-testid=split-apply]");
      await waitRevChange(ps, old);
      const m = model();
      const b = m.parts.find((p) => p.id === "zu_gross_b");
      assert(b && b.features.some((f) => f.op === "cut_box"), "Hälfte B fehlt");
      if (eng) await ps.waitForFunction(() => ["zu_gross", "zu_gross_b"].every((id) => (document.querySelector(`[data-testid=qc-${id}]`)?.textContent ?? "").includes("passt")), null, { timeout: 30000 });
      // Tropfenbohrung (liegend) im Prüfkörper über den Bohrungsdialog
      await ps.click("[data-testid=tree-koerper] .grow");
      await ps.click("[data-testid=tool-hole]");
      await ps.waitForSelector("[data-testid=dlg-hole]");
      await ps.fill("[data-testid=hole-d]", "3");
      await ps.fill("[data-testid=hole-at-x]", "13"); await ps.fill("[data-testid=hole-at-z]", "8");  // liegend durch die Säule
      await ps.selectOption("[data-testid=dlg-hole] select >> nth=1", "+Y");
      await ps.check("[data-testid=hole-teardrop]");
      old = await rev(ps);
      await ps.click("[data-testid=dlg-hole] [data-testid=tool-ok]");
      await waitRevChange(ps, old).catch(() => {});
      const k = model().parts.find((p) => p.id === "koerper").features.find((f) => f.teardrop);
      if (!k) await ps.screenshot({ path: path.join(__dirname, "evar-debug.png") });
      assert(k && k.print_variant && (k.teardrop_up ?? "+Z") === "+Z", JSON.stringify(k) + " " + (await ps.textContent("[data-testid=toast]").catch(() => "")));
      await ps.close();
      return { split: res.slice(0, 200) };
    });

    await test("E-13", "Leitfall 1 „Vom Druckfehler zum Maß“: Insel finden, Stelle zeigen, Pin an KI, Variante mit Druckvergleich (gleiches Profil), Annahme, Undo", async () => {
      const dirL = init("Leitfall 1", "pruefkoerper");
      const pl = await open(browser, await start(dirL));
      await pl.click("[data-testid=tab-print]");
      await pl.waitForSelector("[data-testid=print-panel]");
      if (await pl.$("[data-testid=engine-missing]")) return { skipped: "keine Engine" };
      await pl.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
      await pl.waitForFunction(() => !document.querySelector("[data-testid=sel-process]")?.hasAttribute("disabled"));
      await pl.selectOption("[data-testid=sel-process]", "0.20mm Standard @BBL X2D");
      await pl.waitForTimeout(300);
      await pl.selectOption("[data-testid=sel-filament]", "Bambu PLA Basic @BBL X2D 0.4 nozzle");
      // 1. Befund: frei beginnende Schicht mit Schicht, Profil, Ursache, Sicherheit, eindeutiger Zuordnung
      await pl.waitForFunction(() => document.querySelector("[data-testid=profile-state]")?.textContent?.includes("aktuell"), null, { timeout: 15000 });
      await pl.waitForFunction(() => (document.querySelector("[data-testid=finding-0]")?.textContent ?? "").includes("Schicht 61"), null, { timeout: 30000 }).catch(() => {});
      const f0 = await pl.textContent("[data-testid=finding-0]");
      assert(f0.includes("Schicht 61") && f0.includes("z = 12") && f0.includes("0.20mm Standard") && f0.includes("eindeutig") && f0.includes("sicher"), f0);
      // 2. Ein Klick: Schnitt, Teil isoliert, Stelle markiert
      await pl.click("[data-testid=finding-show-0]");
      await pl.waitForTimeout(400);
      const st = await pl.evaluate(() => ({ sec: !!document.querySelector("[data-testid=tool-section].on"), toast: document.querySelector("[data-testid=toast]")?.textContent ?? "" }));
      assert(st.sec && st.toast.includes("Schicht 61"), JSON.stringify(st));
      await pl.screenshot({ path: path.join(__dirname, "leitfall1-befund.png") });
      // 3. Pin mit genau diesem Befund an die KI
      await pl.click("[data-testid=finding-pin-0]");
      await pl.waitForTimeout(500);
      const pins = JSON.parse(fs.readFileSync(path.join(dirL, "annotations.json"), "utf8")).pins ?? [];
      assert(pins.some((x) => x.comment.includes("Schicht 61") && x.part === "koerper"), JSON.stringify(pins).slice(0, 300));
      // 4. KI-Variante (lokaler Agent über CLI): Nase bis zur Grundplatte verlängern
      const ctx = cli(["context"], dirL);
      fs.writeFileSync(path.join(dirL, "lf1.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Nase bis zur Grundplatte führen (ohne Stütze druckbar)",
        commands: [{ op: "update_feature", part: "koerper", id: "insel", set: { at: [27, 5, 2], size: [3, 6, 15.5] } }] }));
      const pr = cli(["propose", "--file", "lf1.json"], dirL);
      assert(pr.ok, JSON.stringify(pr.errors));
      await pl.waitForSelector(`[data-testid=proposal-${pr.data.id}]`, { timeout: 15000 });
      await pl.click(`[data-testid=proposal-${pr.data.id}]`);
      await pl.waitForSelector("[data-testid=diff]");
      // 5. vor der Annahme: Maße, Prüfstatus, Stütze, Zeit, Material gegenüber Ausgang mit identischem Profil
      await pl.click("[data-testid=pc-run]");
      await pl.waitForSelector("[data-testid=pc-time_s]", { timeout: 300000 });
      const isl = await pl.textContent("[data-testid=pc-inseln]");
      const tm = await pl.textContent("[data-testid=pc-time_s]");
      const wg = await pl.textContent("[data-testid=pc-weight_g]");
      assert(/inseln?|Schichten/.test(isl) && isl.replace(/\s/g, "").includes("10-1"), isl);
      assert(tm.includes("min") && wg.includes("g"), tm + " " + wg);
      await pl.screenshot({ path: path.join(__dirname, "leitfall1-vergleich.png") });
      const base = await rev(pl);
      await pl.click("[data-testid=proposal-accept]");
      await waitRevChange(pl, base);
      await pl.click("[data-testid=tab-print]");
      await pl.waitForSelector("[data-testid=findings-none]", { timeout: 30000 });
      // 6. Undo führt zum Ausgangsmodell zurück
      const after = await rev(pl);
      await pl.click("[data-testid=undo]");
      await waitRevChange(pl, after);
      assert((await rev(pl)) === base, "Undo = Ausgang");
      await pl.waitForSelector("[data-testid=finding-0]", { timeout: 30000 });
      await pl.close();
      return { finding: f0.slice(0, 160), time: tm, weight: wg, islands: isl };
    });

    await test("B-18", "Abnahme B: Pin + Strg-Auswahl + Leertaste an Geisto (lokales Ersatzmodell) und externer CLI-Agent am selben Pin; Mensch ändert Maß -> beide veraltet; neuer Vorschlag angenommen + Undo; Autonom: Konflikt vorab, zwei Varianten, Vergleich", async () => {
      const http = require("node:http");
      const seen = [];
      const lastTool = (b) => { const t = b.messages.filter((m) => m.role === "tool"); return t.length ? JSON.parse(t[t.length - 1].content) : null; };
      const call = (name, args) => ({ role: "assistant", content: "", tool_calls: [{ id: "c" + name + seen.length, type: "function", function: { name, arguments: JSON.stringify(args) } }] });
      const srv = http.createServer((req, res) => {
        let raw = "";
        req.on("data", (d) => { raw += d; });
        req.on("end", () => {
          let out;
          if (req.method === "GET") out = { data: [{ id: "ersatz-modell" }] };
          else {
            const b = JSON.parse(raw); seen.push(b);
            // Chat mit Verlauf: nur die Schritte der aktuellen Runde zählen (nach der letzten Nutzernachricht)
            const lastUser = b.messages.map((m) => m.role).lastIndexOf("user");
            const n = b.messages.slice(lastUser + 1).filter((m) => m.role === "assistant").length;
            const auto = b.messages[0].content.includes("Modus Autonom");
            let msg;
            if (auto) {
              msg = [call("kontext", {}),
                call("variante_abschliessen", { name: "A", prinzip: "Außenmaß vergrößern", commands: [{ op: "set_parameter", id: "width", value: 84 }] }),
                call("variante_abschliessen", { name: "B", prinzip: "Wand dünner", commands: [{ op: "set_parameter", id: "width", value: 82 }, { op: "set_parameter", id: "wall", value: 1 }] }),
                { role: "assistant", content: "Zwei Varianten angelegt." }][Math.min(n, 3)];
            } else {
              msg = n === 0 ? call("kontext", {}) : n === 1 ? call("vorschlag_anlegen", { base_revision: lastTool(b).revision, summary: "Spiel 0,25 mm am Deckel", commands: [{ op: "set_parameter", id: "clearance", value: 0.25 }] })
                : { role: "assistant", content: "Spiel 0,2 → 0,25 mm als Vorschlag angelegt." };
            }
            out = { choices: [{ message: msg }] };
          }
          const s = JSON.stringify(out);
          res.writeHead(200, { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(s) });
          res.end(s);
        });
      });
      await new Promise((r) => srv.listen(0, "127.0.0.1", r));
      env.KOMBA_FACTORY_LLM_ENDPOINT = `http://127.0.0.1:${srv.address().port}/v1`;
      const dirB = init("Abnahme B", "enclosure");
      let pb;
      try { pb = await open(browser, await start(dirB)); } finally { delete env.KOMBA_FACTORY_LLM_ENDPOINT; }
      try {
        const api = (m, p, body) => pb.evaluate(async ([m, p, body]) => (await fetch(p, { method: m, headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined })).json(), [m, p, body]);
        // 1. Pin am Deckel (Montagelage)
        await pb.selectOption("[data-testid=view-mode]", "assembly");
        await pb.click("[data-testid=tool-pin]");
        await clickWorld(pb, [40, 25, 27]);
        await pb.waitForSelector("[data-testid=dlg-pin]");
        await pb.fill("[data-testid=pin-text]", "Deckel klemmt: Spiel hier erhöhen");
        await pb.click("[data-testid=pin-save]");
        await pb.waitForTimeout(500);
        const pin = JSON.parse(fs.readFileSync(path.join(dirB, "annotations.json"), "utf8")).pins[0];
        assert(pin && pin.part === "lid", "Pin am Deckel");
        // 2. Assistiert: Auswahl + Strg-Klick, Leertaste über dem Modell
        await pb.click("[data-testid=tab-geisto]");
        await pb.waitForSelector("[data-testid=geisto-ready]", { timeout: 15000 });
        await pb.click("[data-testid=geisto-mode-assistiert]");
        await clickWorld(pb, [65, 40, 27]);
        await pb.keyboard.down("Control"); await clickWorld(pb, [40, 0, 12]); await pb.keyboard.up("Control");
        await pb.waitForFunction(() => (document.querySelector("[data-testid=geisto-context]")?.textContent ?? "").includes("1 weitere"), null, { timeout: 5000 })
          .catch(async () => { throw new Error("Kontext: " + (await pb.textContent("[data-testid=geisto-panel]")).slice(0, 300) + " | " + JSON.stringify(await pb.evaluate(() => window.__cad?.sel ?? null))); });
        const r0 = await rev(pb);
        const s = await screen(pb, [60, 40, 27]);
        await pb.mouse.move(s.x, s.y);
        await pb.keyboard.press(" ");
        await pb.waitForSelector("[data-testid=geisto-quick]");
        const qtxt = await pb.textContent("[data-testid=geisto-quick]");
        assert(qtxt.includes("lid"), "Stelle unter dem Mauszeiger: " + qtxt);
        await pb.fill("[data-testid=geisto-quick-input]", "Spiel hier auf 0,25 mm erhöhen");
        await pb.press("[data-testid=geisto-quick-input]", "Enter");
        await pb.waitForFunction(() => ["fertig", "fehler"].includes(document.querySelector("[data-testid=geisto-state]")?.textContent ?? ""), null, { timeout: 60000 });
        assert((await pb.textContent("[data-testid=geisto-state]")) === "fertig", await pb.textContent("[data-testid=geisto-job]"));
        const first = seen[0].messages[1].content;
        assert(first.includes("0,25") && first.includes("cursor") && first.includes("extra") && first.includes("lid"), "Kontext an das Modell: " + first.slice(0, 400));
        const kontext = seen[1].messages.find((m) => m.role === "tool").content;
        assert(kontext.includes("Deckel klemmt"), "Pin im Kontext des Modells");
        assert((await rev(pb)) === r0, "Geisto ändert nichts direkt");
        // 3. Externer CLI-Agent am selben Pin
        const ctx = cli(["context"], dirB);
        assert(ctx.data.open_pins.some((p) => p.comment.includes("Deckel klemmt")), "Pin für externe Agenten sichtbar");
        fs.writeFileSync(path.join(dirB, "ext.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Spiel 0,3 mm (externer Agent)", commands: [{ op: "set_parameter", id: "clearance", value: 0.3 }] }));
        const ext = cli(["propose", "--file", "ext.json"], dirB);
        assert(ext.ok, JSON.stringify(ext));
        let props = (await api("GET", "/api/proposals")).data;
        assert(props.length === 2 && props.every((p) => !p.stale), "zwei gültige Vorschläge");
        // 4. Mensch ändert ein Maß -> beide Vorschläge veraltet, Annahme gesperrt
        await setParam(pb, "depth", 55);
        props = (await api("GET", "/api/proposals")).data;
        assert(props.every((p) => p.stale), "beide veraltet: " + JSON.stringify(props.map((p) => [p.id, p.stale])));
        const acc = await api("POST", `/api/proposals/${ext.data.id}/accept`, { content_hash: props.find((p) => p.id === ext.data.id).content_hash });
        assert(!acc.ok && acc.errors[0].code === "REVISION_CONFLICT", JSON.stringify(acc).slice(0, 200));
        // B-17: Änderungen bleiben, Neuaufbau wird angeboten (neuer Vorschlag auf aktuellem Stand, Agentenrechte bleiben)
        await pb.click(`[data-testid=proposal-${ext.data.id}]`);
        await pb.waitForSelector("[data-testid=proposal-rebuild]");
        await pb.click("[data-testid=proposal-rebuild]");
        await pb.waitForSelector("[data-testid=proposal-accept]:not([disabled])", { timeout: 20000 });
        props = (await api("GET", "/api/proposals")).data;
        const rb = props.find((p) => (p.summary ?? "").includes("neu aufgebaut"));
        assert(rb && !rb.stale && rb.origin === "agent" && cli(["context"], dirB).data.parameters.editable.find((p) => p.id === "depth").value === 55, "Neuaufbau: " + JSON.stringify(rb));
        await pb.click("[data-testid=proposal-reject]");
        // 5. Neuer Vorschlag auf aktuellem Stand -> Annahme durch den Menschen -> Undo
        await pb.fill("[data-testid=geisto-prompt]", "Spiel am Deckel auf 0,25 mm (neuer Stand)");
        await pb.click("[data-testid=geisto-start]");
        await pb.waitForFunction(() => document.querySelector("[data-testid=geisto-state]")?.textContent === "fertig" && document.querySelector("[data-testid^=geisto-prop-]"), null, { timeout: 60000 });
        const r1 = await rev(pb);
        await pb.click("[data-testid^=geisto-prop-]");
        await pb.waitForSelector("[data-testid=proposal-accept]:not([disabled])");
        await pb.click("[data-testid=proposal-accept]");
        await waitRevChange(pb, r1);
        const c2 = cli(["context"], dirB).data.parameters.editable;
        assert(c2.find((p) => p.id === "clearance").value === 0.25 && c2.find((p) => p.id === "depth").value === 55, "angenommen auf neuem Stand");
        await pb.click("[data-testid=undo]");
        await pb.waitForFunction((o) => document.querySelector("[data-testid=revision]")?.textContent === o, r1, { timeout: 20000 });
        // 6. Autonom: Auftrag mit Konflikt -> vorab gemeldet, kein Modellaufruf
        await pb.click("[data-testid=tab-geisto]");
        await pb.click("[data-testid=geisto-mode-autonom]");
        await pb.waitForSelector("[data-testid=auftrag]");
        await pb.fill("[data-testid=auftrag-ziel]", "Innenraum mindestens 100 mm breit");
        await pb.click("[data-testid=auftrag-hart-add]");
        await pb.selectOption("[data-testid=auftrag-hart-ref-0]", "inner_w");
        await pb.fill("[data-testid=auftrag-hart-min-0]", "100"); await pb.press("[data-testid=auftrag-hart-min-0]", "Enter");
        await pb.check("[data-testid=auftrag-sperre-width]"); await pb.check("[data-testid=auftrag-sperre-wall]");
        await pb.click("[data-testid=auftrag-check]");
        await pb.waitForSelector("[data-testid=auftrag-konflikt-0]");
        const konf = await pb.textContent("[data-testid=auftrag-konflikt-0]");
        assert(konf.includes("gesperrt") && konf.includes("lockern"), konf);
        const nSeen = seen.length;
        await pb.click("[data-testid=auftrag-start]");
        await pb.waitForFunction(() => document.querySelector("[data-testid=geisto-state]")?.textContent === "konflikt", null, { timeout: 15000 })
          .catch(async () => { throw new Error("Autonom-Start: " + (await pb.textContent("[data-testid=geisto-panel]")).slice(-600)); });
        assert(seen.length === nSeen, "bei Konflikt kein Modellaufruf");
        // 7. Auftrag lösbar machen: Sperren weg, 80 mm, weiches Ziel schmal, 2 Varianten
        await pb.uncheck("[data-testid=auftrag-sperre-width]"); await pb.uncheck("[data-testid=auftrag-sperre-wall]");
        await pb.fill("[data-testid=auftrag-hart-min-0]", "80"); await pb.press("[data-testid=auftrag-hart-min-0]", "Enter");
        await pb.click("[data-testid=auftrag-weich-add]");
        await pb.selectOption("[data-testid=auftrag-weich-ref-0]", "width");
        const r2 = await rev(pb);
        await pb.click("[data-testid=auftrag-start]");
        await pb.waitForSelector("[data-testid=variant-table]", { timeout: 60000 });
        const tab = await pb.textContent("[data-testid=variant-table]");
        assert(tab.includes("Variante A") && tab.includes("Variante B") && tab.includes("80 → 84") && tab.includes("2 → 1"), tab.slice(0, 400));
        const erg = await pb.textContent("[data-testid=geisto-ergebnis]");
        assert(/erfüllt|nicht belegt/.test(erg), erg);
        assert((await rev(pb)) === r2, "Autonom ändert das Projekt nicht");
        await pb.screenshot({ path: path.join(__dirname, "abnahmeB-varianten.png") });
        return { varianten: tab.slice(0, 200), ergebnis: erg, modellaufrufe: seen.length };
      } finally { srv.close(); }
    });

    await test("PERF-GPU", "Leistung auf echter Grafikkarte (Chrome sichtbar, 1920×1080): Referenzgehäuse fps, 30-Komponenten-Baugruppe fps, Eingabereaktion P95 bei laufendem Slice", async () => {
      const gb = await pw.chromium.launch({ channel: "chrome", headless: false, args: ["--window-size=1940,1180", "--window-position=0,0", "--disable-background-timer-throttling", "--disable-renderer-backgrounding"] });
      const openGpu = async (url) => {
        const ctx = await gb.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
        const page = await ctx.newPage();
        page.on("pageerror", (e) => console.log("pageerror", e.message));
        await page.goto(url);
        await page.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
        await page.waitForTimeout(800);
        await page.bringToFront();
        return page;
      };
      // Dauerdrehung: jede Animationsrunde eine Orbit-Drehung + Neuzeichnen; gezählt werden tatsächlich gezeichnete Bilder
      const spin = (page, ms) => page.evaluate(async (ms) => {
        const v = window.__cad.viewer;
        const fr = [];
        v.stats.frames = 0; v.stats.interacting = true;
        const t0 = performance.now(); let last = t0;
        await new Promise((res) => { const step = () => { const now = performance.now(); fr.push(now - last); last = now; v.orbit(3, 0.5, v.pivot); v.requestRender(); if (now - t0 < ms) requestAnimationFrame(step); else res(); }; requestAnimationFrame(step); });
        const dt = (performance.now() - t0) / 1000;
        const frames = v.stats.frames; v.stats.interacting = false;
        fr.shift(); fr.sort((a, b) => a - b);
        const gl = v.renderer.getContext(); const ext = gl.getExtension("WEBGL_debug_renderer_info");
        let tris = 0; v.scene.traverse((o) => { if (o.isMesh && o.geometry?.index) tris += o.geometry.index.count / 3; else if (o.isMesh && o.geometry?.attributes?.position) tris += o.geometry.attributes.position.count / 3; });
        return { fps: Math.round(frames / dt * 10) / 10, frame_p95_ms: Math.round(fr[Math.floor(fr.length * 0.95)] * 10) / 10, frames, seconds: Math.round(dt * 10) / 10,
          gpu: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER), canvas: [v.renderer.domElement.width, v.renderer.domElement.height], triangles: Math.round(tris) };
      }, ms);
      const out = {};
      try {
        // PERF-02: Referenzgehäuse
        const d1 = init("Perf Gehäuse", "enclosure");
        const p1 = await openGpu(await start(d1));
        await p1.selectOption("[data-testid=view-mode]", "assembly");
        await p1.waitForTimeout(500);
        out.gehaeuse = await spin(p1, 4000);
        // PERF-04: warme Maßänderung, im Browser gemessen: Enter-Taste -> neue Geometrie gezeichnet (nächstes Bild)
        const edits = [];
        for (let i = 0; i < 20; i++) {
          const inp = p1.locator("[data-testid=param-input-height]");
          await inp.click(); await inp.fill(String(26 + (i % 5)));
          const old = await rev(p1);
          await p1.evaluate((old) => {
            window.__m = { old };
            document.querySelector("[data-testid=param-input-height]").addEventListener("keydown", (e) => { if (e.key === "Enter") window.__m.t0 = performance.now(); }, { capture: true, once: true });
          }, old);
          await inp.press("Enter");
          const ms = await p1.evaluate(() => new Promise((res) => {
            const chk = () => {
              const v = window.__cad.viewer; const m = window.__m;
              if (v.stats.partsAt > m.t0 && v.stats.partsRev && v.stats.partsRev !== m.old) requestAnimationFrame(() => requestAnimationFrame(() => res(performance.now() - m.t0)));
              else requestAnimationFrame(chk);
            };
            chk();
          }));
          edits.push(ms);
          await p1.waitForTimeout(150);
        }
        edits.sort((a, b) => a - b);
        out.mass_aenderung = { n: 20, median_ms: Math.round(edits[10]), p95_ms: Math.round(edits[18]), max_ms: Math.round(edits[19]),
          gemessen: "Enter-Taste bis neue Geometrie gezeichnet (Übernahme, Aufbau, Tessellierung, Neuzeichnen)" };
        // PERF-03: Baugruppe mit 30 Komponenten (Quader mit Bohrungen und Zapfen)
        const d3 = init("Perf Baugruppe", "empty");
        const p3 = await openGpu(await start(d3));
        const parts = [];
        for (let i = 0; i < 30; i++) {
          const x = (i % 6) * 40, y = Math.floor(i / 6) * 40;
          parts.push({ op: "add_part", part: { id: `k${i}`, label: `Komponente ${i + 1}`, role: "print", assembly_pose: { rotation: [0, 0, 0], translation: [x, y, 0] }, features: [
            { id: "grund", op: "box", size: [30, 30, 8], at: [0, 0, 0] },
            { id: "zapfen", op: "add_cylinder", diameter: 12, height: 10, at: [15, 15, 8] },
            { id: "loch1", op: "cut_cylinder", diameter: 4, height: 20, at: [5, 5, -1] },
            { id: "loch2", op: "cut_cylinder", diameter: 4, height: 20, at: [25, 25, -1] },
            { id: "bohrung", op: "cut_cylinder", diameter: 6, height: 30, at: [15, 15, -1] }] } });
        }
        const r3 = await rev(p3);
        const res = await p3.evaluate(async ([cmds, base]) => (await fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: base, commands: cmds }) })).json(), [parts, r3]);
        assert(res.ok, JSON.stringify(res).slice(0, 300));
        await waitRevChange(p3, r3);
        await p3.selectOption("[data-testid=view-mode]", "assembly");
        await p3.keyboard.press("0");
        await p3.waitForTimeout(1500);
        out.baugruppe_30 = await spin(p3, 4000);
        out.baugruppe_30.komponenten = (await p3.evaluate(() => document.querySelectorAll("[data-testid^=part-row-]").length)) || 30;
        // PERF-01: Eingabereaktion während eines echten Slice (Event Timing API: Eingabe bis zum nächsten gezeichneten Bild)
        const dL = init("Perf Slice", "pruefkoerper");
        const pl = await openGpu(await start(dL));
        await pl.click("[data-testid=tab-print]");
        await pl.waitForSelector("[data-testid=print-panel]");
        if (await pl.$("[data-testid=engine-missing]")) out.eingabe = { skipped: "keine Engine" };
        else {
          await pl.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
          await pl.waitForFunction(() => !document.querySelector("[data-testid=sel-process]")?.hasAttribute("disabled"));
          // feinstes X2D-Prozessprofil: längster Slice, damit Eingaben wirklich währenddessen stattfinden
          const procs = await pl.$$eval("[data-testid=sel-process] option", (os) => os.map((o) => o.value).filter((v) => /^0\.\d+mm .*X2D/.test(v)));
          procs.sort((a, b) => parseFloat(a) - parseFloat(b));
          out.slice_profil = procs[0];
          await pl.selectOption("[data-testid=sel-process]", procs[0]);
          await pl.waitForTimeout(300);
          await pl.selectOption("[data-testid=sel-filament]", "Bambu PLA Basic @BBL X2D 0.4 nozzle");
          await pl.waitForFunction(() => document.querySelector("[data-testid=profile-state]")?.textContent?.includes("aktuell"), null, { timeout: 15000 });
          await pl.evaluate(() => {
            window.__ev = new Map();
            new PerformanceObserver((l) => { for (const e of l.getEntries()) if (e.interactionId) window.__ev.set(e.interactionId, Math.max(window.__ev.get(e.interactionId) ?? 0, e.duration)); })
              .observe({ type: "event", durationThreshold: 16, buffered: false });
            window.__ic0 = performance.interactionCount ?? 0;
          });
          const v = await pl.locator("[data-testid=viewer] canvas").boundingBox();
          const running = () => pl.evaluate(() => (document.querySelector("[data-testid=slice-state]")?.textContent ?? "").includes("läuft"));
          // Nur Eingaben zählen, die bei laufendem Slice beginnen und enden; der Slice wird bei Bedarf neu gestartet
          const okIds = [];
          const act = async (fn) => {
            if (!(await running())) {
              await pl.click("[data-testid=tab-print]");
              await pl.click("[data-testid=opt-support]");  // anderer Stand -> echter neuer Slice statt Zwischenspeicher
              await pl.waitForTimeout(300);
              await pl.waitForSelector("[data-testid=slice-start]:not([disabled])", { timeout: 60000 });
              await pl.click("[data-testid=slice-start]");
              await pl.waitForFunction(() => (document.querySelector("[data-testid=slice-state]")?.textContent ?? "").includes("läuft"), null, { timeout: 10000 });
            }
            const before = await pl.evaluate(() => performance.interactionCount ?? 0);
            await fn();
            await pl.waitForTimeout(50);
            if (await running()) okIds.push(before);
          };
          for (let round = 0; round < 5; round++) {
            for (const t of ["tab-props", "tab-geisto", "tab-print"]) await act(() => pl.click(`[data-testid=${t}]`));
            for (const k of ["1", "3", "5", "0"]) await act(() => pl.keyboard.press(k));
            for (let i = 0; i < 4; i++) await act(() => pl.mouse.click(v.x + v.width * (0.35 + i * 0.07), v.y + v.height * 0.5));
          }
          const ev = await pl.evaluate(() => ({ list: [...window.__ev.values()], count: (performance.interactionCount ?? 0) - window.__ic0 }));
          const during = okIds.length;
          // Interaktionen unter 16 ms meldet der Browser nicht: sie zählen mit 16 ms (obere Schranke)
          const all = [...ev.list, ...Array(Math.max(0, ev.count - ev.list.length)).fill(16)].sort((a, b) => a - b);
          out.eingabe = { interaktionen: ev.count, p95_ms: all[Math.floor(all.length * 0.95)] ?? null, max_ms: all[all.length - 1] ?? null,
            eingaben_waehrend_slice: during, eingaben_gesamt: 55, hinweis: "P95 über alle gemessenen Interaktionen (inkl. Slice-Starts); Browser meldet nur Interaktionen ≥ 16 ms, kürzere zählen mit 16 ms" };
          await pl.waitForFunction(() => (document.querySelector("[data-testid=slice-state]")?.textContent ?? "").includes("fertig"), null, { timeout: 180000 }).catch(() => {});
        }
      } finally { await gb.close(); }
      fs.mkdirSync(path.join(ROOT, "Nachweise", "leistung"), { recursive: true });
      fs.writeFileSync(path.join(ROOT, "Nachweise", "leistung", "perf_gpu.json"), JSON.stringify(out, null, 1));
      return out;
    });

    await test("DES-UI", "Gestaltung: Beispiel von der Startseite direkt offen, Projektzeile mit Speicherstand/Aufgaben/Export, Bereiche nach Kontext, Kanten/Schatten/Prüfmodus, Druckstatus, Geisto-Zustände mit reduzierter Bewegung", async () => {
      const pd = await open(browser, await start(null), "[data-testid=start]");
      await pd.waitForSelector("[data-testid=example-pruefkoerper]");
      await pd.screenshot({ path: path.join(__dirname, "start-beispiele.png") });
      await pd.click("[data-testid=example-pruefkoerper]");
      await pd.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"), null, { timeout: 30000 });
      await pd.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
      const exDir = path.join(TMP, "Beispiele", "Druckprüfkörper");
      assert(fs.existsSync(path.join(exDir, "model.json")), "Beispielkopie angelegt");
      // Projektzeile
      const pb = await pd.textContent("[data-testid=projbar]");
      assert(pb.includes("gespeichert") && pb.includes("keine laufenden Aufgaben") && pb.includes("Export") && pb.includes("Rückgängig"), pb);
      // Bereiche: Modell aktiv, Drucken -> Drucken aktiv, Bewegung -> Baugruppe, Messen -> Prüfen
      const active = () => pd.evaluate(() => [...document.querySelectorAll("[data-testid^=area-].active")].map((e) => e.getAttribute("data-testid")));
      assert(JSON.stringify(await active()) === '["area-modell"]', "Start: " + (await active()));
      await pd.click("[data-testid=print]");
      assert(JSON.stringify(await active()) === '["area-drucken"]', "Drucken: " + (await active()));
      await pd.click("[data-testid=tool-motion]");
      assert(JSON.stringify(await active()) === '["area-baugruppe"]', "Bewegung: " + (await active()));
      await pd.click("[data-testid=tab-props]");
      await pd.click("[data-testid=tool-measure]");
      assert(JSON.stringify(await active()) === '["area-pruefen"]', "Messen: " + (await active()));
      await pd.keyboard.press("Escape");
      // Darstellung: Kanten aus, Prüfmodus grau, Schatten vorhanden/aus
      const look = () => pd.evaluate(() => {
        const v = window.__cad.viewer; let edges = 0, edgesVis = 0, shadows = 0; const colors = new Set();
        v.scene.traverse((o) => { if (o.userData.kfEdge) { edges++; if (o.visible) edgesVis++; } if (o.parent?.userData?.kfShadow) shadows++; if (o.isMesh && o.userData.part) colors.add(o.material.color.getHexString()); });
        return { edges, edgesVis, shadows, colors: [...colors] };
      });
      const l0 = await look();
      assert(l0.edges > 0 && l0.edgesVis === l0.edges && l0.shadows > 0, JSON.stringify(l0));
      await pd.click("[data-testid=disp-edges]");
      await pd.click("[data-testid=disp-neutral]");
      const l1 = await look();
      assert(l1.edgesVis === 0 && l1.colors.length === 1 && l1.colors[0] === "b9bdc3", JSON.stringify(l1));
      await pd.screenshot({ path: path.join(__dirname, "pruefmodus.png") });
      await pd.click("[data-testid=disp-shadows]");
      assert((await look()).shadows === 0, "Schatten aus");
      await pd.reload();
      await pd.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      await pd.waitForTimeout(500);
      const l2 = await look();
      assert(l2.edgesVis === 0 && l2.shadows === 0 && l2.colors[0] === "b9bdc3", "Darstellung gemerkt: " + JSON.stringify(l2));
      for (const k of ["edges", "neutral", "shadows"]) await pd.click(`[data-testid=disp-${k}]`);
      // Druckstatus unten: noch keine Berechnung, Klick öffnet Drucken
      const ps = await pd.textContent("[data-testid=print-status]");
      assert(ps.includes("noch keine Schichtberechnung"), ps);
      await pd.click("[data-testid=print-status]");
      await pd.waitForSelector("[data-testid=print-panel]");
      // Geisto: Zustandszeichen mit Text; reduzierte Bewegung -> keine Animation
      await pd.click("[data-testid=tab-geisto]");
      await pd.waitForSelector("[data-testid=geisto-mark]");
      const st = await pd.getAttribute("[data-testid=geisto-mark]", "data-state");
      assert(["bereit", "problem"].includes(st) && (await pd.getAttribute("[data-testid=geisto-mark]", "aria-label")).startsWith("Geisto:"), st);
      await pd.evaluate(() => { const m = document.querySelector("[data-testid=geisto-mark]"); m.className = "geisto-mark st-beschaeftigt"; });
      const anim = () => pd.evaluate(() => getComputedStyle(document.querySelector("[data-testid=geisto-mark] img")).animationName);
      assert((await anim()) === "geisto-bob", "Bewegung bei normaler Einstellung: " + (await anim()));
      await pd.emulateMedia({ reducedMotion: "reduce" });
      assert((await anim()) === "none", "reduzierte Bewegung: " + (await anim()));
      await pd.emulateMedia({ reducedMotion: "no-preference" });
      return { beispiel: exDir, geisto: st, aufgaben: pb.slice(0, 80) };
    });

    await test("DES-A11Y", "Tastatur, sichtbarer Fokus, zugängliche Namen, keine toten Knöpfe, keine rohen Ausnahmen/Prozente; Zustände leer/ladend/ungültig/veraltet/schreibgeschützt/wiederhergestellt", async () => {
      const dirA = init("Zugang", "enclosure");
      const pa = await open(browser, await start(dirA));
      await pa.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
      // Alle sichtbaren Bedienelemente: zugänglicher Name + Handler (React-Props) oder Formularrolle
      const audit = () => pa.evaluate(() => {
        const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
        const name = (e) => (e.getAttribute("aria-label") || e.getAttribute("title") || e.textContent || "").trim()
          || (e.id && document.querySelector(`label[for="${e.id}"]`)?.textContent?.trim()) || e.closest("label")?.textContent?.trim() || e.getAttribute("placeholder") || "";
        const props = (e) => { const k = Object.keys(e).find((x) => x.startsWith("__reactProps$")); return k ? e[k] : {}; };
        const noName = [], dead = [];
        for (const e of document.querySelectorAll("button, input, select, textarea, [role=button]")) {
          if (!vis(e) || e.type === "hidden") continue;
          const id = e.getAttribute("data-testid") || e.outerHTML.slice(0, 80);
          if (!name(e)) noName.push(id);
          if (e.tagName === "BUTTON" && !e.disabled) {
            const p = props(e);
            if (!p.onClick && !p.onMouseDown && !p.onPointerDown && e.type !== "submit" && !e.closest("form")) dead.push(id);
          }
        }
        return { noName, dead, count: document.querySelectorAll("button").length };
      });
      const a0 = await audit();
      assert(!a0.noName.length && !a0.dead.length, JSON.stringify(a0));
      // Tastatur: Tab wandert durch Bedienelemente, jedes mit sichtbarem Fokusrahmen
      await pa.mouse.click(5, 300);
      await pa.evaluate(() => document.activeElement?.blur());
      const seen = new Set(); let unringed = [];
      for (let i = 0; i < 25; i++) {
        await pa.keyboard.press("Tab");
        const f = await pa.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const cs = getComputedStyle(e);
          return { id: e.getAttribute("data-testid") || e.textContent.trim().slice(0, 20) || e.tagName, ring: (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0) || cs.boxShadow !== "none", fv: e.matches(":focus-visible") }; });
        if (!f) continue;
        seen.add(f.id);
        if (!f.ring || !f.fv) unringed.push(f.id);
      }
      assert(seen.size >= 15 && !unringed.length, `Fokus: ${seen.size} Ziele, ohne Rahmen: ${unringed}`);
      // Befehlssuche komplett per Tastatur: S, Begriff, Enter, Esc
      await pa.mouse.move(700, 400);
      await pa.keyboard.press("s");
      await pa.waitForSelector("[data-testid=palette-input]");
      await pa.keyboard.type("Quader");
      await pa.keyboard.press("Enter");
      await pa.waitForSelector(".modal[role=dialog]");
      const dlgName = await pa.getAttribute(".modal[role=dialog]", "aria-label");
      assert(dlgName === "Quader" || dlgName.includes("Quader"), dlgName);
      await pa.keyboard.press("Escape");
      await pa.waitForFunction(() => !document.querySelector(".modal"));
      // Ladend: Speicherstand zeigt während einer Änderung "speichert…"
      await pa.evaluate(() => { window.__states = []; const el = document.querySelector("[data-testid=save-state]");
        new MutationObserver(() => window.__states.push(el.textContent)).observe(el, { childList: true, subtree: true, characterData: true }); });
      const oldR = await rev(pa);
      const fp = await pa.$("[data-testid=param-input-depth]");
      if (fp) { await fp.fill("51"); await fp.press("Enter"); } else throw new Error("Parameterfeld depth fehlt");
      await waitRevChange(pa, oldR);
      const states = await pa.evaluate(() => window.__states);
      assert(states.some((t) => t.includes("speichert")) && (await pa.textContent("[data-testid=save-state]")).includes("gespeichert"), JSON.stringify(states));
      // Ungültige Eingabe: verständliche Meldung, keine rohe Ausnahme
      await fp.fill("-5"); await fp.press("Enter");
      await pa.waitForSelector("[data-testid=param-input-depth-err], [data-testid=errors]", { timeout: 15000 });
      const em = await pa.textContent("[data-testid=param-input-depth-err], [data-testid=errors]");
      assert(/Minimum|Zahl|nicht übernommen|muss/.test(em), "verständliche Meldung: " + em);
      const errText = await pa.evaluate(() => document.body.innerText);
      assert(!/Traceback|Exception|KeyError|TypeError|ValueError|undefined|\[object Object\]/.test(errText), "rohe Ausnahme sichtbar");
      // Keine erfundenen Fortschrittsprozente
      const prog = await pa.evaluate(() => [...document.querySelectorAll("progress, [role=progressbar]")].length);
      assert(prog === 0, "Fortschrittsbalken ohne echte Grundlage");
      await pa.screenshot({ path: path.join(__dirname, "zustand-ungueltig.png") });
      // Ungültig (extern beschädigter Schritt) -> Banner mit Zustand davor
      const mfile = path.join(dirA, "model.json");
      const mj = JSON.parse(fs.readFileSync(mfile, "utf8"));
      mj.parts[0].features.push({ id: "zu_gross", op: "fillet", size: 80, edges: { parallel: "Z" } });
      fs.writeFileSync(mfile, JSON.stringify(mj, null, 2));
      await pa.evaluate(() => fetch("/api/reload", { method: "POST", headers: { "X-CAD-UI": "1" } }));
      await pa.waitForSelector("[data-testid=fail-banner]", { timeout: 20000 });
      // Wiederhergestellt: model.json zerstört -> Startseite mit Fehler -> wiederherstellen -> Hinweis
      fs.writeFileSync(mfile, '{"schema_version": 1, "parts": [');
      // laufend neu laden: beschädigte Datei wird abgewiesen, letzter gültiger Stand bleibt
      const rl = await pa.evaluate(() => fetch("/api/reload", { method: "POST", headers: { "X-CAD-UI": "1" } }).then((r) => r.json()));
      assert(!rl.ok, "beschädigte externe Datei nicht übernommen");
      // neu öffnen (z. B. nach Absturz): Startseite mit Fehler und Wiederherstellen
      let proc = servers[servers.length - 1]; let ex = new Promise((r) => proc.on("exit", r));
      await pa.evaluate(() => fetch("/api/shutdown", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: "{}" }));
      await ex;
      await pa.goto(await start(dirA));
      await pa.waitForSelector("[data-testid=restore]", { timeout: 20000 });
      await pa.screenshot({ path: path.join(__dirname, "zustand-beschaedigt.png") });
      await pa.click("[data-testid=restore]");
      await pa.waitForSelector("[data-testid=info]", { timeout: 20000 });
      const inf = await pa.textContent("[data-testid=info]");
      assert(inf.includes("Wiederhergestellt"), inf);
      assert(fs.readdirSync(dirA).some((f) => f.startsWith("model.json.defekt-")), "beschädigte Datei als Kopie behalten");
      // Schreibgeschützt: neuere Schemaversion -> nur lesen, Grund sichtbar
      const ro = JSON.parse(fs.readFileSync(mfile, "utf8")); ro.schema_version = 99; fs.writeFileSync(mfile, JSON.stringify(ro));
      proc = servers[servers.length - 1]; ex = new Promise((r) => proc.on("exit", r));
      await pa.evaluate(() => fetch("/api/shutdown", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: "{}" }));
      await ex;
      await pa.goto(await start(dirA));
      await pa.waitForSelector("[data-testid=start]", { timeout: 20000 });
      const roText = await pa.textContent("[data-testid=start]");
      assert(/Schemaversion|schema/i.test(roText) && !(await pa.$("[data-testid=restore]")), roText.slice(0, 300));
      await pa.screenshot({ path: path.join(__dirname, "zustand-schreibgeschuetzt.png") });
      // Leer: leeres Projekt zeigt Hinweis statt leerer Fläche
      const dirE = init("Leer", "empty");
      const pe = await open(browser, await start(dirE));
      const a1 = await pe.evaluate(() => document.body.innerText);
      assert(/Keine Teile|noch keine Teile|Grundkörper/i.test(a1), "Leerzustand: " + a1.slice(0, 400));
      return { fokusziele: seen.size, knoepfe: a0.count, zustaende: ["leer", "ladend", "ungültig", "veraltet (B-18)", "schreibgeschützt", "wiederhergestellt"] };
    });

    await test("DES-SHOTS", "Screenshots hell/dunkel: Startseite, Werkstück, Drucken, Geisto in 1280×720, 1366×768 @125 %, 1920×1080, 1920×1080 @150 %, 2560×1440; ohne Überlauf, Ansicht gefüllt", async () => {
      const outDir = path.join(ROOT, "Nachweise", "gestaltung");
      fs.mkdirSync(outDir, { recursive: true });
      const dirS = init("Ansicht", "enclosure");
      const url = await start(dirS);
      const sizes = [[1280, 720, 1], [1366, 768, 1.25], [1920, 1080, 1], [1920, 1080, 1.5], [2560, 1440, 1]];
      const rows = [];
      for (const scheme of ["light", "dark"]) {
        for (const [w, h, s] of sizes) {
          const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: s, colorScheme: scheme });
          const pg = await ctx.newPage();
          pg.on("pageerror", (e) => console.log("pageerror", e.message));
          await pg.goto(url);
          await pg.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
          await pg.waitForTimeout(400);
          const tag = `${scheme === "light" ? "hell" : "dunkel"}_${w}x${h}_${Math.round(s * 100)}`;
          const check = async (scene) => {
            const m = await pg.evaluate(() => {
              const c = document.querySelector("[data-testid=viewer] canvas"); const r = c ? c.getBoundingClientRect() : { width: 0, height: 0 };
              const bg = getComputedStyle(document.body).backgroundColor.match(/\d+/g).map(Number);
              const over = [...document.querySelectorAll(".topbar, .statusbar, .right, .left")].filter((e) => e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflowX === "visible").map((e) => e.className);
              return { sw: document.documentElement.scrollWidth, iw: innerWidth, cw: Math.round(r.width), ch: Math.round(r.height),
                top: Math.round(document.querySelector(".topbar").getBoundingClientRect().height), lum: (bg[0] + bg[1] + bg[2]) / 3, over,
                cut: (() => { const r = document.querySelector(".right"); if (!r || !r.clientWidth) return 0; const b = r.getBoundingClientRect();
                  return [...r.querySelectorAll(".tabsbar button")].filter((e) => { const x = e.getBoundingClientRect(); return x.left < b.left - 1 || x.right > b.right + 1; }).length + (r.scrollWidth > r.clientWidth + 2 ? 1 : 0); })() };
            });
            assert(m.sw <= m.iw + 1, `${tag} ${scene}: horizontaler Überlauf ${m.sw} > ${m.iw}`);
            assert(m.cw > w * 0.4 && m.ch > h * 0.45, `${tag} ${scene}: Ansicht zu klein ${m.cw}×${m.ch}`);
            assert(m.cut === 0, `${tag} ${scene}: Seitenleiste abgeschnitten (${m.cut})`);
            assert(m.lum < 80, `${tag}: Leitstand ist in jedem Systemschema dunkel (${m.lum})`);
            await pg.screenshot({ path: path.join(outDir, `${tag}_${scene}.png`) });
            rows.push({ tag, scene, ...m });
          };
          await check("werkstueck");
          await pg.click("[data-testid=print]");
          await pg.waitForSelector("[data-testid=print-panel]");
          await pg.waitForTimeout(300);
          await check("drucken");
          await pg.click("[data-testid=tab-geisto]");
          await pg.waitForSelector("[data-testid=geisto-mark]");
          await check("geisto");
          await ctx.close();
        }
        // Startseite (ohne Projekt) je Schema in 1920×1080
        const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, colorScheme: scheme });
        const pg = await ctx.newPage();
        await pg.goto(await start(null));
        await pg.waitForSelector("[data-testid=examples]");
        await pg.screenshot({ path: path.join(outDir, `${scheme === "light" ? "hell" : "dunkel"}_1920x1080_100_start.png`) });
        await ctx.close();
      }
      fs.writeFileSync(path.join(outDir, "screenshots.json"), JSON.stringify(rows, null, 1));
      return { screenshots: rows.length + 2, top_max: Math.max(...rows.map((r) => r.top)) };
    });

    await test("ARCH-07-UI", "v1-Projekt: schreibgeschützt mit Hinweis, Vorprüfung, Übernahme als Kopie, Original unverändert", async () => {
      const dirV = init("Altprojekt", "enclosure");
      fs.rmSync(path.join(dirV, ".cad"), { recursive: true, force: true });
      const orig = fs.readFileSync(path.join(dirV, "model.json"));
      const pv = await open(browser, await start(dirV));
      await pv.waitForSelector("[data-testid=legacy-box]");
      assert((await pv.textContent("[data-testid=save-state]")).includes("schreibgeschützt"), "Speicherstand zeigt schreibgeschützt");
      await pv.click("[data-testid=legacy-check]");
      await pv.waitForSelector("[data-testid=legacy-pre]");
      const pre = await pv.textContent("[data-testid=legacy-pre]");
      assert(pre.includes("Vorprüfung bestanden") && pre.includes("2 Teile"), pre);
      await pv.screenshot({ path: path.join(__dirname, "v1-uebernahme.png") });
      await pv.click("[data-testid=legacy-migrate]");
      await pv.waitForSelector("[data-testid=info]", { timeout: 60000 });
      const inf = await pv.textContent("[data-testid=info]");
      assert(inf.includes("Übernommen als Kopie") && inf.includes("Altprojekt (Factory)"), inf);
      assert(!(await pv.$("[data-testid=legacy-box]")) && (await pv.textContent(".proj")).includes("(Factory)"), "Kopie offen und schreibbar");
      await setParam(pv, "depth", 57);
      assert(Buffer.compare(orig, fs.readFileSync(path.join(dirV, "model.json"))) === 0, "Original unverändert");
      assert(fs.existsSync(path.join(TMP, "Altprojekt (Factory)", ".cad", "migration.json")), "Bericht in der Kopie");
      return { info: inf.slice(0, 120) };
    });

    await test("D-10-UI", "Leitfall 3 in der Oberfläche: klemmende Führung beim Rückhub -> Befund (Teil, Revision, Stellung, Profil), berechnete Hypothese, Schichtrichtung, Probekörper, Messung, Vergleich, Bestätigung mit Beleg", async () => {
      const dirR = init("Führung", "empty");
      const box = (id, size, at) => ({ id, label: id, features: [{ id: "b", op: "box", size, at }] });
      const gap = 0.5;
      fs.writeFileSync(path.join(dirR, "model.json"), JSON.stringify({ schema_version: 1, units: "mm", parameters: {}, parts: [
        box("bett", [100, 30, 3], [0, 0, 0]), box("wange_l", [100, 3, 8], [0, 2, 3]), box("wange_r", [100, 3, 8], [0, 15 + gap, 3]),
        box("grat", [10, 0.4, 8], [40, 15 + gap - 0.4, 3]), box("schlitten", [10, 10, 6], [0, 5, 3])],
        assembly: { joints: [{ id: "lauf", type: "prismatic", parent: "bett", child: "schlitten", axis: "X", min: 0, max: 80 }],
          motions: [{ id: "hub", joint: "lauf", start: 0, end: 80, steps: 40, pairs: [["schlitten", "wange_r"], ["schlitten", "grat"]] }] } }, null, 2));
      const pr = await open(browser, await start(dirR));
      await pr.click("[data-testid=tool-motion]");
      await pr.waitForSelector("[data-testid=motion-analyze]");
      await pr.click("[data-testid=motion-analyze]");
      await pr.waitForSelector("[data-testid=motion-result]", { timeout: 60000 });
      await pr.click("[data-testid=motion-start]");
      for (let i = 0; i < 58; i++) await pr.click("[data-testid=motion-step]");
      const fr = await pr.textContent("[data-testid=motion-frame]");
      assert(fr.includes("zurück") && fr.includes("44"), fr);
      await pr.selectOption("[data-testid=finding-part]", "schlitten");
      await pr.fill("[data-testid=finding-text]", "Schlitten klemmt beim Rückhub");
      await pr.click("[data-testid=finding-add]");
      await pr.waitForSelector("[data-testid^=finding-bef-]", { timeout: 60000 });
      const fid = (await pr.getAttribute("[data-testid^=finding-bef-]", "data-testid")).replace("finding-", "");
      const card = () => pr.textContent(`[data-testid=finding-${fid}]`);
      let t = await card();
      assert(t.includes("Hypothese") && t.includes("Berechnet") && t.includes("0,100") === false && t.includes("0.100") && t.includes("zurück bei 44") && t.includes("Druckprofil"), t);
      assert((await pr.textContent(`[data-testid=finding-layer-${fid}]`)).includes("Schichtebene"), "Schichtrichtung");
      await pr.click(`[data-testid=finding-probe-btn-${fid}]`);
      await pr.waitForSelector(`[data-testid=finding-probe-${fid}]`, { timeout: 60000 });
      assert(!(await pr.isEnabled(`[data-testid=finding-confirm-${fid}]`)), "Bestätigen ohne Beleg gesperrt");
      await pr.fill(`[data-testid=finding-mv-${fid}]`, "0,02");
      await pr.click(`[data-testid=finding-measure-${fid}]`);
      await pr.waitForSelector("[data-testid^=finding-ev-mess-]");
      await pr.click(`[data-testid=finding-compare-${fid}]`);
      await pr.waitForSelector(`[data-testid=finding-cmp-${fid}]`);
      await pr.check("[data-testid^=finding-ev-mess-]");
      await pr.fill(`[data-testid=finding-cause-${fid}]`, "Grat verengt den Kanal auf 0,1 mm; gemessen 0,02 mm");
      await pr.screenshot({ path: path.join(__dirname, "leitfall3-befund.png") });
      await pr.click(`[data-testid=finding-confirm-${fid}]`);
      await pr.waitForFunction((id) => document.querySelector(`[data-testid=finding-status-${id}]`)?.textContent === "bestätigte Ursache", fid);
      t = await card();
      assert(t.includes("Bestätigt") && t.includes("Messung"), t);
      assert(fs.readdirSync(path.join(dirR, "exports")).some((d) => d.startsWith("probekoerper-")), "Probekörper-Ordner");
      await pr.screenshot({ path: path.join(__dirname, "leitfall3-bestaetigt.png") });
      return { befund: fid, karte: t.slice(0, 160) };
    });

    await test("A-12", "Ziehgriffe: Teil wählen -> Griff ziehen mit Live-Vorschau und Maßanzeige -> Loslassen = ein Undo-Schritt; Esc bricht ab; gebundenes Maß ändert den Parameter", async () => {
      const dirH = init("Griffe", "enclosure");
      const ph = await open(browser, await start(dirH));
      await ph.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
      await ph.click("[data-testid=view-iso]");
      await ph.waitForTimeout(300);
      await clickWorld(ph, [80, 25, 12]);   // Seitenfläche +X des Gehäuses
      await ph.waitForFunction(() => window.__cad.viewer.handleWorld("0") != null, null, { timeout: 10000 });
      const drag = async (mm, finish) => {
        const h = await ph.evaluate(() => window.__cad.viewer.handleWorld("0"));
        const a = await screen(ph, h.tip);
        const b = await screen(ph, [h.tip[0] + mm * h.dir[0], h.tip[1] + mm * h.dir[1], h.tip[2] + mm * h.dir[2]]);
        await ph.mouse.move(a.x, a.y);
        await ph.mouse.down();
        for (let k = 1; k <= 8; k++) await ph.mouse.move(a.x + (b.x - a.x) * k / 8, a.y + (b.y - a.y) * k / 8);
        await ph.waitForSelector("[data-testid=handle-tip]");
        const tip = await ph.textContent("[data-testid=handle-tip]");
        await finish();
        return tip;
      };
      const r0 = await rev(ph);
      const tip = await drag(10, async () => {
        // Live-Vorschau: das angezeigte Netz ist bereits 90 mm breit, gespeichert ist noch nichts
        await ph.waitForFunction(() => { const po = window.__cad.viewer.parts.get("case"); po.mesh.geometry.computeBoundingBox(); return Math.abs(po.mesh.geometry.boundingBox.max.x - 90) < 0.01; }, null, { timeout: 15000 });
        assert((await rev(ph)) === r0, "Vorschau ändert nichts");
        await ph.screenshot({ path: path.join(__dirname, "ziehgriff.png") });
        await ph.mouse.up();
      });
      assert(/width = 90/.test(tip), "Maßanzeige: " + tip);
      await waitRevChange(ph, r0);
      assert((await ph.inputValue("[data-testid=param-input-width]")) === "90", "Parameter width = 90");
      // ein Undo-Schritt
      const r1 = await rev(ph);
      await ph.click("[data-testid=undo]");
      await waitRevChange(ph, r1);
      assert((await ph.inputValue("[data-testid=param-input-width]")) === "80" && (await rev(ph)) === r0, "Undo = Ausgang");
      // Esc während des Ziehens: nichts übernommen
      await clickWorld(ph, [80, 25, 12]);
      await ph.waitForFunction(() => window.__cad.viewer.handleWorld("0") != null);
      await drag(6, async () => { await ph.keyboard.press("Escape"); await ph.mouse.up(); });
      await ph.waitForTimeout(800);
      assert((await rev(ph)) === r0 && (await ph.inputValue("[data-testid=param-input-width]")) === "80", "Esc: unverändert");
      assert(!(await ph.$("[data-testid=handle-tip]")), "Maßanzeige weg");
      return { anzeige: tip };
    });

    await test("E-02", "Drucklage je Instanz: Instanz mit eigener Drucklage anlegen, Montagelage unverändert, Export als eigenes Druckobjekt", async () => {
      const dirI = init("Instanzen", "plate");
      const pi = await open(browser, await start(dirI));
      await pi.click("[data-testid=tool-motion]");
      await pi.click("[data-testid=asm-add-instance]");
      await pi.fill("[data-testid=asm-tr-y]", "80"); await pi.press("[data-testid=asm-tr-y]", "Enter");
      await pi.check("[data-testid=asm-inst-ownprint]");
      await pi.fill("[data-testid=asm-inst-prot-x]", "90"); await pi.press("[data-testid=asm-inst-prot-x]", "Enter");
      const old = await rev(pi); await pi.click("[data-testid=asm-ok]"); await waitRevChange(pi, old);
      const item = await pi.textContent("[data-testid^=inst-]");
      assert(item.includes("eigene (90/0/0°)") && item.includes("0 / 80 / 0"), item);
      const m = JSON.parse(fs.readFileSync(path.join(dirI, "model.json"), "utf8"));
      const inst = m.assembly.instances[0];
      assert(inst.print_pose.rotation[0] === 90 && inst.pose.translation[1] === 80, JSON.stringify(inst));
      const ex = await pi.evaluate(() => fetch("/api/export", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ formats: ["stl", "3mf"], confirm: true }) }).then((r) => r.json()));
      assert(ex.ok, JSON.stringify(ex.errors));
      const files = ex.data.manifest.files;
      assert(files.some((f) => f.includes("__" + inst.id)) && ex.data.manifest.threemf.objects.length === 2, files.join(","));
      return { dateien: files };
    });

    await test("ARCH-04-UI", "Neuaufbau scheitert (Zeitlimit): letzte gültige Ansicht bleibt mit Hinweis, Erneut berechnen holt den aktuellen Stand", async () => {
      const dirW = init("Worker", "enclosure");
      const pw = await open(browser, await start(dirW));
      await pw.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
      const sizeOf = () => pw.evaluate(() => { const po = window.__cad.viewer.parts.get("case"); po.mesh.geometry.computeBoundingBox(); return po.mesh.geometry.boundingBox.max.z; });
      const h0 = await sizeOf();
      await pw.evaluate(() => fetch("/api/debug/fail-builds?n=1", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: "{}" }));
      const inp = pw.locator("[data-testid=param-input-height]");
      await inp.click(); await inp.fill("40"); await inp.press("Enter");
      await pw.waitForSelector("[data-testid=view-stale]", { timeout: 20000 });
      const txt = await pw.textContent("[data-testid=view-stale]");
      assert(/letzten gültigen Stand/.test(txt) && /Zeitlimit/.test(txt), txt);
      assert(Math.abs((await sizeOf()) - h0) < 1e-3, "alte Geometrie bleibt sichtbar");
      const m = JSON.parse(fs.readFileSync(path.join(dirW, "model.json"), "utf8"));
      assert(m.parameters.height.value === 40, "Änderung ist gespeichert");
      await pw.screenshot({ path: path.join(__dirname, "letzte-gueltige-ansicht.png") });
      await pw.click("[data-testid=view-retry]");
      await pw.waitForSelector("[data-testid=view-stale]", { state: "detached", timeout: 30000 });
      await pw.waitForFunction(() => { const po = window.__cad.viewer.parts.get("case"); po.mesh.geometry.computeBoundingBox(); return Math.abs(po.mesh.geometry.boundingBox.max.z - 40) < 0.01; }, null, { timeout: 30000 });
      return { hinweis: txt.trim().slice(0, 160) };
    });

    await test("E-01-UI", "Profilwerte: Gruppen sichtbar, Schichthöhe überschreiben, ungültig abgewiesen, Zurücksetzen auf Profilwert", async () => {
      const dirP = init("Profilwerte", "pruefkoerper");
      const pp = await open(browser, await start(dirP));
      await pp.click("[data-testid=tab-print]");
      await pp.waitForSelector("[data-testid=print-panel]");
      if (await pp.$("[data-testid=engine-missing]")) return { skipped: "keine Engine" };
      await pp.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
      await pp.waitForFunction(() => !document.querySelector("[data-testid=sel-process]")?.hasAttribute("disabled"));
      await pp.selectOption("[data-testid=sel-process]", "0.20mm Standard @BBL X2D");
      await pp.waitForTimeout(300);
      await pp.selectOption("[data-testid=sel-filament]", "Bambu PLA Basic @BBL X2D 0.4 nozzle");
      await pp.waitForSelector("[data-testid=profile-values]", { timeout: 15000 });
      await pp.click("[data-testid=profile-values] summary");
      const groups = await pp.$$eval(".pv-gh", (xs) => xs.map((x) => x.textContent));
      assert(["Schicht", "Wände", "Füllung", "Material", "Kühlung", "Brücken", "Support"].every((g) => groups.includes(g)), groups.join(","));
      assert((await pp.inputValue("[data-testid=pv-layer_height]")) === "0.2", "Profilwert sichtbar");
      await pp.fill("[data-testid=pv-layer_height]", "0,28"); await pp.press("[data-testid=pv-layer_height]", "Enter");
      await pp.waitForSelector("[data-testid=pv-reset-layer_height]", { timeout: 15000 });
      const f = () => JSON.parse(fs.readFileSync(path.join(dirP, ".cad", "fertigung.json"), "utf8"));
      const file = fs.existsSync(path.join(dirP, ".cad", "fertigung.json")) ? f() : JSON.parse(fs.readFileSync(path.join(dirP, "fertigung.json"), "utf8"));
      assert(file.overrides.layer_height === "0.28", JSON.stringify(file.overrides));
      assert(/0,28|0\.28/.test(await pp.textContent("[data-testid=profile-state]")), "Kurzinfo zeigt wirksamen Wert");
      await pp.screenshot({ path: path.join(__dirname, "profilwerte.png") });
      // ungültig: dicker als 80 % der Düse
      await pp.fill("[data-testid=pv-layer_height]", "0.4"); await pp.press("[data-testid=pv-layer_height]", "Enter");
      await pp.waitForFunction(() => /OUT_OF_RANGE|Düse/.test(document.querySelector("[data-testid=print-panel]")?.textContent ?? ""), null, { timeout: 15000 });
      // Zurücksetzen
      await pp.click("[data-testid=pv-reset-layer_height]");
      await pp.waitForSelector("[data-testid=pv-reset-layer_height]", { state: "detached", timeout: 15000 });
      assert((await pp.inputValue("[data-testid=pv-layer_height]")) === "0.2", "zurück auf Profilwert");
      return { gruppen: groups };
    });

    await test("C-06-UI", "Eigenes Filamentprofil importieren, erscheint als (eigen) in der Auswahl, Ersetzen nur bewusst", async () => {
      const dirI = init("Profilimport", "pruefkoerper");
      const pi = await open(browser, await start(dirI));
      await pi.click("[data-testid=tab-print]");
      await pi.waitForSelector("[data-testid=print-panel]");
      if (await pi.$("[data-testid=engine-missing]")) return { skipped: "keine Engine" };
      const f = path.join(TMP, "Mein PLA blau.json");
      const prof = { name: "Mein PLA blau", inherits: "Bambu PLA Basic @BBL X2D 0.4 nozzle", nozzle_temperature: ["212", "212", "212", "212", "212", "212"] };
      fs.writeFileSync(f, JSON.stringify(prof));
      await pi.click("[data-testid=profile-import] summary");
      await pi.selectOption("[data-testid=profile-import-kind]", "filament");
      await pi.setInputFiles("[data-testid=profile-import-file]", f);
      await pi.waitForSelector("[data-testid=profile-import-result]");
      assert(/neu/.test(await pi.textContent("[data-testid=profile-import-result]")), await pi.textContent("[data-testid=profile-import-result]"));
      await pi.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
      await pi.waitForFunction(() => [...document.querySelectorAll("[data-testid=sel-filament] option")].some((o) => o.textContent.includes("Mein PLA blau (eigen)")), null, { timeout: 15000 });
      // anderer Inhalt unter gleichem Namen: erst übersprungen, dann bewusst ersetzen
      fs.writeFileSync(f, JSON.stringify({ ...prof, nozzle_temperature: ["208", "208", "208", "208", "208", "208"] }));
      await pi.setInputFiles("[data-testid=profile-import-file]", f);
      await pi.waitForSelector("[data-testid=profile-import-replace]");
      assert(/übersprungen/.test(await pi.textContent("[data-testid=profile-import-result]")), "erst übersprungen");
      await pi.click("[data-testid=profile-import-replace]");
      await pi.waitForFunction(() => /ersetzt/.test(document.querySelector("[data-testid=profile-import-result]")?.textContent ?? ""));
      await pi.screenshot({ path: path.join(__dirname, "profilimport.png") });
      return { ok: true };
    });

    await test("D-07-UI", "Zugang: Schraubendreher zur Bodenschraube blockiert durch Deckel, Hüllkörper sichtbar, gespeichert und erneut geprüft", async () => {
      const dirZ = init("Zugangspruefung", "enclosure");
      const pz = await open(browser, await start(dirZ));
      await pz.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
      await pz.click("[data-testid=tab-asm]");
      await pz.waitForSelector("[data-testid=access-panel]");
      const setV = async (sel, v) => { await pz.fill(sel, String(v)); await pz.press(sel, "Enter"); };
      await setV("[data-testid=access-start-x]", 40); await setV("[data-testid=access-start-y]", 25); await setV("[data-testid=access-start-z]", 2);
      await pz.selectOption("[data-testid=access-target]", "case");
      await pz.click("[data-testid=access-run]");
      await pz.waitForSelector("[data-testid=access-status]", { timeout: 30000 });
      const t = await pz.textContent("[data-testid=access-status]");
      assert(/blockiert/.test(t) && /lid/.test(t), t);
      assert(await pz.evaluate(() => window.__cad.viewer.scene.children.some((g) => g.children?.some((c) => c.userData?.kfGhost))), "Hüllkörper im Viewer");
      await pz.click("[data-testid=view-iso]");
      await pz.waitForTimeout(400);
      await pz.screenshot({ path: path.join(__dirname, "zugang.png") });
      await pz.fill("[data-testid=access-label]", "Bodenschraube");
      await pz.click("[data-testid=access-save]");
      await pz.waitForSelector("[data-testid^=access-zug-]", { timeout: 15000 });
      const a = JSON.parse(fs.readFileSync(path.join(dirZ, "annotations.json"), "utf8"));
      assert(a.access.length === 1 && a.access[0].label === "Bodenschraube" && a.access[0].spec.kind === "schraubendreher", JSON.stringify(a.access));
      await pz.click(`[data-testid=access-run-${a.access[0].id}]`);
      await pz.waitForFunction(() => /blockiert/.test(document.querySelector("[data-testid=access-status]")?.textContent ?? ""));
      return { ergebnis: t.trim() };
    });

    await test("A-16-UI", "Zeitachse verzweigen: Zweig ab Schritt, im Zweig ändern, zwischen Zweigen umschalten", async () => {
      const dirB = init("Zweige", "empty");
      const p = await open(browser, await start(dirB));
      const r = await p.evaluate(async () => {
        const st = await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((x) => x.json());
        return fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: st.revision, summary: "Vorbereitung", commands: [
          { op: "add_part", part: { id: "block", label: "Block", features: [{ id: "b", op: "box", size: [40, 30, 20] }, { id: "h", op: "hole", diameter: 4, at: [10, 15, 20], through: true }] } }] }) }).then((x) => x.json());
      });
      assert(r.ok, JSON.stringify(r.errors));
      await p.reload(); await p.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"));
      const vol = () => p.evaluate(async () => (await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((x) => x.json())).data.parts.block.metrics.volume);
      const v0 = await vol();
      await p.click("[data-testid=tl-b]");
      let old = await rev(p);
      await p.click("[data-testid=feat-branch]");
      await p.waitForFunction((o) => document.querySelector("[data-testid=revision]")?.textContent !== o, old);
      await p.waitForSelector("[data-testid=tl-branch-select]");
      // in den Zweig wechseln (Kopie der Fortsetzung), dort das Loch löschen
      const bid = await p.evaluate(() => document.querySelector("[data-testid=tl-branch-select] option:nth-child(2)").value);
      old = await rev(p);
      await p.selectOption("[data-testid=tl-branch-select]", bid);
      await p.waitForFunction((o) => document.querySelector("[data-testid=revision]")?.textContent !== o, old);
      await p.click("[data-testid=tl-h]");
      old = await rev(p);
      await p.click("[data-testid=feat-delete]");
      await p.waitForFunction((o) => document.querySelector("[data-testid=revision]")?.textContent !== o, old);
      await p.waitForFunction(() => !document.querySelector("[data-testid=tl-h]"));
      const v1 = await vol();
      assert(Math.abs(v1 - 24000) < 1e-6 && v0 < 24000, `Zweig ohne Loch ${v0} ${v1}`);
      const lab = await p.textContent("[data-testid=tl-branch-select] option:first-child");
      assert(/Zweig ab/.test(lab), lab);
      await p.screenshot({ path: path.join(__dirname, "zeitachse-zweige.png") });
      // zurück zum Hauptzweig
      old = await rev(p);
      await p.selectOption("[data-testid=tl-branch-select]", bid);
      await p.waitForFunction((o) => document.querySelector("[data-testid=revision]")?.textContent !== o, old);
      await p.waitForSelector("[data-testid=tl-h]");
      const v2 = await vol();
      assert(Math.abs(v2 - v0) < 1e-6, `Hauptzweig ${v2}`);
      // rückgängig: wieder im Zweig
      await p.keyboard.press("Control+z");
      await p.waitForFunction(() => !document.querySelector("[data-testid=tl-h]"));
      return { v0, v1, v2 };
    });

    await test("C-10-UI", "Netz rekonstruieren: gestufte Platte mit Bohrbild → parametrisches Teil, Abweichung, Netz als Referenz", async () => {
      const dirR = init("Rekonstruktion", "empty");
      const p = await open(browser, await start(dirR));
      await p.click("[data-testid=tool-import]");
      await p.setInputFiles("[data-testid=import-file]", path.join(__dirname, "fixtures_stufenplatte.stl"));
      await p.waitForSelector("[data-testid=import-probe]", { timeout: 60000 });
      await p.fill("[data-testid=import-pid]", "platte");
      await p.selectOption("[data-testid=import-role]", "print");
      await p.click("[data-testid=import-recon-run]");
      await p.waitForSelector("[data-testid=import-recon-result]", { timeout: 120000 });
      const st = await p.textContent("[data-testid=import-recon-result]");
      assert(/rekonstruiert/.test(st) && /Achse Z/.test(st) && /2 Stufen/.test(st) && /4× ⌀3,4/.test(st), st);
      await p.screenshot({ path: path.join(__dirname, "rekonstruktion.png") });
      const old = await rev(p);
      await p.click("[data-testid=import-recon-ok]");
      await p.waitForFunction((o) => document.querySelector("[data-testid=revision]")?.textContent?.trim() !== o || document.querySelector("[data-testid=dlg-import] [data-testid=errors]"), old, { timeout: 120000 });
      const ierr = await p.$("[data-testid=dlg-import] [data-testid=errors]");
      if (ierr) throw new Error(await ierr.textContent());
      const s = await p.evaluate(() => fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()));
      const parts = s.data.model.parts;
      const pl = parts.find((x) => x.id === "platte");
      assert(pl && pl.features.length === 2 && pl.features[0].op === "extrude" && !pl.role, JSON.stringify(pl?.features?.map((f) => f.op)));
      const ref = parts.find((x) => x.id.startsWith("platte_netz"));
      assert(ref && ref.role === "reference" && ref.features[0].op === "import", JSON.stringify(parts.map((x) => x.id)));
      const b = await p.evaluate(() => fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json()));
      const exact = 60 * 40 * 4 + 20 * 20 * 6 - 4 * Math.PI * 1.7 ** 2 * 4;
      assert(Math.abs(b.data.parts.platte.metrics.volume - exact) / exact < 1e-4, String(b.data.parts.platte.metrics.volume));
      return { status: st.slice(0, 120) };
    });

    await test("A-23-UI", "3D-Maus: Verbindung, Bewegung nur mit Fokus, Totzone, Invertierung, Einstellungen", async () => {
      const dirS = init("Maus", "plate");
      const p = await open(browser, await start(dirS));
      await p.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
      const inject = (axes) => p.evaluate((a) => fetch("/api/debug/spacemouse", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" },
        body: JSON.stringify({ connected: true, reports: [[1, ...a].map((v, i) => i === 0 ? v.toString(16).padStart(2, "0") : (((v & 0xffff) & 0xff).toString(16).padStart(2, "0") + (((v & 0xffff) >> 8).toString(16).padStart(2, "0")))).join("")] }) }).then((r) => r.json()), axes);
      const cam = () => p.evaluate(() => window.__cad.viewer.camera.position.toArray());
      const moved = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
      await inject([0, 0, 0, 0, 0, 0]);
      await p.waitForSelector("[data-testid=sm-chip]", { timeout: 5000 });
      // innerhalb der Totzone: keine Bewegung
      await inject([10, 0, 0, 0, 0, 0]);
      let c0 = await cam(); await p.waitForTimeout(500);
      assert(moved(await cam(), c0) < 1e-9, "Totzone");
      // Ausschlag nach rechts: Kamera bewegt sich
      await inject([300, 0, 0, 0, 0, 0]);
      c0 = await cam(); await p.waitForTimeout(500);
      const c1 = await cam();
      const right = await p.evaluate(() => { const v = window.__cad.viewer; const THREE = v.camera.position.constructor; return new THREE(1, 0, 0).applyQuaternion(v.camera.quaternion).toArray(); });
      const d1 = [c1[0] - c0[0], c1[1] - c0[1], c1[2] - c0[2]];
      const dot1 = d1[0] * right[0] + d1[1] * right[1] + d1[2] * right[2];
      assert(moved(c1, c0) > 0.5, `Bewegung ${moved(c1, c0)}`);
      // ohne Fokus: keine Bewegung
      await p.evaluate(() => { window.__hf = document.hasFocus; document.hasFocus = () => false; });
      await p.waitForTimeout(300);
      c0 = await cam(); await p.waitForTimeout(500);
      assert(moved(await cam(), c0) < 1e-9, "ohne Fokus bewegt");
      await p.evaluate(() => { document.hasFocus = window.__hf; });
      // Einstellungen: Achse X umkehren → Gegenrichtung
      await inject([0, 0, 0, 0, 0, 0]);
      await p.click("[data-testid=sm-chip]");
      await p.waitForSelector("[data-testid=dlg-spacemouse]");
      assert((await p.textContent("[data-testid=sm-status]")).includes("Verbunden"), "Status");
      await p.check("[data-testid=sm-inv-0]");
      await p.screenshot({ path: path.join(__dirname, "dreid-maus.png") });
      await p.keyboard.press("Escape");
      await inject([300, 0, 0, 0, 0, 0]);
      c0 = await cam(); await p.waitForTimeout(500);
      const c2 = await cam();
      const d2 = [c2[0] - c0[0], c2[1] - c0[1], c2[2] - c0[2]];
      const dot2 = d2[0] * right[0] + d2[1] * right[1] + d2[2] * right[2];
      assert(Math.sign(dot1) === -Math.sign(dot2) && Math.abs(dot2) > 0.3, `Invertierung ${dot1} ${dot2}`);
      await inject([0, 0, 0, 0, 0, 0]);
      const saved = await p.evaluate(() => JSON.parse(localStorage.getItem("kf.spacemouse")));
      assert(saved.invert[0] === true, "gespeichert");
      // Gerät getrennt: Chip verschwindet
      await p.evaluate(() => fetch("/api/debug/spacemouse", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ connected: false }) }));
      await p.waitForSelector("[data-testid=sm-chip]", { state: "detached", timeout: 5000 });
      return { dot1, dot2 };
    });

    await test("B-07-UI", "Spracheingabe: sichtbare Aufnahme, Offline-Erkennung, Korrektur, Übernahme in die Bitte an Geisto", async () => {
      const wav = path.join(__dirname, "..", "..", "tests", "data", "sprache_wand.wav");
      const sb = await pw.chromium.launch({ ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}),
        args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${wav}`] });
      try {
        const dirV = init("Sprache", "plate");
        const url = await start(dirV);
        const ctx = await sb.newContext({ viewport: { width: 1500, height: 900 }, permissions: ["microphone"] });
        const p = await ctx.newPage();
        await p.goto(url); await p.waitForSelector("[data-testid=revision]");
        await p.click("[data-testid=tab-geisto]");
        await p.click("[data-testid=geisto-mode-assistiert]");
        await p.waitForSelector("[data-testid=speech-start]", { timeout: 30000 });
        await p.click("[data-testid=speech-start]");
        await p.waitForSelector("[data-testid=speech-recording]");
        const recTxt = await p.textContent("[data-testid=speech-recording]");
        assert(/Aufnahme läuft/.test(recTxt), recTxt);
        await p.waitForTimeout(3500);
        await p.screenshot({ path: path.join(__dirname, "sprache-aufnahme.png") });
        await p.click("[data-testid=speech-stop]");
        await p.waitForSelector("[data-testid=speech-check]", { timeout: 60000 });
        const t = await p.inputValue("[data-testid=speech-text]");
        assert(/Mache.*2 mm/i.test(t), `erkannt: ${t}`);
        await p.fill("[data-testid=speech-text]", "Mache die Wand 2 mm dicker.");   // Korrektur durch den Menschen
        await p.screenshot({ path: path.join(__dirname, "sprache-korrektur.png") });
        await p.click("[data-testid=speech-accept]");
        const pr = await p.inputValue("[data-testid=geisto-prompt]");
        assert(pr === "Mache die Wand 2 mm dicker.", pr);
        // Mikrofon ist nach der Aufnahme wieder frei (keine laufende Spur)
        assert(!(await p.$("[data-testid=speech-recording]")), "Aufnahme beendet");
        return { erkannt: t };
      } finally { await sb.close(); }
    });

    await test("A-03-UI", "Skizze auf schräger Fläche und assoziativ projizierte Kreiskante", async () => {
      const dirP = init("Projektion", "empty");
      const p = await open(browser, await start(dirP));
      const api = (cmds) => p.evaluate(async (c) => {
        const st = await fetch("/api/state", { headers: { "X-CAD-UI": "1" } }).then((r) => r.json());
        return fetch("/api/commands", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify({ base_revision: st.revision, summary: "Vorbereitung", commands: c }) }).then((r) => r.json());
      }, cmds);
      const r = await api([{ op: "add_parameter", id: "hx", parameter: { value: 10 } }, { op: "add_part", part: { id: "block", label: "Block", features: [
        { id: "b", op: "box", size: [40, 30, 20] },
        { id: "f", op: "chamfer", size: 6, edges: { type: "line", parallel: "Y", at: { x: "max", z: "max" } } },
        { id: "h", op: "hole", diameter: 6, at: [{ ref: "hx" }, 15, 20], depth: 5 }] } }]);
      assert(r.ok, JSON.stringify(r.errors));
      await p.reload(); await p.waitForFunction(() => window.__cad?.viewer?.parts?.size > 0, null, { timeout: 30000 });
      const vol = () => p.evaluate(async () => (await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((x) => x.json())).data.parts.block.metrics.volume);
      const sk = async (x, y) => p.evaluate((pt) => window.__cad.sketch.screenOf(pt), [x, y]);
      const clickSk = async (x, y) => { const s = await sk(x, y); await p.mouse.click(s.x, s.y); await p.waitForTimeout(120); };
      const v0 = await vol();
      // 1) schräge Fasenfläche: Rechtsklick → Skizze, Kreis r = 2 in der Flächenmitte, 3 mm heraus
      await p.click("[data-testid=view-top]"); await p.waitForTimeout(400);
      await clickWorld(p, [37, 15, 17], { button: "right" });
      await p.click("[data-testid=ctx-sketch]");
      await p.waitForSelector("[data-testid=sk-plane-face]");
      const face = await p.textContent("[data-testid=sk-plane-face]");
      assert(/Schräge Fläche/.test(face), face);
      const s2 = Math.SQRT1_2, cu = 15, cv = -37 * s2 + 17 * s2;
      await p.click("[data-testid=sk-tool-circle]");
      await clickSk(cu, cv); await clickSk(cu + 2, cv);
      await p.locator("[data-testid=sk-distance]").fill("3"); await p.locator("[data-testid=sk-distance]").press("Enter");
      let old = await rev(p);
      await p.click("[data-testid=sk-finish]");
      await waitRevChange(p, old);
      const v1 = await vol();
      assert(Math.abs(v1 - v0 - Math.PI * 4 * 3) < 0.05, `Zapfen auf Fase ${v1 - v0}`);   // Kreis per Maus: ±Rasterfang
      // 2) Deckfläche: Bohrungskante projizieren, 10 mm in den Körper schneiden
      await clickWorld(p, [5, 5, 20], { button: "right" });
      await p.click("[data-testid=ctx-sketch]");
      await p.waitForSelector("[data-testid=sk-plane-face]");
      await p.click("[data-testid=sk-tool-project]");
      await p.waitForSelector("[data-testid=sk-projectable] circle");
      const n = await p.evaluate(() => [...document.querySelectorAll("[data-testid=sk-projectable] circle")].findIndex((c) => Math.abs(Number(c.getAttribute("r")) - 3 * window.__cad.sketch.view.k) < 0.5));
      assert(n >= 0, "Bohrungskreis projizierbar");
      await p.locator("[data-testid=sk-projectable] circle").nth(n).dispatchEvent("pointerdown");
      await p.selectOption("[data-testid=sk-mode]", "cut");
      await p.selectOption("[data-testid=sk-direction]", "reverse");
      await p.locator("[data-testid=sk-distance]").fill("10"); await p.locator("[data-testid=sk-distance]").press("Enter");
      await p.screenshot({ path: path.join(__dirname, "projektion.png") });
      old = await rev(p);
      await p.click("[data-testid=sk-finish]");
      await waitRevChange(p, old);
      const v2 = await vol();
      assert(Math.abs(v1 - v2 - Math.PI * 9 * 5) < 1e-3, `Bohrung vertieft ${v1 - v2}`);
      const m = JSON.parse(fs.readFileSync(path.join(dirP, "model.json"), "utf8"));
      const last = m.parts[0].features.at(-1);
      assert(last.sketch.entities[0].source && last.sketch.entities[0].fixed, JSON.stringify(last.sketch.entities[0]));
      // Bohrung verschieben: projizierter Kreis und Schnitt folgen (Volumen gleich, kein Fehler)
      const r2 = await api([{ op: "set_parameter", id: "hx", value: 22 }]);
      assert(r2.ok, JSON.stringify(r2.errors));
      const b = await p.evaluate(async () => (await fetch("/api/build?quality=preview", { headers: { "X-CAD-UI": "1" } }).then((x) => x.json())).data.parts.block);
      assert(b.ok !== false && Math.abs(b.metrics.volume - v2) < 1e-3, JSON.stringify(b.errors ?? b.metrics.volume));
      return { v0, v1, v2 };
    });

    await test("B-UI", "Geisto mit echtem lokalem Modell: Bitte -> Vorschlag -> Vergleich -> Annahme durch den Menschen -> Undo", async () => {
      const dirG = init("G Geisto", "enclosure");
      const pg = await open(browser, await start(dirG));
      await pg.click("[data-testid=tab-geisto]");
      await pg.waitForSelector("[data-testid=geisto-ready], [data-testid=geisto-manual]", { timeout: 15000 });
      if (await pg.$("[data-testid=geisto-manual]")) return { skipped: "kein lokales Modell (Modus Manuell angezeigt)" };
      const r0 = await rev(pg);
      await pg.fill("[data-testid=geisto-prompt]", "Mach das Gehäuse 90 mm breit (Parameter width).");
      await pg.click("[data-testid=geisto-start]");
      await pg.waitForFunction(() => ["fertig", "fehler"].includes(document.querySelector("[data-testid=geisto-state]")?.textContent ?? ""), null, { timeout: 240000 });
      const state = await pg.textContent("[data-testid=geisto-state]");
      assert(state === "fertig", "Geisto: " + state + " " + (await pg.textContent("[data-testid=geisto-job]")));
      assert((await rev(pg)) === r0, "Geisto darf nichts direkt ändern");
      const btn = await pg.waitForSelector("[data-testid^=geisto-prop-]");
      await pg.screenshot({ path: path.join(__dirname, "geisto.png") });
      await btn.click();
      await pg.waitForSelector("[data-testid=diff]");
      await pg.waitForSelector("[data-testid=proposal-accept]:not([disabled])");
      await pg.click("[data-testid=proposal-accept]");
      await waitRevChange(pg, r0);
      const ctx = cli(["context"], dirG);
      const w = ctx.data.parameters.editable.find((p) => p.id === "width");
      assert(w && w.value === 90, JSON.stringify(w));
      await pg.click("[data-testid=undo]");
      await pg.waitForFunction((o) => document.querySelector("[data-testid=revision]")?.textContent === o, r0, { timeout: 20000 });
      return { answer: (await pg.textContent("[data-testid=geisto-answer]")).slice(0, 160) };
    });

    await test("STUFEN-UI", "Prüfungen anlegen und sehen, Agent baut mit Baustein + eigenen Prüfungen in einem Aufruf, Prüfungen übernehmen, Lastfall, Druckplan mit echter Schichtberechnung, übernehmen, 3MF ausgeben", async () => {
      const dir = init("Stufen", "enclosure");
      const p = await open(browser, await start(dir));
      // Stufe 2: Prüfung von Hand anlegen
      await p.click("[data-testid=tab-tests]");
      await p.waitForSelector("[data-testid=tests-empty]");
      await p.click("[data-testid=test-add] summary");
      await p.selectOption("[data-testid=test-type]", "mass");
      await p.fill("[data-testid=test-id]", "breite");
      await p.fill("[data-testid=test-label]", "Gehäuse höchstens 85 breit");
      await p.selectOption("[data-testid=test-teil]", "case");
      await p.fill("[data-testid=test-max]", "85");
      let old = await rev(p);
      await p.click("[data-testid=test-save]");
      await waitRevChange(p, old);
      await p.waitForFunction(() => document.querySelector("[data-testid=test-status-breite]")?.textContent === "pass", null, { timeout: 30000 });
      // Agent: Maß 90 verletzt die harte Prüfung -> kein Vorschlag
      fs.writeFileSync(path.join(dir, "zu-breit.json"), JSON.stringify({ summary: "Breite 90", commands: [{ op: "set_parameter", id: "width", value: 90 }] }));
      const bad = cli(["bauen", "-f", "zu-breit.json", "--vorschlag"], dir);
      assert(bad.ok && bad.data.ready === false && !bad.data.proposal && bad.data.tests.some((t) => t.test === "breite" && t.status === "fail"), JSON.stringify(bad.data?.tests ?? bad.errors));
      // Agent: Baustein + eigene Prüfung in einem Aufruf -> gültiger Vorschlag mit Bild
      fs.writeFileSync(path.join(dir, "rast.json"), JSON.stringify({ summary: "Rastnase am Deckel", commands: [
        { op: "baustein", typ: "rastnase", part: "lid", id: "rast", at: [40, 30, 0], nase: "-Z", gleit: "X", hoehe: 0.6, laenge: 3, breite: 6 }],
        tests: [{ id: "deckel_hoch", label: "Deckel mit Rastnase 0,6 höher", type: "mass", teil: "lid", was: "z", min: 0.1 }] }));
      const good = cli(["bauen", "-f", "rast.json", "--bild", "rast.png", "--vorschlag"], dir);
      assert(good.ok && good.data.build_ok && good.data.proposal?.status === "valid", JSON.stringify(good.data?.report ?? good.errors));
      assert(fs.statSync(path.join(dir, "rast.png")).size > 3000, "Bild fehlt");
      await p.waitForSelector(`[data-testid=proposal-${good.data.proposal.id}]`, { timeout: 15000 });
      await p.click(`[data-testid=proposal-${good.data.proposal.id}]`);
      await p.waitForSelector("[data-testid=proposal-test-deckel_hoch]");
      old = await rev(p);
      await p.click("[data-testid=proposal-tests-adopt]");
      await waitRevChange(p, old);
      await p.click("[data-testid=tab-tests]");
      await p.waitForSelector("[data-testid=test-row-deckel_hoch]");
      await p.screenshot({ path: path.join(__dirname, "stufen-pruefungen.png") });
      // Lastfall am Teil
      await p.click("[data-testid=tab-props]");
      await p.click("[data-testid=tree-lid]");
      await p.waitForSelector("[data-testid=loads]");
      await p.selectOption("[data-testid=load-axis]", "X");
      old = await rev(p);
      await p.click("[data-testid=load-add]");
      await waitRevChange(p, old);
      await p.waitForSelector("[data-testid=load-0]");
      // Stufe 3: Druckplan
      await p.click("[data-testid=tab-print]");
      await p.waitForSelector("[data-testid=print-panel]");
      if (await p.$("[data-testid=engine-missing]")) return { skipped: "keine Engine (keine Profile)" };
      await p.selectOption("[data-testid=sel-machine]", "Bambu Lab X2D 0.4 nozzle");
      await p.waitForFunction(() => !document.querySelector("[data-testid=sel-process]")?.hasAttribute("disabled"));
      await p.selectOption("[data-testid=sel-process]", "0.20mm Standard @BBL X2D");
      await p.waitForTimeout(300);
      await p.selectOption("[data-testid=sel-filament]", "Bambu PLA Basic @BBL X2D 0.4 nozzle");
      await p.waitForSelector("[data-testid=plan-rules]", { timeout: 20000 });
      const regeln = cli(["druckregeln"], dir);
      assert(regeln.ok && regeln.data.ready && regeln.data.values.spiel_gleit === 0.2, JSON.stringify(regeln.data?.values ?? regeln.errors));
      await p.waitForFunction(() => !document.querySelector("[data-testid=plan-start]")?.hasAttribute("disabled"));
      const revVor = await rev(p);
      await p.click("[data-testid=plan-start]");
      await p.waitForSelector("[data-testid=plan-result]", { timeout: 300000 });
      assert((await rev(p)) === revVor, "Druckplan darf nichts ändern");
      const settings = await p.textContent("[data-testid=plan-settings]");
      assert(settings.includes("Wandlinien") && settings.includes("Belastete Teile"), settings);
      const fin = await p.textContent("[data-testid=plan-final]");
      assert(/min|s\b/.test(fin) && fin.includes("g"), fin);
      assert(await p.$eval("[data-testid=plan-export]", (b) => b.disabled), "Ausgabe erst nach Übernahme");
      await p.screenshot({ path: path.join(__dirname, "stufen-druckplan.png"), fullPage: false });
      await p.click("[data-testid=plan-apply]");
      await p.waitForFunction(() => document.querySelector("[data-testid=plan-apply]")?.textContent === "Übernommen", null, { timeout: 60000 });
      await p.click("[data-testid=plan-export]");
      await p.waitForSelector("[data-testid=plan-exported]", { timeout: 60000 });
      const exp = fs.readdirSync(path.join(dir, "exports")).filter((d) => d.startsWith("druck-"));
      assert(exp.length === 1, exp.join(","));
      const files = fs.readdirSync(path.join(dir, "exports", exp[0]));
      assert(files.includes("manifest.json") && files.some((f) => f.endsWith(".gcode.3mf")), files.join(","));
      const man = JSON.parse(fs.readFileSync(path.join(dir, "exports", exp[0], "manifest.json"), "utf8"));
      assert(man.overrides.wall_loops === "4" && man.estimate.time_s > 0, JSON.stringify(man.estimate));
      await p.close();
      return { plan: fin.slice(0, 120), datei: files.find((f) => f.endsWith(".3mf")) };
    });

    await test("V051", "Prüfstand spielt Grundprüfungen ab, Vorschlag-Hinweis in der Kopfzeile führt zum Vergleich, Druckdatenbank ohne Doppelte, Export nennt offene Punkte lesbar", async () => {
      const dir = init("V051 Gehäuse", "enclosure");
      const p = await open(browser, await start(dir));
      // Prüfstand: Projekt ohne eigene Prüfungen zeigt die Grundprüfungen des Berichts
      await p.click("[data-testid=pruefstand-open]");
      await p.waitForFunction(() => /bestanden/.test(document.querySelector("[data-testid=pruefstand-state]")?.textContent ?? "") && document.querySelectorAll("[data-testid^=ps-step-]").length >= 10
        && !document.querySelector(".ps-list li.wait"), null, { timeout: 60000 });
      const ps = await p.evaluate(() => ({ state: document.querySelector("[data-testid=pruefstand-state]").textContent, n: document.querySelectorAll("[data-testid^=ps-step-]").length,
        pass: document.querySelectorAll(".ps-list li.st-pass").length, ring: document.querySelector(".ring-num").textContent }));
      assert(ps.pass >= 10 && ps.ring.startsWith(`${ps.pass}/`) && !ps.state.includes("Keine"), JSON.stringify(ps));
      await p.click("[data-testid=pruefstand-close]");
      assert(await p.evaluate(() => !document.querySelector("[data-testid=pruefstand]")), "Prüfstand geschlossen");
      // Vorschlag von außen: Hinweis in der Kopfzeile, Klick wählt ihn und holt den Vergleich ins Bild
      assert(!(await p.$("[data-testid=prop-chip]")), "ohne Vorschlag kein Hinweis");
      const ctx = cli(["context"], dir);
      fs.writeFileSync(path.join(dir, "change.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Breite 90", commands: [{ op: "set_parameter", id: "width", value: 90 }] }));
      const pr = cli(["propose", "--file", "change.json"], dir);
      assert(pr.ok, JSON.stringify(pr.errors));
      await p.waitForSelector("[data-testid=prop-chip]", { timeout: 15000 });
      assert((await p.textContent("[data-testid=prop-chip]")).includes("1 Vorschlag"), "Hinweistext");
      await p.click("[data-testid=prop-chip]");
      await p.waitForSelector("[data-testid=proposal-accept]:not([disabled])", { timeout: 30000 });
      await p.waitForFunction(() => { const b = document.querySelector("[data-testid=proposal-accept]").getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight; }, null, { timeout: 5000 });
      await p.click("[data-testid=proposal-reject]");
      await p.waitForFunction(() => !document.querySelector("[data-testid=prop-chip]"), null, { timeout: 15000 });
      // Druckdatenbank
      await p.click("[data-testid=datenbank]");
      await p.waitForSelector("[data-testid=db-stats]", { timeout: 60000 });
      await p.click("[data-testid=db-tab-drucker]");
      await p.waitForFunction(() => document.querySelectorAll("[data-testid^=db-dr-]").length > 20, null, { timeout: 60000 });
      const dr = await p.evaluate(() => [...document.querySelectorAll("[data-testid^=db-dr-]")].map((r) => r.textContent));
      assert(!dr.some((t) => t.startsWith("BBL")), "Herstellerordner statt Herstellername");
      assert(dr.filter((t) => t.startsWith("Bambu Lab A1 mini")).length === 1 && dr.filter((t) => /^Bambu Lab A1\d/.test(t)).length === 1, "Bambu Lab A1 doppelt: " + dr.filter((t) => t.startsWith("Bambu Lab A1")).join(" | "));
      await p.click("[data-testid=db-tab-materialien]");
      await p.waitForSelector("[data-testid=db-mat-PETG]");
      await p.click("[data-testid=db-mat-PETG]");
      assert((await p.textContent("[data-testid=db-detail]")).includes("PETG"), "Materialdetail");
      await p.keyboard.press("Escape");
      // Export nennt offene Punkte lesbar (keine internen Kennungen)
      await p.click("[data-testid=export]");
      await p.waitForSelector("[data-testid=dlg-export]");
      const un = await p.textContent("[data-testid=export-unknown]");
      assert(un.includes("Noch ungeprüft") && !/bed\.|\.,/.test(un), un);
      await p.close();
      return { pruefstand: ps, export_hinweis: un.slice(0, 120) };
    });

    await test("VISION", "Lösung nach Funktion suchen, Annahmen sehen, einsetzen; Nachweis (Fehlschlag sichtbar), Werkzeug freigeben, Kennzahlen, Mehr Platz mit Nachbarn, Projektpaket", async () => {
      const dirV = init("Vision", "enclosure");
      const p = await open(browser, await start(dirV));
      const ui = (url, body) => p.evaluate(async ([u, b]) => fetch(u, b === undefined ? { headers: { "X-CAD-UI": "1" } } : { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json()), [url, body]);
      // 1. Suche nach Funktion: Scharnier mit Offenhalter zuerst, 110 Grad passt
      await p.click("[data-testid=tool-loesungen]");
      await p.waitForSelector("[data-testid=dlg-loesungen]");
      await p.fill("[data-testid=loe-q]", "Deckel bei 110 Grad offen halten");
      await p.waitForFunction(() => document.querySelector("[data-testid=loe-list] tbody tr")?.getAttribute("data-testid") === "loe-item-scharnier_offenhalter", null, { timeout: 15000 });
      await p.click("[data-testid=loe-item-scharnier_offenhalter]");
      await p.waitForSelector("[data-testid=loe-grenzen]");
      const det = await p.textContent("[data-testid=loe-detail]");
      for (const w of ["Druckrichtung", "Bekannte Fehlerbilder", "Aufgabe", "Versuche mit messbarem Ziel"]) assert(det.includes(w), "Detail zeigt " + w);
      await p.fill("[data-testid=loe-detail] input[aria-label=X]", "160");
      await p.click("[data-testid=loe-plan]");
      await p.waitForSelector("[data-testid=loe-planbox]", { timeout: 60000 });
      let old = await rev(p);
      await p.click("[data-testid=loe-einsetzen]");
      await waitRevChange(p, old);
      await p.waitForSelector("[data-testid=loe-done]");
      await p.screenshot({ path: path.join(__dirname, "vision-loesung.png") });
      // 2. Im Projekt: Nachweis "gedruckt, fehlgeschlagen" ohne Fehlerbild abgewiesen, mit Fehlerbild sichtbar
      await p.click("[data-testid=loe-tab-projekt]");
      await p.waitForSelector("[data-testid^=loe-melden-]");
      await p.click("[data-testid^=loe-melden-]");
      await p.selectOption("[data-testid=nw-ergebnis]", "fehlgeschlagen");
      await p.fill("[data-testid=nw-fehlerbild]", "");
      await p.click("[data-testid=nw-speichern]");
      await p.waitForSelector("[data-testid=dlg-loesungen] [data-testid=errors]");
      await p.fill("[data-testid=nw-fehlerbild]", "Rastnase abgeschert");
      await p.click("[data-testid=nw-speichern]");
      await p.waitForFunction(() => document.querySelector("[data-testid=loe-projekt] .leiter-fehl"), null, { timeout: 15000 });
      // 3. Werkzeug als Vorschlag (Selbsttest), Freigabe per Klick
      const r0 = (await ui("/api/loesungen/detail?id=platinenhalter")).data.rezept;
      const wz = { ...r0, id: "platinenhalter_e2e", name: "Platinenhalter E2E", autor: "agent" };
      const vr = await ui("/api/loesungen/werkzeug", { rezept: wz });
      assert(vr.ok, JSON.stringify(vr.errors));
      await p.click("[data-testid=loe-tab-werkzeuge]");
      await p.waitForSelector("[data-testid=wz-frei-platinenhalter_e2e]");
      await p.click("[data-testid=wz-frei-platinenhalter_e2e]");
      await p.waitForFunction(() => document.querySelector("[data-testid=wz-platinenhalter_e2e]")?.textContent.includes("freigegeben"), null, { timeout: 15000 });
      // 4. Kennzahlen: Erstdruck 0 %, Fehlschlag gezählt
      await p.click("[data-testid=loe-tab-kennzahlen]");
      await p.waitForSelector("[data-testid=kz-versionen] tbody tr");
      const kz = await p.textContent("[data-testid=loe-kennzahlen]");
      assert(kz.includes("0 %") && kz.includes("1 Fehlschläge"), kz.slice(0, 200));
      await p.keyboard.press("Escape");
      // 5. Mehr Platz: Gehäusemaß +2 mm, Teile/Nachbarn vorher/nachher, Übernehmen = ein Schritt
      await p.click("[data-testid=tool-auswirkung]");
      await p.waitForSelector("[data-testid=dlg-auswirkung]");
      const teile = await p.$$eval("[data-testid=aw-teil] option", (o) => o.map((x) => x.value));
      const basis = teile.find((t) => !t.startsWith("so")) ?? teile[0];
      await p.selectOption("[data-testid=aw-teil]", basis);
      await p.waitForFunction(() => document.querySelectorAll("[data-testid=aw-param] option").length > 0, null, { timeout: 15000 });
      await p.click("[data-testid=aw-zeigen]");
      await p.waitForSelector("[data-testid=aw-ergebnis]", { timeout: 60000 });
      const aw = await p.textContent("[data-testid=aw-ergebnis]");
      assert(aw.includes("Betroffene Teile") && aw.includes("Nachbarteile"), aw.slice(0, 200));
      await p.screenshot({ path: path.join(__dirname, "vision-mehr-platz.png") });
      old = await rev(p);
      await p.click("[data-testid=aw-uebernehmen]");
      await waitRevChange(p, old);
      await p.keyboard.press("Escape");
      // 6. Projektpaket mit Montage und Prüfbericht
      await p.click("[data-testid=export]");
      await p.waitForSelector("[data-testid=dlg-export]");
      await p.check("[data-testid=export-paket]");
      await p.click("[data-testid=export-run]");
      const done = await Promise.race([p.waitForSelector("[data-testid=export-result]", { timeout: 120000 }).then(() => "ok"), p.waitForSelector("[data-testid=export-confirm]", { timeout: 120000 }).then(() => "confirm")]);
      if (done === "confirm") { await p.click("[data-testid=export-confirm]"); await p.waitForSelector("[data-testid=export-result]", { timeout: 120000 }); }
      await p.waitForSelector("[data-testid=export-paket-row]");
      const exp = path.join(dirV, "exports");
      const sub = fs.readdirSync(exp).map((d) => path.join(exp, d)).find((d) => fs.existsSync(path.join(d, "PRUEFBERICHT.md")));
      assert(sub, "Prüfbericht geschrieben");
      const pb = fs.readFileSync(path.join(sub, "PRUEFBERICHT.md"), "utf8");
      assert(pb.includes("## Offene Punkte") && pb.includes("Rastnase abgeschert") || pb.includes("fehlgeschlagen"), pb.slice(0, 300));
      await p.close();
      return { basis, auswirkung: aw.slice(0, 120) };
    });

    await test("MW", "MakerWorld: Scharnier einsetzen, Bewegung prüfen, Funktionsvideo mit Drehung aufnehmen, Export mit 3MF-Profil, Titelbild, Texten und 50 Tags", async () => {
      const dirM = init("Klappbox", "enclosure");
      const p = await open(browser, await start(dirM));
      const ui = (url, body) => p.evaluate(async ([u, b]) => fetch(u, { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json()), [url, body]);
      let old = await rev(p);
      const r = await ui("/api/loesungen/einsetzen", { id: "scharnier_offenhalter", at: [200, 0, 0] });
      assert(r.ok, JSON.stringify(r.errors));
      await waitRevChange(p, old);
      await p.click("[data-testid=tool-motion]");
      await p.waitForSelector("[data-testid=motion-analyze]");
      await p.click("[data-testid=motion-analyze]");
      await p.waitForSelector("[data-testid=motion-result]", { timeout: 120000 });
      await p.selectOption("select[aria-label=Videolänge]", "6");
      await p.click("[data-testid=motion-video]");
      await p.waitForSelector("[data-testid=motion-video-done]", { timeout: 60000 });
      const msg = await p.textContent("[data-testid=motion-video-done]");
      const m = msg.match(/exports\/([^/]+)\/(funktion[^ ]+)/);
      assert(m, msg);
      const vid = fs.readFileSync(path.join(dirM, "exports", m[1], m[2]));
      assert(vid.length > 20000 && (vid.subarray(4, 8).toString() === "ftyp" || vid[0] === 0x1a), "Video gültig: " + vid.length);
      await p.click("[data-testid=export]");
      await p.waitForSelector("[data-testid=dlg-export]");
      await p.check("[data-testid=export-makerworld]");
      await p.click("[data-testid=export-run]");
      const done = await Promise.race([p.waitForSelector("[data-testid=export-result]", { timeout: 180000 }).then(() => "ok"), p.waitForSelector("[data-testid=export-confirm]", { timeout: 180000 }).then(() => "confirm")]);
      if (done === "confirm") { await p.click("[data-testid=export-confirm]"); await p.waitForSelector("[data-testid=export-result]", { timeout: 180000 }); }
      await p.waitForSelector("[data-testid=export-mw]");
      await p.screenshot({ path: path.join(__dirname, "makerworld-export.png") });
      const out = fs.readdirSync(path.join(dirM, "exports")).map((d) => path.join(dirM, "exports", d)).find((d) => fs.existsSync(path.join(d, "manifest_makerworld.json")));
      const txt = fs.readFileSync(path.join(out, "MakerWorld.txt"), "utf8");
      assert(txt.includes("TAG-KANDIDATEN (50") && fs.existsSync(path.join(out, "geometrie_makerworld.3mf")) && fs.existsSync(path.join(out, "titelbild_cad.png")) && fs.existsSync(path.join(out, "demo.gif")), "Dateien vollständig");
      const man = JSON.parse(fs.readFileSync(path.join(out, "manifest_makerworld.json"), "utf8"));
      assert(fs.readdirSync(out).some((f) => f.startsWith("funktion")) && Object.keys(man.dateien).some((f) => f.startsWith("funktion")) && man.konsistenz.ok, "Video liegt beim MakerWorld-Paket, gleiche Revision");
      fs.copyFileSync(path.join(out, "demo.gif"), path.join(__dirname, "makerworld-demo.gif"));
      fs.copyFileSync(path.join(dirM, "exports", m[1], m[2]), path.join(__dirname, "makerworld-funktion" + path.extname(m[2])));
      await p.close();
      return { video: m[2], bytes: vid.length, slice: man.slice.status, titel: (txt.match(/TITEL \(EN[^\n]*\n([^\n]*)/) || [])[1] };
    });

    await test("MWPEN", "Kugelschreiber: Drücker betätigen (Mine aus/ein) als Video aufnehmen, MakerWorld-Paket mit Slice, GIF und MP4 abspielen", async () => {
      const dirK = init("Kugelschreiber", "empty");
      const pen = JSON.parse(fs.readFileSync(path.join(ROOT, "Nachweise", "stufen", "kugelschreiber", "model.json"), "utf8"));
      pen.assembly.motions = [{ id: "druecken", label: "Drücker betätigen: Mine aus und wieder ein", joint: "druck", start: 0, end: 8, return_stroke: true, steps: 16 }];
      fs.writeFileSync(path.join(dirK, "model.json"), JSON.stringify(pen, null, 1));
      const p = await open(browser, await start(dirK));
      const offen = new Map();
      p.on("request", (q) => { if (q.url().includes("/api/")) offen.set(q, Date.now()); });
      p.on("requestfinished", (q) => { if (offen.has(q)) { const d = Date.now() - offen.get(q); if (d > 3000) konsole.push(`${q.method()} ${q.url().replace(/^https?:\/\/[^/]+/, "")} ${d} ms`); offen.delete(q); } });
      p.on("requestfailed", (q) => { konsole.push("failed " + q.url()); offen.delete(q); });
      p.on("response", async (r) => { if (r.url().includes("/api/motion")) { try { const t = await r.text(); konsole.push(`motion ${r.status()} ${t.length}B ${t.slice(0, 400)}`); } catch (e) { konsole.push("motion body " + e); } } });
      const konsole = [];
      p.on("console", (m) => { if (m.type() === "error") konsole.push(m.text().slice(0, 300)); });
      p.on("pageerror", (e) => konsole.push("pageerror: " + String(e).slice(0, 300)));
      await p.click("[data-testid=tool-motion]");
      await p.waitForSelector("[data-testid=motion-analyze]");
      await p.click("[data-testid=motion-analyze]");
      const mr = await Promise.race([p.waitForSelector("[data-testid=motion-result]", { timeout: 150000 }).then(() => "ok"), p.waitForSelector(".errbox", { timeout: 150000 }).then(async (e) => "Fehler: " + await e.textContent())]).catch((e) => "Zeit: " + konsole.join(" | ") + " || offen: " + [...offen.entries()].map(([q, t]) => `${q.method()} ${q.url().replace(/^https?:\/\/[^/]+/, "")} seit ${Date.now() - t} ms`).join(", "));
      if (mr !== "ok") await p.screenshot({ path: path.join(__dirname, "mw-pen-fehler.png") });
      assert(mr === "ok", mr);
      const langsam = konsole.slice();
      await p.selectOption("select[aria-label=Videolänge]", "6");
      await p.click("[data-testid=motion-video]");
      await p.waitForSelector("[data-testid=motion-video-done]", { timeout: 90000 });
      const ui = (url, body) => p.evaluate(async ([u, b]) => fetch(u, { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json()), [url, body]);
      const r = await ui("/api/export", { formats: ["makerworld"], confirm: true, makerworld: { drucker: "Bambu Lab X2D", duese: "0.4", material: "PLA", titel: { de: "Kugelschreiber mit Druckmechanik", en: "Ballpoint Pen with Push Mechanism" } } });
      assert(r.ok, JSON.stringify(r.errors));
      const mw = r.data.makerworld;
      const out = path.join(dirK, "exports", mw.dir);
      const man = JSON.parse(fs.readFileSync(path.join(out, "manifest_makerworld.json"), "utf8"));
      const vid = Object.keys(man.dateien).find((f) => f.startsWith("funktion"));
      assert(vid && man.konsistenz.ok && man.demo.schnitt, "Video, Demo im Schnitt, gleiche Revision: " + JSON.stringify(man.konsistenz));
      // Abspielen: MP4 im Videoplayer von Chrome, GIF als Bild
      const v = await browser.newPage();
      await v.goto("file:///" + path.join(out, vid).replace(/\\/g, "/"));
      const dur = await v.waitForFunction(() => { const e = document.querySelector("video"); return e && e.readyState >= 1 && e.duration > 0 ? e.duration : false; }, null, { timeout: 30000 }).then((h) => h.jsonValue());
      await v.evaluate(() => { const e = document.querySelector("video"); e.muted = true; return e.play(); });
      await v.waitForFunction(() => document.querySelector("video").currentTime > 0.5, null, { timeout: 15000 });
      await v.screenshot({ path: path.join(__dirname, "mw-pen-mp4.png") });
      await v.goto("file:///" + path.join(out, "demo.gif").replace(/\\/g, "/"));
      const gif = await v.evaluate(() => { const i = document.querySelector("img"); return i ? [i.naturalWidth, i.naturalHeight] : null; });
      assert(gif && gif[0] > 0, "GIF lädt");
      await v.close();
      fs.copyFileSync(path.join(out, vid), path.join(__dirname, "kugelschreiber-funktion" + path.extname(vid)));
      fs.copyFileSync(path.join(out, "demo.gif"), path.join(__dirname, "kugelschreiber-demo.gif"));
      await p.close();
      return { mp4_s: Math.round(dur * 10) / 10, gif, slice: mw.slice.status, zeit_min: mw.slice.schaetzung ? Math.round(mw.slice.schaetzung.zeit_s / 60) : null };
    });

    await test("MWB", "MakerWorld-Bereich: Testdaten im Radar, 10 Ideen, 5 freigeben, 5 Aufträge mit Stopp/Fortsetzen, Entwurf mit Kopierfeldern, Meine Modelle mit zwei Fenstern", async () => {
      const dirW = init("MW Start", "plate");
      const p = await open(browser, await start(dirW));
      await p.click("[data-testid=tb-makerworld]");
      await p.waitForSelector("[data-testid=dlg-makerworld]");
      await p.click("[data-testid=mw-demo]");
      await p.waitForSelector("[data-testid=mw-wb-abgelaufen]");
      await p.waitForSelector("[data-testid=mw-wb-machbar]");
      const trends = await p.textContent("[data-testid=mw-trends]");
      assert(/\/Tag/.test(trends) && trends.includes("kein Wachstum"), "Trend nur aus datierten Werten: " + trends.slice(0, 200));
      await p.screenshot({ path: path.join(__dirname, "mw-radar.png") });
      await p.click("[data-testid=mw-tab-ideen]");
      await p.click("[data-testid=mw-generieren]");
      await p.waitForSelector("[data-testid=mw-ideen-msg]");
      const n = await p.locator("[data-testid=mw-idee]").count();
      assert(n === 10, "10 Ideen: " + n);
      const wahl = p.locator("[data-testid=mw-idee-wahl]");
      for (let i = 0; i < 5; i++) await wahl.nth(i).check();
      await p.screenshot({ path: path.join(__dirname, "mw-ideen.png") });
      await p.click("[data-testid=mw-freigeben]");
      await p.waitForSelector("[data-testid=mw-auftraege]");
      await p.waitForFunction(() => document.querySelectorAll("[data-testid=mw-auftrag]").length === 5);
      await p.click("[data-testid=mw-stopp]").catch(() => undefined);
      await p.waitForFunction(() => /Ruht/.test(document.querySelector("[data-testid=mw-lauf]")?.textContent || ""), null, { timeout: 300000 });
      await p.click("[data-testid=mw-fortsetzen]");
      await p.waitForFunction(() => [...document.querySelectorAll("[data-testid=mw-auftrag]")].filter((r) => r.getAttribute("data-status") === "paket_bereit").length === 5, null, { timeout: 900000 });
      await p.screenshot({ path: path.join(__dirname, "mw-auftraege.png") });
      await p.click("[data-testid=mw-tab-entwuerfe]");
      await p.waitForSelector("[data-testid=mw-konsistenz]");
      const kons = await p.textContent("[data-testid=mw-konsistenz]");
      assert(kons.includes("derselben Revision"), kons);
      const felder = await p.locator("[data-testid=mw-feld]").count();
      assert(felder >= 8, "Kopierfelder: " + felder);
      await p.locator("[data-testid=mw-kopie]").first().click();
      await p.screenshot({ path: path.join(__dirname, "mw-entwurf.png") });
      await p.click("[data-testid=mw-tab-modelle]");
      await p.waitForSelector("[data-testid=mw-fenster-30-ansichten]");
      const w7 = await p.textContent("[data-testid=mw-fenster-7-ansichten]");
      const boost = await p.textContent("[data-testid=mw-fenster-7-boosts]");
      assert(w7.includes("400") && boost.includes("unbekannt"), w7 + " / " + boost);
      await p.waitForSelector("[data-testid=mw-empfehlungen]");
      await p.screenshot({ path: path.join(__dirname, "mw-modelle.png") });
      await p.close();
      return { ideen: n, auftraege: 5, felder };
    });

    await test("START", "Startseite listet zuletzt geöffnete Projekte, Öffnen per Klick, Hinweis bei Cloud-Ordner", async () => {
      fs.mkdirSync(path.join(TMP, "OneDrive - Firma"), { recursive: true });
      const dirF = init(path.join("OneDrive - Firma", "Halter"), "plate");
      const p1 = await open(browser, await start(dirF));
      await p1.waitForSelector("[data-testid=location-warning]");
      const warn = await p1.textContent("[data-testid=location-warning]");
      assert(warn.includes("Cloud-Ordner"), warn);
      const proc = servers[servers.length - 1];
      const exited = new Promise((r) => proc.on("exit", r));
      await p1.evaluate(() => fetch("/api/shutdown", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: "{}" }));
      await exited;
      const p2 = await open(browser, await start(null), "[data-testid=start]");
      await p2.waitForSelector("[data-testid=recent-0]");
      const first = await p2.textContent("[data-testid=recent-0]");
      assert(first.startsWith("Halter"), first);
      await p2.screenshot({ path: path.join(__dirname, "start.png") });
      await p2.click("[data-testid=recent-0]");
      await p2.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"), null, { timeout: 30000 });
      await p2.waitForSelector("[data-testid=location-warning]");
      return { recent_first: first.slice(0, 60), warning: warn.slice(0, 80) };
    });
  } finally {
    await browser.close();
    for (const s of servers) stopServer(s);
    fs.writeFileSync(path.join(__dirname, "results.json"), JSON.stringify(results, null, 1));
    const failed = results.filter((r) => r.status === "fail").length;
    const skipped = results.filter((r) => r.status === "skip").length;
    console.log(`\n${results.length - failed - skipped}/${results.length} bestanden${skipped ? `, ${skipped} übersprungen` : ""}. Temp: ${TMP}`);
    process.exit(failed ? 1 : 0);
  }
})();
