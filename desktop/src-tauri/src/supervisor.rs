//! Aufsicht über den CAD-Dienst (Python, build123d/OCCT): Start, Ereigniszeilen, geordnetes Beenden,
//! kontrollierter Neustart nach Absturz. Keine Geometrielogik hier – nur Prozessführung.

use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use crate::job::Job;

/// Was der Dienst über stdout meldet bzw. was beim Prozess passiert.
#[derive(Debug, Clone, PartialEq)]
pub enum ServiceEvent {
    Url(String),
    Project(PathBuf),
    Exited {
        code: Option<i32>,
        requested: bool,
        stderr_tail: Vec<String>,
    },
}

/// Eine Zeile von stdout des Dienstes deuten (Startlink oder `KF-EVENT {json}`).
pub fn parse_line(line: &str) -> Option<ServiceEvent> {
    let line = line.trim();
    if line.starts_with("http://127.0.0.1:") && line.contains("/launch?k=") {
        return Some(ServiceEvent::Url(line.to_string()));
    }
    if let Some(rest) = line.strip_prefix("KF-EVENT ") {
        let v: serde_json::Value = serde_json::from_str(rest).ok()?;
        if v.get("event")?.as_str()? == "project" {
            return Some(ServiceEvent::Project(PathBuf::from(
                v.get("path")?.as_str()?,
            )));
        }
    }
    None
}

/// Port aus dem Startlink (für das geordnete Beenden).
pub fn port_of(url: &str) -> Option<u16> {
    let rest = url.strip_prefix("http://127.0.0.1:")?;
    rest.split('/').next()?.parse().ok()
}

/// Neustartregel: höchstens `max` Neustarts innerhalb von `window`, Wartezeit verdoppelt sich (1, 2, 4 … s, max 8 s).
#[derive(Debug)]
pub struct RestartPolicy {
    pub max: usize,
    pub window: Duration,
    history: VecDeque<Instant>,
}

impl RestartPolicy {
    pub fn new(max: usize, window: Duration) -> Self {
        RestartPolicy {
            max,
            window,
            history: VecDeque::new(),
        }
    }

    /// Wartezeit für den nächsten Neustart oder `None`, wenn zu viele Abstürze in kurzer Zeit.
    pub fn next_delay(&mut self, now: Instant) -> Option<Duration> {
        while let Some(&t) = self.history.front() {
            if now.duration_since(t) > self.window {
                self.history.pop_front();
            } else {
                break;
            }
        }
        if self.history.len() >= self.max {
            return None;
        }
        let n = self.history.len() as u32;
        self.history.push_back(now);
        Some(Duration::from_secs(1u64 << n.min(3)))
    }
}

/// Wie der Dienst gestartet wird.
#[derive(Debug, Clone)]
pub struct ServiceSpec {
    pub python: PathBuf,
    pub app_root: PathBuf,
    pub project: Option<PathBuf>,
    pub control_token: String,
    pub log_file: Option<PathBuf>,
    pub extra_env: Vec<(String, String)>,
}

impl ServiceSpec {
    pub fn command(&self) -> Command {
        let mut c = Command::new(&self.python);
        c.arg("-m").arg("cadwb.service.launcher");
        if let Some(p) = &self.project {
            c.arg(p);
        }
        c.args(["--no-browser", "--print-url"]);
        c.current_dir(&self.app_root)
            .env("PYTHONPATH", &self.app_root)
            .env("PYTHONUTF8", "1")
            .env("PYTHONIOENCODING", "utf-8")
            .env("PYTHONNOUSERSITE", "1")
            .env("KOMBA_FACTORY_SUPERVISED", "1")
            .env("KOMBA_FACTORY_CONTROL_TOKEN", &self.control_token)
            .env("KOMBA_FACTORY_PARENT_PID", std::process::id().to_string())
            .env_remove("PYTHONHOME")
            .env_remove("PYTHONSTARTUP")
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        for (k, v) in &self.extra_env {
            c.env(k, v);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            c.creation_flags(CREATE_NO_WINDOW);
        }
        c
    }
}

/// Ein laufender Dienst samt Prozessbaum (Job).
pub struct Running {
    child: Arc<Mutex<Child>>,
    _job: Job,
    url: Arc<Mutex<Option<String>>>,
    requested: Arc<Mutex<bool>>,
    control_token: String,
}

fn append_log(path: &Option<PathBuf>, line: &str) {
    if let Some(p) = path {
        if let Ok(mut f) = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(p)
        {
            let _ = writeln!(f, "{line}");
        }
    }
}

/// Logdatei kürzen: über 1 MiB wird sie nach `.1` verschoben.
pub fn rotate_log(path: &Path) {
    if let Ok(meta) = std::fs::metadata(path) {
        if meta.len() > 1024 * 1024 {
            let _ = std::fs::rename(path, path.with_extension("log.1"));
        }
    }
}

