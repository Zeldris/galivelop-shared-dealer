//! The `gvsd-app` binary: opens the window of GVSDealer.
use freya::prelude::{LaunchConfig, launch};

fn main() {
    launch(LaunchConfig::new().with_window(gvsd_app::window()));
}
