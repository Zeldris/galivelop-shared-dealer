//! The start of the app (h6-instalador.md): which `gvsd` it uses, and the rows of the Preparación view.
//!
//! [`choose`] and [`report`] are pure, over the [`Facts`] found; [`System`] finds them (Python, git, the copy of the
//! CLI, the launchers of the PATH) with `gvsd-setup`, off the UI thread.
use std::ffi::{OsStr, OsString};
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::Duration;

use gvsd_client::Launcher;
use gvsd_setup::{GitCheck, LauncherState, Os, PythonCheck};

use crate::model::SharedGvsd;
use crate::strings;

/// How long a probe (Python, git, `gvsd --version`) may take.
pub const PROBE_TIMEOUT: Duration = Duration::from_secs(10);

/// The `gvsd` the app talks to (Q-49 a).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Choice {
    /// `GVSD_BIN` (development, `tools/start.sh`).
    Bin(PathBuf),
    /// Its copy of the CLI: `<python> -m gvsd` with `PYTHONPATH=<cli>`.
    Copy { python: PathBuf, cli: PathBuf },
    /// `gvsd` from the PATH, as in H5.
    Path,
}

/// What became of the copy of the CLI.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CliFact {
    Copied {
        dir: PathBuf,
        /// What could not be removed from `cli/` ([`gvsd_setup::InstallOutcome`]).
        warnings: Vec<String>,
    },
    /// The bare binary: no `python/` folder in its resources.
    NoResources,
    Failed(String),
}

/// What became of the launchers of the PATH.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum PathFact {
    /// Installed or checked; with the version of a foreign `gvsd` and, on Windows, what adding the folder to the user
    /// PATH gave (`Ok(changed)`).
    Launchers {
        state: LauncherState,
        foreign_version: Option<String>,
        user_path: Option<Result<bool, String>>,
    },
    Failed(String),
    /// Without Python or a copy there is nothing to point a launcher at.
    NoCopy,
}

/// Everything the start found.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Facts {
    pub os: Os,
    /// `GVSD_BIN`, if set and not empty.
    pub bin: Option<PathBuf>,
    pub python: PythonCheck,
    pub git: GitCheck,
    pub cli: CliFact,
    pub path: PathFact,
    /// `PATH` and `PATHEXT`, where `GVSD_BIN` is looked up.
    pub path_var: Option<OsString>,
    pub pathext: Option<OsString>,
    /// The first `gvsd` on the PATH, unless it is a broken launcher of ours ([`usable`]).
    pub on_path: Option<PathBuf>,
    /// Running as an AppImage (`APPIMAGE` set): «Añadir al menú» shows.
    pub appimage: bool,
}

/// Picks the `gvsd` of the app: `GVSD_BIN` if set; else its copy, with a Python 3.10 or newer; else the PATH.
pub fn choose(bin: Option<&OsStr>, python: &PythonCheck, cli: &CliFact) -> Choice {
    if let Some(bin) = bin.filter(|value| !value.is_empty()) {
        return Choice::Bin(PathBuf::from(bin));
    }
    match (python, cli) {
        (PythonCheck::Found { executable, .. }, CliFact::Copied { dir, .. }) => Choice::Copy {
            python: executable.clone(),
            cli: dir.clone(),
        },
        _ => Choice::Path,
    }
}

/// The client of `choice`.
pub fn client(choice: &Choice) -> Launcher {
    match choice {
        // A bare name is looked up on the PATH, like `gvsd`.
        Choice::Bin(program) if program.components().count() > 1 => Launcher::new(program),
        Choice::Bin(name) => path_client(name),
        Choice::Copy { python, cli } => gvsd_setup::python_launcher(python, cli),
        Choice::Path => path_client(Path::new("gvsd")),
    }
}

/// [`from_path`] over the `PATH` and `PATHEXT` of this process.
fn path_client(name: &Path) -> Launcher {
    let pathext = std::env::var_os("PATHEXT");
    from_path(
        name,
        &std::env::var_os("PATH").unwrap_or_default(),
        cfg!(windows).then_some(pathext.as_deref()),
    )
}