impl Running {
    /// Startet den Dienst. Ereignisse (Startlink, Projekt, Ende) gehen an `tx`.
    pub fn start(spec: &ServiceSpec, tx: Sender<ServiceEvent>) -> std::io::Result<Running> {
        let job = Job::new()?;
        let mut child = spec.command().spawn()?;
        if let Err(e) = job.assign(&child) {
            let _ = child.kill();
            return Err(e);
        }
        let stdout = child.stdout.take().expect("stdout");
        let stderr = child.stderr.take().expect("stderr");
        let child = Arc::new(Mutex::new(child));
        let url = Arc::new(Mutex::new(None));
        let requested = Arc::new(Mutex::new(false));
        let tail: Arc<Mutex<VecDeque<String>>> = Arc::new(Mutex::new(VecDeque::new()));

        let log = spec.log_file.clone();
        let tail_err = tail.clone();
        let err_thread = std::thread::spawn(move || {
            for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                append_log(&log, &line);
                let mut t = tail_err.lock().unwrap();
                t.push_back(line);
                if t.len() > 20 {
                    t.pop_front();
                }
            }
        });

        let (url2, child2, req2, tail2) =
            (url.clone(), child.clone(), requested.clone(), tail.clone());
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if let Some(ev) = parse_line(&line) {
                    if let ServiceEvent::Url(u) = &ev {
                        *url2.lock().unwrap() = Some(u.clone());
                    }
                    let _ = tx.send(ev);
                }
            }
            // stdout zu: Prozess endet. Auf Ende warten, ohne die Sperre dauerhaft zu halten.
            let code = loop {
                if let Ok(Some(st)) = child2.lock().unwrap().try_wait() {
                    break st.code();
                }
                std::thread::sleep(Duration::from_millis(50));
            };
            let _ = err_thread.join();
            let requested = *req2.lock().unwrap();
            let stderr_tail = tail2.lock().unwrap().iter().cloned().collect();
            let _ = tx.send(ServiceEvent::Exited {
                code,
                requested,
                stderr_tail,
            });
        });

        Ok(Running {
            child,
            _job: job,
            url,
            requested,
            control_token: spec.control_token.clone(),
        })
    }

    pub fn url(&self) -> Option<String> {
        self.url.lock().unwrap().clone()
    }

    pub fn has_exited(&self) -> bool {
        matches!(self.child.lock().unwrap().try_wait(), Ok(Some(_)))
    }

    /// Geordnet beenden: POST /api/shutdown mit Steuertoken, bis `grace` warten, sonst hart beenden.
    pub fn shutdown(&self, grace: Duration) {
        *self.requested.lock().unwrap() = true;
        if let Some(port) = self.url().as_deref().and_then(port_of) {
            let _ = post_shutdown(port, &self.control_token);
        }
        let t0 = Instant::now();
        while t0.elapsed() < grace {
            if self.has_exited() {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = self.child.lock().unwrap().kill();
    }

    /// Nur für Tests und den Notfall: Prozess sofort beenden (wie ein Absturz).
    pub fn kill_hard(&self) {
        let _ = self.child.lock().unwrap().kill();
    }
}

fn post_shutdown(port: u16, token: &str) -> std::io::Result<String> {
    let mut s = TcpStream::connect_timeout(&([127, 0, 0, 1], port).into(), Duration::from_secs(2))?;
    s.set_read_timeout(Some(Duration::from_secs(5)))?;
    let req = format!(
        "POST /api/shutdown HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-KF-Control: {token}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    );
    s.write_all(req.as_bytes())?;
    let mut buf = String::new();
    let _ = s.read_to_string(&mut buf);
    Ok(buf)
}

/// Zufälliges Steuertoken (64 Hex-Zeichen) aus dem Betriebssystem.
pub fn random_token() -> String {
    let mut b = [0u8; 32];
    getrandom::fill(&mut b).expect("Zufallsquelle des Betriebssystems");
    b.iter().map(|x| format!("{x:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_url_and_project_events() {
        assert_eq!(
            parse_line("http://127.0.0.1:5123/launch?k=abc\r\n"),
            Some(ServiceEvent::Url(
                "http://127.0.0.1:5123/launch?k=abc".into()
            ))
        );
        assert_eq!(
            parse_line(r#"KF-EVENT {"event": "project", "path": "C:\\Prüfung ß\\p"}"#),
            Some(ServiceEvent::Project(PathBuf::from("C:\\Prüfung ß\\p")))
        );
        assert_eq!(
            parse_line("CAD Workbench laeuft auf http://127.0.0.1:1"),
            None
        );
        assert_eq!(parse_line("KF-EVENT {kaputt"), None);
        assert_eq!(parse_line("http://evil.example/launch?k=1"), None);
    }

    #[test]
    fn port_from_url() {
        assert_eq!(port_of("http://127.0.0.1:5123/launch?k=abc"), Some(5123));
        assert_eq!(port_of("http://localhost:5123/"), None);
    }

    #[test]
    fn restart_policy_backs_off_and_gives_up() {
        let mut p = RestartPolicy::new(3, Duration::from_secs(60));
        let t = Instant::now();
        assert_eq!(p.next_delay(t), Some(Duration::from_secs(1)));
        assert_eq!(p.next_delay(t), Some(Duration::from_secs(2)));
        assert_eq!(p.next_delay(t), Some(Duration::from_secs(4)));
        assert_eq!(p.next_delay(t), None);
        // nach Ablauf des Fensters wieder erlaubt
        assert_eq!(
            p.next_delay(t + Duration::from_secs(61)),
            Some(Duration::from_secs(1))
        );
    }

    #[test]
    fn token_is_random_hex() {
        let a = random_token();
        let b = random_token();
        assert_eq!(a.len(), 64);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(a, b);
    }
}
