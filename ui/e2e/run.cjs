// Bedienungstests im echten Browser (Playwright, vorinstalliert) gegen den echten Dienst.
// Aufruf: node e2e/run.cjs   (aus ui/, Frontend vorher bauen)
// Deckt A02, A03, A04, A05, A10 (UI-Teil), A14 und Maus-Navigation ab. Ergebnis: e2e/results.json
const path = require("node:path");
const fs = require("node:fs");
const os = require("node:os");
const { spawn, execFileSync } = require("node:child_process");
let pw;
try { pw = require("playwright"); } catch { pw = require("/opt/node-tools/node_modules/playwright"); }

const ROOT = path.resolve(__dirname, "..", "..");
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "cadwb-e2e-"));
const env = { ...process.env, CADWB_STATE_DIR: path.join(TMP, "state"), CADWB_DEBUG: "1" };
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

const ONLY = process.env.ONLY ? process.env.ONLY.split(",") : null;
async function test(id, name, fn) {
  if (ONLY && !ONLY.includes(id)) return;
  const t0 = Date.now();
  try { const detail = await fn(); results.push({ id, name, status: "pass", ms: Date.now() - t0, detail }); console.log(`PASS ${id} ${name}`); }
  catch (e) { results.push({ id, name, status: "fail", ms: Date.now() - t0, error: String(e && e.stack || e) }); console.log(`FAIL ${id} ${name}\n  ${e && e.message}`); }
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
  execFileSync("npx", ["vite", "build"], { cwd: path.join(ROOT, "ui"), stdio: "ignore" });
  const browser = await pw.chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined, args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader"] });
  try {
    await test("LIB", "Scharnier prüfen, übernehmen und als digitale Vorlage sichern", async () => {
      const page = await open(browser, await start(init("Bibliothek", "empty")));
      const old = await rev(page);
      await page.getByTestId("tool-library").click();
      await page.getByLabel("Typ",{exact:true}).selectOption("reference");
      await page.getByLabel("Gruppe",{exact:true}).selectOption("Kugellager");
      await page.getByRole("searchbox").fill("608");
      await page.locator("select[name=recipe]").selectOption("ref_ball_608");
      await page.getByTestId("library-check").click();
      await page.getByTestId("library-result").filter({hasText:"V1"}).waitFor();
      await page.getByLabel("Typ",{exact:true}).selectOption("mechanism");
      await page.getByRole("searchbox").fill("");
      await page.locator("select[name=recipe]").selectOption("hinge");
      await page.locator("[data-testid=library-scene] canvas").waitFor();
      const playback = page.getByTestId("motion-play");
      await playback.click();
      assert(await playback.getAttribute("aria-label") === "Abspielen", "Animation pausieren");
      const slider = page.getByRole("slider", {name:"Bewegungsposition"});
      await slider.fill("0.5");
      await slider.press("ArrowRight");
      assert(await slider.inputValue() === "0.501", "Position per Tastatur");
      await page.screenshot({path:path.join(TMP,"library.png")});
      await page.getByTestId("library-check").click();
      await page.getByTestId("library-result").filter({hasText:"V2"}).waitFor();
      assert(await rev(page) === old, "Prüfung hat Modell verändert");
      await page.getByTestId("library-propose").click();
      await page.getByTestId("proposal-accept").click();
      await waitRevChange(page, old);
      await page.getByTestId("tool-library").click();
      await page.getByTestId("library").getByText("Druckanalyse", { exact:true }).click();
      await page.getByText("Drucklage prüfen", {exact:true}).click();
      await page.getByText("dünnste Stichprobe", {exact:false}).first().waitFor();
      await page.getByTestId("library").getByText("Projekt speichern", { exact:true }).click();
      await page.fill("input[name=label]", "Scharnier Test");
      await page.getByText("Lokal speichern", {exact:true}).click();
      await page.getByText("In der lokalen Bibliothek gespeichert.").waitFor();
      await page.close();
    });
    // ---------------------------------------------------------------- A02 + Navigation
    const dirA = init("A Gehäuse", "enclosure");
    const urlA = await start(dirA);
    const pa = await open(browser, urlA);

    await pa.screenshot({path:path.join(TMP,"work.png")});
    await test("NAV", "Maus: Verschieben, Orbit, Zoom, Einpassen ohne Kernelaufruf", async () => {
      const v = await pa.locator("[data-testid=viewer] canvas").boundingBox();
      const cx = v.x + v.width / 2, cy = v.y + v.height / 2;
      const c0 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      let reqs = 0;
      const onReq = (r) => { if (r.url().includes("/api/")) reqs++; };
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
      assert(reqs === 0, `Navigation darf keinen Dienstaufruf ausloesen (${reqs})`);
      for (const k of ["1", "5", "0"]) { await pa.keyboard.press(k); }
      await pa.waitForTimeout(350);
      return { fps_headless_swiftshader: Math.round(fps), api_requests_during_navigation: reqs };
    });

    await test("A02", "Gehaeusebreite in UI von 80 auf 90", async () => {
      const cam0 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      const t0 = Date.now();
      await setParam(pa, "width", "90");
      const ms = Date.now() - t0;
      const inner = num(await pa.textContent("[data-testid=pval-inner_w]"));
      const rim = num(await pa.textContent("[data-testid=pval-rim_out_w]"));
      assert(inner === 86, `Innenbreite ${inner}`);
      assert(rim === 85.6, `Rand aussen ${rim}`);
      await pa.click("[data-testid=tree-lid] .grow");
      const size = await pa.textContent("[data-testid=part-size]");
      assert(size.startsWith("90 × 50 × 5"), `Deckel ${size}`);
      const cam1 = await pa.evaluate(() => window.__cad.viewer.cameraState());
      assert(JSON.stringify(cam0) === JSON.stringify(cam1), "Kamera muss erhalten bleiben");
      return { inner_w: inner, rim_out_w: rim, lid_size: size, ui_roundtrip_ms: ms };
    });

    await test("PERF", "20 warme Massaenderungen ueber die UI (Median, P95)", async () => {
      const times = [];
      for (let i = 0; i < 20; i++) {
        const t0 = Date.now();
        await setParam(pa, "height", String(26 + (i % 5)));
        times.push(Date.now() - t0);
      }
      times.sort((a, b) => a - b);
      return { median_ms: times[10], p95_ms: times[18], max_ms: times[19], note: "inkl. Commit, Rebuild, Tessellierung, Pruefbericht-Anstoss und Neuzeichnen; Container ohne GPU" };
    });

    await test("A10-UI", "Worker beenden, zehn schnelle Aenderungen, UI bleibt bedienbar", async () => {
      await pa.evaluate(() => fetch("/api/debug/kill-worker", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/json" }, body: "{}" }));
      for (let i = 0; i < 10; i++) {
        const inp = pa.locator("[data-testid=param-input-depth]");
        await inp.click(); await inp.fill(String(51 + i)); await inp.press("Enter");
        await pa.waitForTimeout(30);
      }
      await pa.waitForTimeout(3500);
      // Fehlermeldung (Worker-Neustart) darf angezeigt werden, UI muss bedienbar bleiben und das Modell konsistent sein
      if (await pa.locator("[data-testid=toast-close]").count()) await pa.click("[data-testid=toast-close]");
      const model = JSON.parse(fs.readFileSync(path.join(dirA, "model.json"), "utf8"));
      const shown = await pa.inputValue("[data-testid=param-input-depth]");
      assert(num(shown) === model.parameters.depth.value, `UI ${shown} vs Datei ${model.parameters.depth.value}`);
      await setParam(pa, "depth", "60");
      const m2 = JSON.parse(fs.readFileSync(path.join(dirA, "model.json"), "utf8"));
      assert(m2.parameters.depth.value === 60, "Aenderung nach Neustart");
      return { depth_after_rapid: model.parameters.depth.value };
    });

    // ---------------------------------------------------------------- A03
    await test("A03", "Gleiche Aenderung als CLI-Vorschlag, Annahme in der UI", async () => {
      const dirUi = init("A03 ui", "enclosure");
      const dirCli = init("A03 cli", "enclosure");
      const url = await start(dirCli);
      const p = await open(browser, url);
      const ctx = cli(["context"], dirCli);
      fs.writeFileSync(path.join(dirCli, "change.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Breite 90", commands: [{ op: "set_parameter", id: "width", value: 90 }] }));
      const before = fs.readFileSync(path.join(dirCli, "model.json"), "utf8");
      const pr = cli(["propose", "--file", "change.json"], dirCli);
      assert(pr.ok, JSON.stringify(pr.errors));
      assert(fs.readFileSync(path.join(dirCli, "model.json"), "utf8") === before, "vor Annahme unveraendert");
      await p.reload(); await p.waitForSelector(`[data-testid=proposal-${pr.data.id}]`);
      await p.click(`[data-testid=proposal-${pr.data.id}]`);
      await p.waitForSelector("[data-testid=diff]");
      const old = await rev(p);
      await p.click("[data-testid=proposal-accept]");
      await waitRevChange(p, old);
      // dieselbe Aenderung per UI-Befehlsweg im zweiten Projekt (ohne Browser, gleicher Kern)
      const url2 = await start(dirUi);
      const p2 = await open(browser, url2);
      await setParam(p2, "width", "90");
      const a = fs.readFileSync(path.join(dirUi, "model.json"), "utf8");
      const b = fs.readFileSync(path.join(dirCli, "model.json"), "utf8");
      assert(a === b, "normalisierte Modelldaten muessen gleich sein");
      await p.close(); await p2.close();
      return { revision: await Promise.resolve(JSON.parse(cli(["context"], dirUi).revision ? JSON.stringify(cli(["context"], dirUi).revision) : "null")) };
    });

    // ---------------------------------------------------------------- A04 + A05
    const dirC = init("A04 Gehäuse", "enclosure");
    const urlC = await start(dirC);
    const pc = await open(browser, urlC);
    await test("A04", "Deckel pinnen, Spiel 0,25 vorschlagen, pruefen, verwerfen", async () => {
      await pc.click("[data-testid=view-mode]");
      await pc.selectOption("[data-testid=view-mode]", "assembly");
      await pc.click("[data-testid=tool-pin]");
      await clickWorld(pc, [40, 25, 27]); // Oberseite der Deckelplatte in Montagelage
      await pc.waitForSelector("[data-testid=dlg-pin]");
      await pc.fill("[data-testid=pin-text]", "Spiel auf 0,25 mm pro Seite erhoehen");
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
      assert(lid.size_new[0] === 80 && lid.size_new[1] === 50, "Aussenmasse unveraendert");
      await pc.reload(); await pc.waitForSelector(`[data-testid=proposal-${pr.data.id}]`);
      await pc.click(`[data-testid=proposal-${pr.data.id}]`);
      await pc.waitForSelector("[data-testid=diff-param-rim_out_w]");
      await pc.click("[data-testid=toggle-after]");
      await pc.waitForTimeout(500);
      await pc.click("[data-testid=toggle-before]");
      await pc.click("[data-testid=proposal-reject]");
      await pc.waitForTimeout(500);
      assert(fs.readFileSync(path.join(dirC, "model.json"), "utf8") === before, "Ablehnen ohne Nebenwirkung");
      return { rim_new: [rw.new, rd.new], proposal: pr.data.id };
    });

    await test("A05", "Waehrend offener Vorschau anderes Mass aendern -> Konflikt", async () => {
      const ctx = cli(["context"], dirC);
      fs.writeFileSync(path.join(dirC, "change.json"), JSON.stringify({ base_revision: ctx.revision, summary: "Spiel 0,25", commands: [{ op: "set_parameter", id: "clearance", value: 0.25 }] }));
      const pr = cli(["propose", "--file", "change.json"], dirC);
      await pc.reload(); await pc.waitForSelector(`[data-testid=proposal-${pr.data.id}]`);
      await pc.click(`[data-testid=proposal-${pr.data.id}]`);
      await pc.waitForSelector("[data-testid=diff]");
      // Benutzer aendert parallel ueber einen zweiten Tab die Hoehe
      const other = await pc.context().newPage();
      await other.goto(urlC); await other.waitForSelector("[data-testid=param-input-height]");
      await setParam(other, "height", "30");
      await other.close();
      await pc.click("[data-testid=proposal-accept]");
      await pc.waitForSelector("[data-testid=errors]");
      const err = await pc.textContent("[data-testid=errors]");
      assert(err.includes("REVISION_CONFLICT"), err);
      const m = JSON.parse(fs.readFileSync(path.join(dirC, "model.json"), "utf8"));
      assert(m.parameters.height.value === 30 && m.parameters.clearance.value === 0.2, "Benutzeraenderung bleibt");
      return { error: err.slice(0, 120) };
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
      // Bohrung: Oberseite anklicken, Dialog aus Flaechenauswahl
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
      if (!(await p.locator("[data-testid=act-chamfer]").count())) { await p.screenshot({ path: path.join(__dirname, "a14-debug.png") }); throw new Error("Kante nicht gewaehlt: " + ent.slice(0, 200)); }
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
      // editierbar: Fase in der Timeline anklicken und Mass aendern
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
      await p.getByLabel("3MF je Teil in Drucklage").check();
      await p.click("[data-testid=export-run]");
      await p.waitForSelector("[data-testid=export-result]", { timeout: 60000 });
      const exp = fs.readdirSync(path.join(dirD, "exports"));
      const files = fs.readdirSync(path.join(dirD, "exports", exp[0]));
      assert(files.includes("platte.3mf") && files.includes("platte.stl") && files.includes("stift.stl") && files.includes("assembly.step"), files.join(","));
      // Rueckgaengig
      await p.click("text=Schließen");
      old = await rev(p);
      await p.click("[data-testid=undo]");
      await waitRevChange(p, old);
      await p.screenshot({ path: path.join(process.env.CADWB_RESULTS || __dirname, "a14.png") });
      return { measured_mm: dist, files };
    });

    // ---------------------------------------------------------------- M4 / A08 / A12 in der Oberflaeche
    await test("M4-UI", "Favoriten, Druckraum, Referenzkoerper + ausgeblendetes Druckteil im Export (A08), Spieltest (A12), Drucknotiz, Variante", async () => {
      const dirE = init("M4 Gehäuse ä", "enclosure");
      const url = await start(dirE);
      const p = await open(browser, url);
      const palette = async (q) => { await p.keyboard.press("s"); await p.fill("[data-testid=palette] input", q); await p.keyboard.press("Enter"); };
      // Favorit mit abhaengigen Werten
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
      assert(coll.some((c) => (c.parts || []).includes("platine")), "Referenz bleibt pruefbar: " + JSON.stringify(coll.map((c) => [c.id, c.status])));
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
      assert((await rev(p)) === revBefore, "Spieltest aendert Revision nicht");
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
      assert(vm === fs.readFileSync(path.join(dirE, "model.json"), "utf8"), "Variante identisch, Quelle unberuehrt");
      return { bed: bed.map((c) => c.status), excluded: man.excluded, files, testfit: tf.slice(0, 160), variant: path.basename(vdir) };
    });

    // ---------------------------------------------------------------- Startseite: zuletzt geoeffnet + Speicherort-Hinweis
    await test("START", "Startseite listet zuletzt geoeffnete Projekte, Oeffnen per Klick, Hinweis bei Cloud-Ordner", async () => {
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
      await p2.getByRole("button",{name:"Animation pausieren"}).click();
      await p2.getByRole("button",{name:"Animation abspielen"}).waitFor();
      await p2.emulateMedia({reducedMotion:"reduce"});
      await p2.reload();
      await p2.getByRole("button",{name:"Animation abspielen"}).waitFor();
      const first = await p2.textContent("[data-testid=recent-0]");
      assert(first.startsWith("Halter"), first);
      await p2.screenshot({ path: path.join(process.env.CADWB_RESULTS || __dirname, "start.png") });
      await p2.click("[data-testid=recent-0]");
      await p2.waitForFunction(() => document.querySelector("[data-testid=revision]")?.textContent?.startsWith("r"), null, { timeout: 30000 });
      await p2.waitForSelector("[data-testid=location-warning]");
      return { recent_first: first.slice(0, 60), warning: warn.slice(0, 80) };
    });
  } finally {
    await browser.close();
    for (const s of servers) s.kill();
    fs.writeFileSync(path.join(process.env.CADWB_RESULTS || __dirname, "results.json"), JSON.stringify(results, null, 1));
    const failed = results.filter((r) => r.status !== "pass").length;
    console.log(`\n${results.length - failed}/${results.length} bestanden. Temp: ${TMP}`);
    process.exit(failed ? 1 : 0);
  }
})();