/// The client of the bare `name` of the PATH, which only searches the absolute entries of `path_var`. On Windows
/// (`windows` as in [`crate::search`]) `Command` would also search the PATH of the app, unfiltered: it gets the whole
/// path of the file, or one in a folder only an administrator can write.
pub fn from_path(name: &Path, path_var: &OsStr, windows: Option<Option<&OsStr>>) -> Launcher {
    let path = absolute_entries(path_var);
    let program = match windows {
        None => name.to_path_buf(),
        Some(_) => crate::locate(name, Some(&path), windows)
            .unwrap_or_else(|| Path::new(r"C:\Windows\System32\gvsd-not-on-path").join(name)),
    };
    Launcher::new(program).with_env("PATH", path)
}

/// The client until the start picks one (`bin` is `GVSD_BIN`): `GVSD_BIN` or the `gvsd` of the PATH, made by
/// [`client`], so that it already searches only the absolute entries of the PATH.
pub fn initial_client(bin: Option<&OsStr>) -> Launcher {
    client(&choose(bin, &PythonCheck::NotFound, &CliFact::NoResources))
}

/// `path_var` without its relative and empty entries: the child runs from the temporary folder, where they would
/// find the `gvsd` of anyone. Never empty, which would mean that folder too.
pub fn absolute_entries(path_var: &OsStr) -> OsString {
    let entries = std::env::split_paths(path_var).filter(|entry| entry.is_absolute());
    match std::env::join_paths(entries) {
        Ok(joined) if !joined.is_empty() => joined,
        _ => OsString::from(if cfg!(windows) {
            r"C:\Windows\System32"
        } else {
            "/usr/bin"
        }),
    }
}

/// The state of a row, shown as icon and text (docs/marca.md: never the colour alone).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Mark {
    /// ✓
    Ok,
    /// ✗: something necessary is missing.
    Fail,
    /// ▲: works, but something is worth knowing.
    Warn,
    /// Being checked.
    Pending,
}

/// One check of the Preparación view.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Row {
    pub name: &'static str,
    pub mark: Mark,
    pub text: String,
    /// How to fix it, when it is not ✓.
    pub how: Option<String>,
}

/// What the start found, as the Preparación view shows it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Report {
    pub rows: Vec<Row>,
    pub appimage: bool,
}

impl Report {
    /// Whether something necessary is missing (a ✗).
    pub fn missing(&self) -> bool {
        self.rows.iter().any(|row| row.mark == Mark::Fail)
    }
}

fn row(name: &'static str, mark: Mark, text: String, how: Option<String>) -> Row {
    Row {
        name,
        mark,
        text,
        how,
    }
}

