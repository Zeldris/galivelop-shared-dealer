//! The `gvsd-app` binary: opens the window of GVSDealer.
// Release builds on Windows open no console window (h6-instalador.md); debug builds keep it for the logs.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use freya::prelude::{LaunchConfig, launch};

fn main() {
    launch(LaunchConfig::new().with_window(gvsd_app::window()));
}
