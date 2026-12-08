//! First-run setup of the app: where things are, which Python and git exist, and the copy of the CLI.
//! No UI; every function takes its inputs (environment, paths, programs) so tests use fake ones.

mod cli;
mod home;
mod python;

pub use cli::{InstallOutcome, SetupError, install_cli, python_launcher};
pub use home::{Os, gvsd_home, resources_dir};
pub use python::{
    Candidate, GitCheck, PythonCheck, find_git, find_python, python_candidates, run_probe,
};
