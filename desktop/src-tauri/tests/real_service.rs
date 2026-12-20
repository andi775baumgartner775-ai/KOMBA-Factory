//! Integrationstest gegen den echten CAD-Dienst aus dem Entwicklungsordner (Python/build123d/OCCT).
//! Belegt: Startlink + Projektereignis, Absturz wird als nicht angefordertes Ende gemeldet,
//! geordnetes Beenden über das Steuertoken endet mit Exitcode 0 und gibt die Projektsperre frei.

use std::path::PathBuf;
use std::sync::mpsc;
use std::time::Duration;

use komba_factory_lib::locate;
use komba_factory_lib::supervisor::{random_token, Running, ServiceEvent, ServiceSpec};

fn layout() -> Option<locate::ServiceLayout> {
    let here = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    locate::locate(None, Some(&here)).ok()
}

fn make_project(py: &PathBuf, root: &PathBuf, dir: &PathBuf) {
    let st = std::process::Command::new(py)
        .current_dir(root)
        .env("PYTHONPATH", root)
        .args(["-c", "import sys, pathlib; from cadwb.service.project import create_project; create_project(pathlib.Path(sys.argv[1]), 'plate')"])
        .arg(dir)
        .status()
        .expect("python");
    assert!(st.success());
}

fn wait_url(rx: &mpsc::Receiver<ServiceEvent>) -> (String, Vec<ServiceEvent>) {
    let mut seen = vec![];
    loop {
        let ev = rx
            .recv_timeout(Duration::from_secs(120))
            .expect("Dienst meldet sich nicht");
        if let ServiceEvent::Url(u) = &ev {
            return (u.clone(), seen);
        }
        assert!(
            !matches!(ev, ServiceEvent::Exited { .. }),
            "Dienst endete vor dem Start: {ev:?}"
        );
        seen.push(ev);
    }
}

fn wait_exit(rx: &mpsc::Receiver<ServiceEvent>) -> ServiceEvent {
    loop {
        let ev = rx
            .recv_timeout(Duration::from_secs(60))
            .expect("kein Ende gemeldet");
        if matches!(ev, ServiceEvent::Exited { .. }) {
            return ev;
        }
    }
}

#[test]
fn real_service_start_crash_and_orderly_shutdown() {
    let Some(l) = layout() else {
        eprintln!("Entwicklungsordner mit .venv nicht gefunden – Test übersprungen");
        return;
    };
    let tmp = std::env::temp_dir().join(format!("kf-real-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(&tmp).unwrap();
    let proj = tmp.join("Prüfteil ß");
    make_project(&l.python, &l.app_root, &proj);
    let spec = ServiceSpec {
        python: l.python.clone(),
        app_root: l.app_root.clone(),
        project: Some(proj.clone()),
        control_token: random_token(),
        log_file: Some(tmp.join("dienst.log")),
        extra_env: vec![(
            "CADWB_STATE_DIR".into(),
            tmp.join("state").to_string_lossy().into_owned(),
        )],
    };

    // 1. Start: Startlink und Projektereignis
    let (tx, rx) = mpsc::channel();
    let r = Running::start(&spec, tx).expect("Start");
    let (url, before) = wait_url(&rx);
    assert!(url.starts_with("http://127.0.0.1:"));
    let project_seen = before
        .iter()
        .any(|e| matches!(e, ServiceEvent::Project(p) if p.file_name() == proj.file_name()));
    assert!(project_seen, "Projektereignis fehlt: {before:?}");

    // 2. Absturz (hart beendet) wird als nicht angefordertes Ende gemeldet
    r.kill_hard();
    match wait_exit(&rx) {
        ServiceEvent::Exited {
            requested, code, ..
        } => {
            assert!(!requested);
            assert_ne!(code, Some(0));
        }
        _ => unreachable!(),
    }
    drop(r); // Job schließen: Worker-Reste enden mit

    // 3. Neustart mit demselben Projekt (Sperre des abgestürzten Dienstes ist frei) und geordnetes Beenden
    let (tx, rx) = mpsc::channel();
    let r = Running::start(&spec, tx).expect("Neustart");
    let (_url, _) = wait_url(&rx);
    r.shutdown(Duration::from_secs(20));
    match wait_exit(&rx) {
        ServiceEvent::Exited {
            requested,
            code,
            stderr_tail,
        } => {
            assert!(requested);
            assert_eq!(
                code,
                Some(0),
                "geordnetes Ende erwartet, stderr: {stderr_tail:?}"
            );
        }
        _ => unreachable!(),
    }
    let _ = std::fs::remove_dir_all(&tmp);
}
