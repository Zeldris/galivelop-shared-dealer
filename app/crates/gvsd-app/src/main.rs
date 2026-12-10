//! The `gvsd-app` binary: opens the window of GVSDealer.
// Release builds on Windows open no console window (h6-instalador.md); debug builds keep it for the logs.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use freya::prelude::{LaunchConfig, launch};

/// Takes out of the process what the AppImage's `AppRun` put there, so that no child inherits it.
#[cfg(target_os = "linux")]
fn clean_appimage_env() {
    let appdir = std::env::var_os("APPDIR");
    for (name, value) in gvsd_setup::clean_appimage_env(std::env::vars_os(), appdir.as_deref()) {
        // SAFETY: first thing in `main`, no other thread exists yet.
        unsafe {
            match value {
                Some(value) => std::env::set_var(name, value),
                None => std::env::remove_var(name),
            }
        }
    }
}

fn main() {
    #[cfg(target_os = "linux")]
    clean_appimage_env();
    launch(LaunchConfig::new().with_window(gvsd_app::window()));
}
