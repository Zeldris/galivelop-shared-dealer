//! GVSDealer desktop app: views over the `gvsd` CLI, which holds all the logic.
use freya::prelude::*;

pub mod strings;

/// The window of the app.
pub fn window() -> WindowConfig {
    WindowConfig::new(app).with_title(strings::APP_NAME)
}

/// The root component of the window.
pub fn app() -> impl IntoElement {
    rect()
        .expanded()
        .center()
        .child(label().text(strings::NO_REPO))
}
