//! Findet die Python-Laufzeit und den CAD-Kern (Paket `cadwb`).
//! Reihenfolge: Umgebungsvariablen → mitgeliefertes Paket (Ressourcen) → Entwicklungsordner.

use std::path::{Path, PathBuf};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ServiceLayout {
    pub python: PathBuf,
    pub app_root: PathBuf,
    pub origin: &'static str,
}

fn python_in(dir: &Path) -> Option<PathBuf> {
    let candidates = if cfg!(windows) {
        vec![
            dir.join("python.exe"),
            dir.join("Scripts").join("python.exe"),
        ]
    } else {
        vec![
            dir.join("bin").join("python3"),
            dir.join("bin").join("python"),
        ]
    };
    candidates.into_iter().find(|p| p.is_file())
}

fn is_app_root(dir: &Path) -> bool {
    dir.join("cadwb")
        .join("service")
        .join("launcher.py")
        .is_file()
}

/// Sucht vom Startordner aufwärts nach dem Entwicklungsordner (pyproject.toml + cadwb/ + .venv).
pub fn find_dev_root(start: &Path) -> Option<PathBuf> {
    let mut cur = Some(start);
    while let Some(dir) = cur {
        if dir.join("pyproject.toml").is_file() && is_app_root(dir) && dir.join(".venv").is_dir() {
            return Some(dir.to_path_buf());
        }
        cur = dir.parent();
    }
    None
}

pub fn locate(
    resource_dir: Option<&Path>,
    exe_dir: Option<&Path>,
) -> Result<ServiceLayout, String> {
    if let (Some(py), Some(app)) = (
        std::env::var_os("KOMBA_FACTORY_PYTHON"),
        std::env::var_os("KOMBA_FACTORY_APP"),
    ) {
        let (python, app_root) = (PathBuf::from(py), PathBuf::from(app));
        if python.is_file() && is_app_root(&app_root) {
            return Ok(ServiceLayout {
                python,
                app_root,
                origin: "Umgebung",
            });
        }
        return Err(
            "KOMBA_FACTORY_PYTHON/KOMBA_FACTORY_APP zeigen nicht auf eine gültige Laufzeit".into(),
        );
    }
    if let Some(res) = resource_dir {
        let app_root = res.join("app");
        if let Some(python) = python_in(&res.join("runtime")) {
            if is_app_root(&app_root) {
                return Ok(ServiceLayout {
                    python,
                    app_root,
                    origin: "Paket",
                });
            }
        }
    }
    if let Some(exe) = exe_dir {
        if let Some(root) = find_dev_root(exe) {
            if let Some(python) = python_in(&root.join(".venv")) {
                return Ok(ServiceLayout {
                    python,
                    app_root: root,
                    origin: "Entwicklung",
                });
            }
        }
    }
    Err(
        "CAD-Kern nicht gefunden: weder mitgelieferte Laufzeit noch Entwicklungsordner mit .venv"
            .into(),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmpdir(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("kf-locate-{}-{}", name, std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn touch(p: &Path) {
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(p, b"").unwrap();
    }

    #[test]
    fn packaged_layout_preferred() {
        let res = tmpdir("paket");
        touch(&res.join("app/cadwb/service/launcher.py"));
        let py = if cfg!(windows) {
            res.join("runtime/python.exe")
        } else {
            res.join("runtime/bin/python3")
        };
        touch(&py);
        let l = locate(Some(&res), None).unwrap();
        assert_eq!(l.origin, "Paket");
        assert_eq!(l.python, py);
    }

    #[test]
    fn dev_root_found_upwards() {
        let root = tmpdir("dev");
        touch(&root.join("pyproject.toml"));
        touch(&root.join("cadwb/service/launcher.py"));
        let py = if cfg!(windows) {
            root.join(".venv/Scripts/python.exe")
        } else {
            root.join(".venv/bin/python3")
        };
        touch(&py);
        let exe = root.join("desktop/src-tauri/target/debug");
        std::fs::create_dir_all(&exe).unwrap();
        let l = locate(None, Some(&exe)).unwrap();
        assert_eq!(l.origin, "Entwicklung");
        assert_eq!(l.app_root, root);
    }

    #[test]
    fn missing_layout_is_clear_error() {
        let d = tmpdir("leer");
        let e = locate(Some(&d), Some(&d)).unwrap_err();
        assert!(e.contains("nicht gefunden"));
    }
}
