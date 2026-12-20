// Unter Windows ohne Konsolenfenster starten (auch im Debug-Build für echte Desktop-Tests).
#![cfg_attr(windows, windows_subsystem = "windows")]

fn main() {
    komba_factory_lib::run()
}