/// The rows of Python, git, the copy of the CLI and `gvsd` on the PATH (the Repo de datos comes from `repo list`).
pub fn report(facts: &Facts) -> Report {
    let python = match &facts.python {
        PythonCheck::Found {
            executable,
            version,
        } => row(
            strings::CHECK_PYTHON,
            Mark::Ok,
            strings::python_found(version, &executable.display().to_string()),
            None,
        ),
        PythonCheck::TooOld { version } => row(
            strings::CHECK_PYTHON,
            Mark::Fail,
            strings::python_too_old(version),
            Some(strings::python_how(facts.os == Os::Windows).into()),
        ),
        PythonCheck::NotFound => row(
            strings::CHECK_PYTHON,
            Mark::Fail,
            strings::PYTHON_MISSING.into(),
            Some(strings::python_how(facts.os == Os::Windows).into()),
        ),
    };
    let git = match &facts.git {
        GitCheck::Found { version } => row(strings::CHECK_GIT, Mark::Ok, version.clone(), None),
        GitCheck::NotFound => row(
            strings::CHECK_GIT,
            Mark::Fail,
            strings::GIT_MISSING.into(),
            Some(strings::git_how(facts.os == Os::Windows).into()),
        ),
    };
    let on_path = facts.on_path.as_ref().map(|p| p.display().to_string());
    let cli = match (&facts.bin, &facts.cli) {
        (Some(bin), _)
            if crate::search(
                bin,
                facts.path_var.as_deref().map(absolute_entries).as_deref(),
                (facts.os == Os::Windows).then_some(facts.pathext.as_deref()),
            ) =>
        {
            row(
                strings::CHECK_CLI,
                Mark::Ok,
                strings::uses_bin(&bin.display().to_string()),
                None,
            )
        }
        (Some(bin), _) => row(
            strings::CHECK_CLI,
            Mark::Fail,
            strings::bin_missing(&bin.display().to_string()),
            Some(strings::MISSING_HOW.into()),
        ),
        (None, CliFact::Copied { dir, warnings })
            if matches!(facts.python, PythonCheck::Found { .. }) =>
        {
            let left = (!warnings.is_empty()).then(|| strings::cli_leftovers(warnings));
            row(
                strings::CHECK_CLI,
                if left.is_some() { Mark::Warn } else { Mark::Ok },
                strings::cli_copied(&dir.display().to_string()),
                left,
            )
        }
        (None, fact) => {
            let text = match fact {
                CliFact::Copied { dir, .. } => strings::cli_copied(&dir.display().to_string()),
                CliFact::NoResources => strings::NO_BUNDLED_CLI.into(),
                CliFact::Failed(error) => strings::cli_failed(error),
            };
            match &on_path {
                // A gvsd of the PATH without a copy: the app uses it, so the copy is not necessary.
                Some(found) => row(
                    strings::CHECK_CLI,
                    Mark::Warn,
                    text,
                    Some(strings::uses_path_gvsd(found)),
                ),
                None => row(
                    strings::CHECK_CLI,
                    Mark::Fail,
                    text,
                    Some(strings::MISSING_HOW.into()),
                ),
            }
        }
    };
    let path = match &facts.path {
        PathFact::Launchers {
            state,
            foreign_version,
            user_path,
        } => match state {
            LauncherState::Ok | LauncherState::Written => row(
                strings::CHECK_PATH,
                Mark::Ok,
                strings::LAUNCHER_OK.into(),
                None,
            ),
            LauncherState::Shadowed(found) => row(
                strings::CHECK_PATH,
                Mark::Warn,
                strings::ahead_on_path(&found.display().to_string()),
                Some(strings::SHADOWED_HOW.into()),
            ),
            LauncherState::Foreign(found) => row(
                strings::CHECK_PATH,
                Mark::Warn,
                strings::foreign(&found.display().to_string(), foreign_version.as_deref()),
                Some(strings::FOREIGN_HOW.into()),
            ),
            LauncherState::NotOnPath { dir, hint } => {
                let dir = dir.display().to_string();
                let how = match (hint, user_path) {
                    (Some(hint), _) => strings::add_to_path(hint),
                    (None, Some(Ok(_))) => strings::NEW_TERMINALS.into(),
                    (None, Some(Err(error))) => strings::user_path_failed(error),
                    (None, None) => strings::NEW_TERMINALS.into(),
                };
                row(
                    strings::CHECK_PATH,
                    Mark::Warn,
                    strings::not_on_path(&dir),
                    Some(how),
                )
            }
        },
        PathFact::Failed(error) => row(
            strings::CHECK_PATH,
            Mark::Warn,
            strings::launcher_failed(error),
            None,
        ),
        PathFact::NoCopy => row(
            strings::CHECK_PATH,
            Mark::Warn,
            strings::NO_LAUNCHER.into(),
            on_path.as_deref().map(strings::uses_path_gvsd),
        ),
    };
    Report {
        rows: vec![python, git, cli, path],
        appimage: facts.appimage,
    }
}

/// What a preparation gives the model: the report and the client to use from then on.
pub struct Preparation {
    pub report: Report,
    pub client: SharedGvsd,
}

/// Runs the checks of the start; a fake one in the tests.
pub trait Prepare {
    /// Finds Python and git, copies the CLI and writes the launchers if missing, and picks the `gvsd` (blocks).
    fn prepare(&self) -> Preparation;
    /// «Añadir al menú»: writes the `.desktop` of the AppImage; the file written.
    fn add_to_menu(&self) -> Result<PathBuf, String>;
}

