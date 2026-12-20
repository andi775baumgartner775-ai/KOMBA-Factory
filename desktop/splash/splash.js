// Startseite des Rahmens. Zustand kommt als Abfrage (?zustand=…&detail=…&weiter=…) vom Rust-Rahmen.
(function () {
  const q = new URLSearchParams(location.search);
  const zustand = q.get("zustand") || "start";
  const detail = q.get("detail");
  const weiter = q.get("weiter");
  const titles = {
    start: "CAD-Kern startet …",
    neustart: "CAD-Dienst wird neu gestartet …",
    wiederhergestellt: "Wiederhergestellt",
    fehler: "KOMBA Factory kann nicht arbeiten",
  };
  document.getElementById("title").textContent = titles[zustand] || titles.start;
  if (detail) document.getElementById("detail").textContent = detail;
  const busy = zustand === "start" || zustand === "neustart";
  document.getElementById("activity").hidden = !busy;
  document.body.dataset.zustand = zustand;
  if (weiter === "1" && window.__TAURI__) {
    const a = document.getElementById("next");
    a.addEventListener("click", (ev) => {
      ev.preventDefault();
      a.setAttribute("aria-disabled", "true");
      window.__TAURI__.core.invoke("weiter").catch((e) => {
        document.getElementById("detail").textContent = "Weiter nicht möglich: " + e;
      });
    });
    a.textContent = zustand === "wiederhergestellt" ? "Weiterarbeiten" : "Weiter";
    document.getElementById("actions").hidden = false;
    a.focus();
  }
})();
