//! GVSDealer desktop app: views over the `gvsd` CLI, which holds all the logic.
use std::path::Path;
use std::sync::Arc;

use freya::prelude::*;
use gvsd_client::Launcher;

pub mod layout;
pub mod model;
pub mod state;
pub mod strings;
pub mod views;

use model::{Model, Screen, SharedGvsd};
use state::StateFile;

/// What the app talks to: a client, or the program that was not found.
#[derive(Clone)]
pub enum Client {
    Ready(SharedGvsd),
    Missing(String),
}

impl Client {
    /// The `gvsd` of `GVSD_BIN` or of the PATH, if it is there.
    pub fn from_env() -> Self {
        let launcher = Launcher::from_env();
        let found = find_program(launcher.program(), std::env::var_os("PATH").as_deref());
        if found {
            Self::Ready(Arc::new(launcher))
        } else {
            Self::Missing(launcher.program().display().to_string())
        }
    }
}

/// Whether `program` can be found: a path as it is, a bare name in one of the folders of `path`.
pub fn find_program(program: &Path, path: Option<&std::ffi::OsStr>) -> bool {
    if program.components().count() > 1 || program.is_absolute() {
        return program.is_file();
    }
    path.into_iter()
        .flat_map(std::env::split_paths)
        .any(|dir| dir.join(program).is_file())
}

/// The window of the app, over the `gvsd` found and the state file of the system.
pub fn window() -> WindowConfig {
    let app = app(Client::from_env(), StateFile::default_location());
    WindowConfig::new(app).with_title(strings::APP_NAME)
}

/// Runs the queued calls off the UI thread; their answers come back to the model.
fn run_jobs(mut model: State<Model>) {
    // Reading subscribes to the model; it is written only when there is something to take.
    if !model.read().has_jobs() {
        return;
    }
    let jobs = model.write().take_jobs();
    for job in jobs {
        spawn_in_window(async move {
            let outcome = blocking::unblock(move || job.run()).await;
            model.write().apply(outcome);
        });
    }
}

/// The root component of the window, over `client` and the state file it is given.
pub fn app(client: Client, state_file: Option<StateFile>) -> impl Fn() -> Element + 'static {
    move || match &client {
        Client::Missing(program) => views::missing(program).into_element(),
        Client::Ready(client) => ready(client, state_file.as_ref()),
    }
}

fn ready(client: &SharedGvsd, state_file: Option<&StateFile>) -> Element {
    let model = use_state(|| Model::load(client.clone(), state_file.cloned()));
    use_provide_context(move || model);
    use_side_effect(move || run_jobs(model));
    let screen = match model.read().screen() {
        Screen::Repos => views::ReposView.into_element(),
        Screen::Inbox => views::InboxView.into_element(),
        Screen::Messages => views::MessagesView.into_element(),
        Screen::Detail => views::DetailView.into_element(),
    };
    rect()
        .expanded()
        .background(Color::from_rgb(30, 31, 36))
        .color(Color::from_rgb(230, 230, 230))
        .child(views::Bar)
        .child(
            rect()
                .width(Size::fill())
                .padding(layout::PADDING)
                .child(screen),
        )
        .into_element()
}
