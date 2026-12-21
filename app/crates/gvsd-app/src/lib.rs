//! GVSDealer desktop app: views over the `gvsd` CLI, which holds all the logic.
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use freya::prelude::*;
use gvsd_client::Launcher;

pub mod autostart;
pub mod layout;
pub mod model;
#[cfg(target_os = "linux")]
pub mod portal;
pub mod setup;
pub mod state;
pub mod strings;
pub mod tokens;
pub mod update;
pub mod update_check;
pub mod updater;
pub mod views;
pub mod vigia;
pub mod vigia_run;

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
        let launcher = initial_from_env();
        let path = std::env::var_os("PATH").unwrap_or_default();
        let found = find_program(launcher.program(), Some(&setup::absolute_entries(&path)));
        if found {
            Self::Ready(Arc::new(launcher))
        } else {
            Self::Missing(launcher.program().display().to_string())
        }
    }
}

/// [`setup::initial_client`] of the `GVSD_BIN` of this process.
fn initial_from_env() -> Launcher {
    setup::initial_client(std::env::var_os("GVSD_BIN").as_deref())
}

/// Whether `program` can be found: a path as it is, a bare name in one of the folders of `path`; on Windows,
/// also with the extensions of `PATHEXT` (`gvsd` is `gvsd.exe` there).
pub fn find_program(program: &Path, path: Option<&std::ffi::OsStr>) -> bool {
    let pathext = std::env::var_os("PATHEXT");
    search(program, path, cfg!(windows).then_some(pathext.as_deref()))
}

/// The search of [`find_program`]: `windows` is `Some(PATHEXT)` on Windows (`None` there means the default).
pub fn search(
    program: &Path,
    path: Option<&std::ffi::OsStr>,
    windows: Option<Option<&std::ffi::OsStr>>,
) -> bool {
    locate(program, path, windows).is_some()
}

/// The file [`search`] finds; on Windows, each extension before the bare name (as `cmd` does).
pub fn locate(
    program: &Path,
    path: Option<&std::ffi::OsStr>,
    windows: Option<Option<&std::ffi::OsStr>>,
) -> Option<PathBuf> {
    let mut names = Vec::new();
    if let Some(pathext) = windows {
        let exts = pathext
            .and_then(std::ffi::OsStr::to_str)
            .unwrap_or(".EXE;.CMD;.BAT;.COM");
        for ext in exts.split(';').filter(|ext| !ext.is_empty()) {
            let mut name = program.as_os_str().to_owned();
            name.push(ext);
            names.push(PathBuf::from(name));
        }
    }
    names.push(program.to_path_buf());
    if program.components().count() > 1 || program.is_absolute() {
        return names.into_iter().find(|name| name.is_file());
    }
    path.into_iter()
        .flat_map(std::env::split_paths)
        .find_map(|dir| {
            names
                .iter()
                .map(|name| dir.join(name))
                .find(|file| file.is_file())
        })
}

/// The monogram of the window (docs/marca.md, R2).
const WINDOW_ICON: &[u8] = include_bytes!("../assets/icono-256.png");

/// The window of the app, over the `gvsd` found and the state file of the system.
pub fn window() -> WindowConfig {
    // Whether the system gives a theme. On Linux winit gives none and the portal does (dark until it answers);
    // elsewhere winit is asked once the window exists.
    let system_theme = Arc::new(AtomicBool::new(cfg!(target_os = "linux")));
    let app = prepared_app(
        Arc::new(setup::System),
        Arc::new(initial_from_env()),
        StateFile::default_location(),
    );
    #[cfg(target_os = "linux")]
    let app = portal::followed(portal::Portal::watch(), app);
    let app = themed(system_theme.clone(), app);
    let (width, height) = layout::WINDOW_SIZE;
    let (min_width, min_height) = layout::WINDOW_MIN_SIZE;
    WindowConfig::new(app)
        .with_title(strings::APP_NAME)
        .with_icon(LaunchConfig::window_icon(WINDOW_ICON))
        // Wayland ignores the window icon: it takes the one of the `.desktop` file of this name.
        .with_app_id("gvsd-app")
        .with_size(width, height)
        .with_min_size(min_width, min_height)
        .with_background(tokens::DARK.fondo.color())
        .with_window_handle(move |window| {
            if !cfg!(target_os = "linux") {
                system_theme.store(window.theme().is_some(), Ordering::Relaxed);
            }
        })
}