pub type SharedPrepare = Arc<dyn Prepare + Send + Sync>;

/// The real start, over the environment of the process.
pub struct System;

fn env(name: &str) -> Option<String> {
    std::env::var(name).ok()
}

/// What the start and the Vigía both look up first.
struct Base {
    os: Os,
    exe: Option<PathBuf>,
    home: PathBuf,
    /// `GVSD_BIN`.
    bin: Option<OsString>,
    python: PythonCheck,
}

impl System {
    fn base(&self) -> Base {
        let os = Os::current();
        let exe = std::env::current_exe().ok();
        let user = gvsd_setup::probe_dir(dirs::home_dir(), exe.as_deref());
        let cwd = std::env::current_dir().unwrap_or_else(|_| user.clone());
        let home = gvsd_setup::gvsd_home(&env, os, &cwd);
        let python =
            gvsd_setup::find_python(&gvsd_setup::python_candidates(os), PROBE_TIMEOUT, &user);
        Base {
            os,
            exe,
            home,
            bin: std::env::var_os(gvsd_client::launcher::BIN_VARIABLE),
            python,
        }
    }

    /// The `gvsd` of the Vigía: [`choose`] over the copy of the CLI of this version as the window left it. It
    /// copies and removes nothing, writes no launcher and does not touch the PATH: the window of another version may
    /// replace the copy meanwhile, and then the Vigía picks again (the launcher of the PATH, if its copy is gone).
    pub fn choice(&self) -> Choice {
        let base = self.base();
        let cli = match gvsd_setup::installed_cli(&base.home, env!("CARGO_PKG_VERSION")) {
            Some(dir) => CliFact::Copied {
                dir,
                warnings: Vec::new(),
            },
            // No copy of this version: for `choose`, the same as a bare binary.
            None => CliFact::NoResources,
        };
        choose(base.bin.as_deref(), &base.python, &cli)
    }

    /// What the start finds on this machine.
    pub fn facts(&self) -> (Facts, Choice) {
        let Base {
            os,
            exe,
            home,
            bin,
            python,
        } = self.base();
        let git = gvsd_setup::find_git("git", PROBE_TIMEOUT);
        let resources = exe.and_then(|exe| {
            gvsd_setup::resources_dir(os, &exe, std::env::var_os("APPDIR").as_deref())
        });
        let cli = match resources {
            None => CliFact::NoResources,
            Some(dir) => match gvsd_setup::install_cli(&dir, &home, env!("CARGO_PKG_VERSION")) {
                Ok(outcome) => CliFact::Copied {
                    dir: outcome.path,
                    warnings: outcome.warnings,
                },
                Err(error) => CliFact::Failed(error.to_string()),
            },
        };
        let path = match (&python, &cli) {
            (PythonCheck::Found { executable, .. }, CliFact::Copied { dir, .. }) => {
                launchers(executable, dir, os)
            }
            _ => PathFact::NoCopy,
        };
        let found = gvsd_setup::find_on_path(
            &env("PATH").unwrap_or_default(),
            os,
            env("PATHEXT").as_deref(),
        );
        let on_path = usable(found, os);
        let choice = choose(bin.as_deref(), &python, &cli);
        let facts = Facts {
            os,
            bin: bin.filter(|value| !value.is_empty()).map(PathBuf::from),
            python,
            git,
            cli,
            path,
            path_var: std::env::var_os("PATH"),
            pathext: std::env::var_os("PATHEXT"),
            on_path,
            appimage: env("APPIMAGE").is_some_and(|value| !value.is_empty()),
        };
        (facts, choice)
    }
}

/// `found`, unless it is a launcher of ours that is broken (its Python or its copy are gone): the app must not offer
/// it as the `gvsd` it uses. Linux asks it for its version; Windows only looks for what it names.
pub fn usable(found: Option<PathBuf>, os: Os) -> Option<PathBuf> {
    found.filter(|path| {
        !gvsd_setup::is_ours(path)
            || match os {
                Os::Linux => version_of(path, os).is_some(),
                Os::Windows => gvsd_setup::launcher_targets_exist(path, &env),
            }
    })
}

