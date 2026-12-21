//! First-run setup of the app: where things are, which Python and git exist, and the copy of the CLI.
//! No UI; every function takes its inputs (environment, paths, programs) so tests use fake ones.

#[cfg(unix)]
mod appimage;
mod cli;
mod desktop;
mod home;
mod launcher;
mod python;

#[cfg(unix)]
pub use appimage::{EnvChange, clean_appimage_env};
pub use cli::{InstallOutcome, SetupError, install_cli, installed_cli, python_launcher};
pub use desktop::{
    PRODUCT_NAME, desktop_entry, desktop_file, exec_argument, icon_file, write_desktop_entry,
};
pub use home::{Os, gvsd_home, resources_dir};
#[cfg(windows)]
pub use launcher::add_to_user_path;
pub use launcher::{
    LAUNCHER_MARK, LINUX_PATH_HINT, LauncherOutcome, LauncherState, PathLookup, cmd_launcher,
    find_on_path, install_launchers, is_ours, launcher_dir, launcher_targets_exist, launchers,
    lookup_on_path, lookup_on_path_with, sh_launcher, sh_quote, user_path_with, write_atomic,
};
pub use python::{
    Candidate, GitCheck, PythonCheck, find_git, find_python, probe_dir, python_candidates,
    run_probe,
};
