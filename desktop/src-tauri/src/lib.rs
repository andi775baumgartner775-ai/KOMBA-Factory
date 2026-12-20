//! KOMBA Factory – Desktop-Rahmen (Rust/Tauri 2).
//!
//! Zuständigkeiten hier: Fenster, Einzelinstanz, Aufsicht über den CAD-Dienst (Start, Neustart, Beenden,
//! Prozessbaum, Speichergrenze), Protokoll. Konstruktion, Prüfung und Export liegen im CAD-Dienst
//! (Python/build123d/OCCT), die Arbeitsfläche ist dessen Oberfläche (React/Three.js).

pub mod job;
pub mod locate;
pub mod supervisor;

use std::path::PathBuf;
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, WebviewWindow};

use supervisor::{RestartPolicy, Running, ServiceEvent, ServiceSpec};

/// Startseite des Rahmens (mitgeliefert) mit Zustand und optionalem Weiter-Link.
fn splash_url(state: &str, detail: &str, next: Option<&str>) -> String {
    let base = if cfg!(windows) {
        "http://tauri.localhost/index.html"
    } else {
        "tauri://localhost/index.html"
    };
    let mut u = format!("{base}?zustand={}&detail={}", enc(state), enc(detail));
    if let Some(n) = next {
        u.push_str("&weiter=");
        u.push_str(&enc(n));
    }
    u
}

fn enc(s: &str) -> String {
    let mut out = String::new();
    for b in s.as_bytes() {
        match *b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(*b as char)
            }
            _ => out.push_str(&format!("%{b:02X}")),
        }
    }
    out
}

fn navigate(win: &WebviewWindow, url: &str) {
    if let Ok(u) = url.parse() {
        let _ = win.navigate(u);
    }
}

pub struct Shared {
    running: Mutex<Option<Running>>,
    allowed_port: Mutex<Option<u16>>,
    /// Startlink, der nach einem Hinweis erst auf Knopfdruck geöffnet wird.
    pending_url: Mutex<Option<String>>,
}

/// „Weiter“ auf der Startseite: der Rahmen navigiert selbst (eine Verlinkung von der Startseite wäre für den
/// Dienst eine seitenübergreifende Anfrage und wird dort zu Recht abgewiesen).
#[tauri::command]
fn weiter(app: tauri::AppHandle, shared: tauri::State<'_, Arc<Shared>>) -> Result<(), String> {
    let url = shared
        .pending_url
        .lock()
        .unwrap()
        .take()
        .ok_or("Kein Ziel vorhanden")?;
    let win = app.get_webview_window("main").ok_or("Fenster fehlt")?;
    navigate(&win, &url);
    Ok(())
}

fn log_dir(app: &tauri::AppHandle) -> Option<PathBuf> {
    let d = app.path().app_local_data_dir().ok()?.join("logs");
    std::fs::create_dir_all(&d).ok()?;
    Some(d)
}

/// Startet den Dienst, verfolgt seine Ereignisse und startet ihn nach einem Absturz kontrolliert neu.
fn supervise(app: tauri::AppHandle, shared: Arc<Shared>, base: ServiceSpec) {
    let win = match app.get_webview_window("main") {
        Some(w) => w,
        None => return,
    };
    let mut spec = base;
    let mut policy = RestartPolicy::new(4, Duration::from_secs(120));
    let mut last_project: Option<PathBuf> = spec.project.clone();
    let mut notice: Option<String> = None;
    loop {
        spec.project = last_project.clone();
        let (tx, rx) = mpsc::channel();
        let running = match Running::start(&spec, tx) {
            Ok(r) => r,
            Err(e) => {
                navigate(
                    &win,
                    &splash_url(
                        "fehler",
                        &format!("CAD-Dienst ließ sich nicht starten: {e}"),
                        None,
                    ),
                );
                return;
            }
        };
        *shared.running.lock().unwrap() = Some(running);
        let started = Instant::now();
        let mut url_seen = false;
        let exit = loop {
            match rx.recv_timeout(Duration::from_millis(500)) {
                Ok(ServiceEvent::Url(u)) => {
                    url_seen = true;
                    *shared.allowed_port.lock().unwrap() = supervisor::port_of(&u);
                    match notice.take() {
                        Some(msg) => {
                            *shared.pending_url.lock().unwrap() = Some(u.clone());
                            navigate(&win, &splash_url("wiederhergestellt", &msg, Some("1")));
                        }
                        None => navigate(&win, &u),
                    }
                }
                Ok(ServiceEvent::Project(p)) => last_project = Some(p),
                Ok(ev @ ServiceEvent::Exited { .. }) => break ev,
                Err(mpsc::RecvTimeoutError::Timeout) => {
                    if !url_seen && started.elapsed() > Duration::from_secs(180) {
                        if let Some(r) = shared.running.lock().unwrap().as_ref() {
                            r.kill_hard();
                        }
                    }
                }
                Err(mpsc::RecvTimeoutError::Disconnected) => {
                    break ServiceEvent::Exited {
                        code: None,
                        requested: false,
                        stderr_tail: vec![],
                    }
                }
            }
        };
        shared.running.lock().unwrap().take();
        let ServiceEvent::Exited {
            code,
            requested,
            stderr_tail,
        } = exit
        else {
            unreachable!()
        };
        if requested {
            return; // Rahmen beendet sich gerade selbst
        }
        if code == Some(0) {
            // In der Arbeitsfläche „Beenden“ gewählt: App schließen.
            app.exit(0);
            return;
        }
        // Projekt ließ sich nicht öffnen (2) oder ist woanders geöffnet (3): ohne Projekt weiter, Grund zeigen.
        if !url_seen && last_project.is_some() && matches!(code, Some(2) | Some(3)) {
            let why = stderr_tail.last().cloned().unwrap_or_default();
            notice = Some(format!(
                "Das Projekt konnte nicht geöffnet werden{}. Die Startseite ist geöffnet; das Projekt bleibt unverändert.",
                if why.is_empty() { String::new() } else { format!(": {why}") }
            ));
            last_project = None;
            continue;
        }
        let detail = format!(
            "Der CAD-Dienst wurde unerwartet beendet (Exitcode {}). Ihr Projekt ist gespeichert; nicht übernommene Eingaben gehen verloren.",
            code.map(|c| c.to_string()).unwrap_or_else(|| "unbekannt".into())
        );
        match policy.next_delay(Instant::now()) {
            Some(delay) => {
                navigate(&win, &splash_url("neustart", &detail, None));
                std::thread::sleep(delay);
                notice = Some(format!("{detail} Der Dienst wurde neu gestartet und das letzte Projekt wieder geöffnet."));
            }
            None => {
                navigate(
                    &win,
                    &splash_url(
                        "fehler",
                        &format!("{detail} Mehrere Abstürze in kurzer Zeit – automatischer Neustart angehalten. Protokoll: %LOCALAPPDATA%\\de.komba.factory\\logs\\dienst.log"),
                        None,
                    ),
                );
                return;
            }
        }
    }
}