/// `<program> --version`, or `None` if it does not answer; on Windows a `.cmd` or `.bat` is never launched.
pub fn version_of(program: &Path, os: Os) -> Option<String> {
    let batch = program
        .extension()
        .is_some_and(|ext| ext.eq_ignore_ascii_case("cmd") || ext.eq_ignore_ascii_case("bat"));
    if os == Os::Windows && batch {
        return None;
    }
    Launcher::new(program)
        .with_timeout(PROBE_TIMEOUT)
        .version()
        .ok()
}

/// Writes or checks the launchers; on Windows, adds their folder to the user PATH when it is not there.
fn launchers(python: &Path, cli: &Path, os: Os) -> PathFact {
    let dir = match gvsd_setup::launcher_dir(&env, os) {
        Ok(dir) => dir,
        Err(error) => return PathFact::Failed(error.to_string()),
    };
    match gvsd_setup::install_launchers(python, cli, &dir, os, &env) {
        Ok(outcome) => {
            let foreign_version = match &outcome.state {
                LauncherState::Foreign(found) => version_of(found, os),
                _ => None,
            };
            let user_path = match &outcome.state {
                LauncherState::NotOnPath { dir, hint: None } => add_to_user_path(dir),
                _ => None,
            };
            PathFact::Launchers {
                state: outcome.state,
                foreign_version,
                user_path,
            }
        }
        Err(error) => PathFact::Failed(error.to_string()),
    }
}

#[cfg(windows)]
fn add_to_user_path(dir: &Path) -> Option<Result<bool, String>> {
    Some(gvsd_setup::add_to_user_path(dir).map_err(|error| error.to_string()))
}

#[cfg(not(windows))]
fn add_to_user_path(_dir: &Path) -> Option<Result<bool, String>> {
    None
}

impl Prepare for System {
    fn prepare(&self) -> Preparation {
        let (facts, choice) = self.facts();
        Preparation {
            report: report(&facts),
            client: Arc::new(client(&choice)),
        }
    }

    fn add_to_menu(&self) -> Result<PathBuf, String> {
        add_to_menu(&env)
    }
}

/// The monogram of the menu entry (docs/marca.md, R2).
const MENU_ICON: &[u8] = include_bytes!("../assets/icono-256.png");