/// `app` in the theme of the system; `given` says whether there is one (see [`tokens::SystemTheme`]).
pub fn themed<E: IntoElement>(
    given: Arc<AtomicBool>,
    app: impl Fn() -> E + 'static,
) -> impl Fn() -> Element + 'static {
    move || {
        use_provide_context(|| tokens::SystemTheme(given.load(Ordering::Relaxed)));
        app().into_element()
    }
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

/// How often the open window looks at its focus and at whether its refresh is due.
const WINDOW_LOOK: std::time::Duration = std::time::Duration::from_secs(1);

/// Refreshes the Buzón of the open window when it gets the focus and every interval of the Vigía's frequency,
/// by itself (it never talks to the Vigía). The model is written only when a refresh is due.
fn watch_window(mut model: State<Model>) {
    spawn_in_window(async move {
        loop {
            timer(WINDOW_LOOK).await;
            let focused = *Platform::get().current_window().is_app_focused.peek();
            let now = std::time::Instant::now();
            let (due, changed) = {
                let model = model.peek();
                (
                    model.window_refresh_due(focused, now),
                    model.focus_changed(focused),
                )
            };
            if due || changed {
                model.write().window_tick(focused, now);
            }
        }
    });
}

/// The root component of the window, over `client` and the state file it is given.
pub fn app(client: Client, state_file: Option<StateFile>) -> impl Fn() -> Element + 'static {
    move || match &client {
        Client::Missing(program) => views::missing(program).into_element(),
        Client::Ready(client) => ready(client, state_file.as_ref()),
    }
}

/// The root component of the app as it ships: it runs the checks of `preparer` first and talks to the `gvsd` they
/// pick (`client` until then), opening in Preparación while something necessary is missing.
pub fn prepared_app(
    preparer: setup::SharedPrepare,
    client: SharedGvsd,
    state_file: Option<StateFile>,
) -> impl Fn() -> Element + 'static {
    move || {
        let model = use_state(|| {
            Model::load_prepared(client.clone(), state_file.clone(), preparer.clone())
        });
        root(model)
    }
}

fn ready(client: &SharedGvsd, state_file: Option<&StateFile>) -> Element {
    let model = use_state(|| Model::load(client.clone(), state_file.cloned()));
    root(model)
}

fn root(model: State<Model>) -> Element {
    use_provide_context(move || model);
    use_side_effect(move || run_jobs(model));
    use_hook(move || watch_window(model));
    let screen = match model.read().screen() {
        Screen::Prep => views::PrepView.into_element(),
        Screen::Repos => views::ReposView.into_element(),
        Screen::Inbox => views::InboxView.into_element(),
        Screen::Messages => views::MessagesView.into_element(),
        Screen::Detail => views::DetailView.into_element(),
        Screen::Settings => views::SettingsView.into_element(),
    };
    let root = rect()
        .expanded()
        .background(tokens::palette().fondo.color())
        .color(tokens::palette().tinta.color());
    tokens::fonts(root, tokens::FUENTE_DATOS)
        .child(views::Bar)
        .child(views::UpdateNotice)
        .child(views::SaveNotice)
        .child(
            rect()
                .width(Size::fill())
                .padding(layout::PADDING)
                .child(screen),
        )
        .into_element()
}

#[cfg(test)]
mod tests {
    use std::ffi::OsString;

    use super::*;

    #[test]
    fn windows_tries_the_extensions_of_pathext() {
        let dir = std::env::temp_dir().join(format!("gvsd-app-pathext-{}", std::process::id()));
        std::fs::create_dir_all(&dir).expect("dir");
        std::fs::write(dir.join("gvsd.EXE"), "").expect("exe");
        let path = OsString::from(&dir);
        let gvsd = Path::new("gvsd");
        let found = (
            search(gvsd, Some(&path), None),
            search(gvsd, Some(&path), Some(None)),
            search(gvsd, Some(&path), Some(Some(".cmd;.EXE".as_ref()))),
            search(gvsd, Some(&path), Some(Some(".BAT".as_ref()))),
            search(&dir.join("gvsd"), None, Some(None)),
        );
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(found, (false, true, true, false, true));
    }
}