/// Erlaubte Ziele im Fenster: eigene Startseite und der eigene lokale Dienst (genau sein Port).
pub fn navigation_allowed(url: &tauri::Url, port: Option<u16>) -> bool {
    match (url.scheme(), url.host_str()) {
        ("tauri", Some("localhost")) => true,
        ("http", Some("tauri.localhost")) | ("https", Some("tauri.localhost")) => true,
        ("http", Some("127.0.0.1")) => port.is_some() && url.port() == port,
        _ => false,
    }
}

pub fn run() {
    let project_arg: Option<PathBuf> = std::env::args_os()
        .nth(1)
        .map(PathBuf::from)
        .filter(|p| p.is_dir());
    let shared = Arc::new(Shared {
        running: Mutex::new(None),
        allowed_port: Mutex::new(None),
        pending_url: Mutex::new(None),
    });
    let shared_setup = shared.clone();
    let shared_exit = shared.clone();

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .manage(shared.clone())
        .invoke_handler(tauri::generate_handler![weiter])
        .setup(move |app| {
            let handle = app.handle().clone();
            let nav = shared_setup.clone();
            let win = tauri::WebviewWindowBuilder::new(
                app,
                "main",
                tauri::WebviewUrl::App("index.html".into()),
            )
            .title("KOMBA Factory")
            .inner_size(1440.0, 900.0)
            .min_inner_size(960.0, 600.0)
            .center()
            .on_navigation(move |url| navigation_allowed(url, *nav.allowed_port.lock().unwrap()))
            .build()?;
            let resource_dir = app.path().resource_dir().ok();
            let exe_dir = std::env::current_exe()
                .ok()
                .and_then(|p| p.parent().map(|d| d.to_path_buf()));
            let layout = match locate::locate(resource_dir.as_deref(), exe_dir.as_deref()) {
                Ok(l) => l,
                Err(e) => {
                    navigate(&win, &splash_url("fehler", &e, None));
                    return Ok(());
                }
            };
            let log_file = log_dir(&handle).map(|d| {
                let f = d.join("dienst.log");
                supervisor::rotate_log(&f);
                f
            });
            let spec = ServiceSpec {
                python: layout.python,
                app_root: layout.app_root,
                project: project_arg.clone(),
                control_token: supervisor::random_token(),
                log_file,
                extra_env: vec![],
            };
            let shared_thread = shared_setup.clone();
            std::thread::spawn(move || supervise(handle, shared_thread, spec));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("KOMBA Factory konnte nicht starten");

    app.run(move |_app, event| {
        if let RunEvent::Exit = event {
            if let Some(r) = shared_exit.running.lock().unwrap().take() {
                r.shutdown(Duration::from_secs(8));
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn splash_url_encodes_umlauts_and_next() {
        let u = splash_url("neustart", "Größe ß", Some("ja & nein"));
        assert!(u.contains("detail=Gr%C3%B6%C3%9Fe%20%C3%9F"));
        assert!(u.contains("weiter=ja%20%26%20nein"));
    }

    #[test]
    fn navigation_only_own_pages_and_own_port() {
        let ok = |s: &str, p: Option<u16>| navigation_allowed(&s.parse().unwrap(), p);
        assert!(ok("http://tauri.localhost/index.html?zustand=start", None));
        assert!(ok("http://127.0.0.1:5000/launch?k=x", Some(5000)));
        assert!(!ok("http://127.0.0.1:5001/", Some(5000)));
        assert!(!ok("http://127.0.0.1:5000/", None));
        assert!(!ok("https://example.com/", Some(5000)));
        assert!(!ok("http://localhost:5000/", Some(5000)));
        assert!(!ok("file:///C:/Windows/", Some(5000)));
    }
}