/// «Añadir al menú» over `env`: copies the monogram to a stable path and writes the `.desktop` file that names it.
pub fn add_to_menu(env: &dyn Fn(&str) -> Option<String>) -> Result<PathBuf, String> {
    let Some(icon) = gvsd_setup::icon_file(env) else {
        return Err(strings::NOT_APPIMAGE.into());
    };
    gvsd_setup::write_atomic(&icon, MENU_ICON, false).map_err(|error| error.to_string())?;
    match gvsd_setup::write_desktop_entry(env, Some(&icon)) {
        Ok(Some(file)) => Ok(file),
        Ok(None) => Err(strings::NOT_APPIMAGE.into()),
        Err(error) => Err(error.to_string()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn found() -> PythonCheck {
        PythonCheck::Found {
            executable: PathBuf::from("/usr/bin/python3"),
            version: "3.12".into(),
        }
    }

    fn copied() -> CliFact {
        CliFact::Copied {
            dir: PathBuf::from("/h/cli/1"),
            warnings: Vec::new(),
        }
    }

    #[test]
    fn gvsd_bin_then_the_copy_then_the_path() {
        let copied = copied();
        let bin = Some(OsStr::new("/dev/gvsd"));
        assert_eq!(
            choose(bin, &found(), &copied),
            Choice::Bin(PathBuf::from("/dev/gvsd"))
        );
        assert_eq!(
            choose(Some(OsStr::new("")), &found(), &copied),
            Choice::Copy {
                python: PathBuf::from("/usr/bin/python3"),
                cli: PathBuf::from("/h/cli/1"),
            }
        );
        let old = PythonCheck::TooOld {
            version: "3.9".into(),
        };
        assert_eq!(choose(None, &old, &copied), Choice::Path);
        assert_eq!(choose(None, &found(), &CliFact::NoResources), Choice::Path);
        assert_eq!(
            choose(None, &found(), &CliFact::Failed("x".into())),
            Choice::Path
        );
    }

    #[test]
    fn the_copy_runs_python_with_its_folder() {
        let launcher = client(&Choice::Copy {
            python: PathBuf::from("/usr/bin/python3"),
            cli: PathBuf::from("/h/cli/1"),
        });
        assert_eq!(launcher.program(), &PathBuf::from("/usr/bin/python3"));
        assert_eq!(launcher.leading(), ["-m", "gvsd"]);
        // On Windows it is the whole path of the file.
        assert_eq!(
            client(&Choice::Path).program().file_stem(),
            Some("gvsd".as_ref())
        );
    }

    fn facts() -> Facts {
        Facts {
            os: Os::Linux,
            bin: None,
            python: found(),
            git: GitCheck::Found {
                version: "git version 2.45".into(),
            },
            cli: copied(),
            path_var: None,
            pathext: None,
            path: PathFact::Launchers {
                state: LauncherState::Ok,
                foreign_version: None,
                user_path: None,
            },
            on_path: None,
            appimage: false,
        }
    }

    fn marks(facts: &Facts) -> Vec<Mark> {
        report(facts).rows.iter().map(|row| row.mark).collect()
    }

    #[test]
    fn a_missing_python_git_or_copy_is_necessary() {
        assert_eq!(marks(&facts()), [Mark::Ok; 4]);
        assert!(!report(&facts()).missing());
        let mut no_python = facts();
        no_python.python = PythonCheck::NotFound;
        assert!(report(&no_python).missing());
        let mut no_git = facts();
        no_git.git = GitCheck::NotFound;
        assert_eq!(marks(&no_git)[1], Mark::Fail);
        let mut bare = facts();
        bare.cli = CliFact::NoResources;
        bare.path = PathFact::NoCopy;
        assert_eq!(marks(&bare)[2], Mark::Fail);
        // With a gvsd on the PATH or GVSD_BIN, the copy is not necessary.
        bare.on_path = Some(PathBuf::from("/usr/bin/gvsd"));
        assert_eq!(marks(&bare)[2], Mark::Warn);
        bare.on_path = None;
        bare.bin = Some(std::env::current_exe().expect("exe"));
        assert_eq!(marks(&bare)[2], Mark::Ok);
    }

    #[test]
    fn a_gvsd_bin_that_does_not_exist_is_missing() {
        let mut facts = facts();
        facts.bin = Some(PathBuf::from("/nonexistent/gvsd-bin"));
        let row = &report(&facts).rows[2];
        assert_eq!(row.mark, Mark::Fail);
        assert!(row.text.contains("/nonexistent/gvsd-bin"), "{}", row.text);
        assert_eq!(row.how.as_deref(), Some(strings::MISSING_HOW));
    }

    #[test]
    fn ahead_and_foreign_warn_with_their_path() {
        let mut ahead = facts();
        ahead.path = PathFact::Launchers {
            state: LauncherState::Shadowed(PathBuf::from("/opt/bin/gvsd")),
            foreign_version: None,
            user_path: None,
        };
        let row = &report(&ahead).rows[3];
        assert_eq!(row.mark, Mark::Warn);
        assert!(row.text.contains("/opt/bin/gvsd"), "{}", row.text);
        let mut foreign = facts();
        foreign.path = PathFact::Launchers {
            state: LauncherState::Foreign(PathBuf::from("/usr/bin/gvsd")),
            foreign_version: Some("gvsd 0.0.9".into()),
            user_path: None,
        };
        let row = &report(&foreign).rows[3];
        assert_eq!(row.mark, Mark::Warn);
        assert!(row.text.contains("/usr/bin/gvsd") && row.text.contains("gvsd 0.0.9"));
        assert!(!report(&foreign).missing());
    }
}
