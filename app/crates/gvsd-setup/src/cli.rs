use gvsd_client::Launcher;
use std::ffi::OsString;
use std::fmt;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

/// A failed step of the setup: the path and the cause, for the UI.
#[derive(Debug)]
pub struct SetupError {
    pub path: PathBuf,
    pub cause: String,
}

impl fmt::Display for SetupError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.path.display(), self.cause)
    }
}

impl std::error::Error for SetupError {}

fn fail(path: &Path, error: io::Error) -> SetupError {
    SetupError {
        path: path.to_path_buf(),
        cause: error.to_string(),
    }
}

#[derive(Debug, PartialEq, Eq)]
pub struct InstallOutcome {
    /// This call put the copy in place (false: it was there, or another instance put it there meanwhile).
    pub copied: bool,
    pub path: PathBuf,
    /// What could not be removed from `cli/` (a locked file, an old instance still running): never an error.
    pub warnings: Vec<String>,
}

/// Distinguishes the temporary folders of two copies in the same process.
static TEMP_COUNTER: AtomicU64 = AtomicU64::new(0);

/// A temporary folder name no other instance uses: version, process id, time and a counter.
fn temp_name(version: &str) -> String {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |elapsed| elapsed.as_nanos());
    let count = TEMP_COUNTER.fetch_add(1, Ordering::Relaxed);
    format!(".{version}.{}.{nanos}.{count}.tmp", std::process::id())
}

/// A copy of the CLI is complete once its package is there (the rename puts it there whole).
fn is_complete(folder: &Path) -> bool {
    folder.join("gvsd").join("__init__.py").is_file()
}

fn copy_tree(from: &Path, to: &Path) -> Result<(), SetupError> {
    fs::create_dir_all(to).map_err(|e| fail(to, e))?;
    for entry in fs::read_dir(from).map_err(|e| fail(from, e))? {
        let entry = entry.map_err(|e| fail(from, e))?;
        let source = entry.path();
        let target = to.join(entry.file_name());
        // Follows links: the copy must stand alone.
        if source.is_dir() {
            copy_tree(&source, &target)?;
        } else {
            fs::copy(&source, &target).map_err(|e| fail(&source, e))?;
        }
    }
    Ok(())
}

/// Copies `resources_python` to `<home>/cli/<version>/` through a sibling temporary folder of a unique name, renamed
/// at the end; copies nothing if that version is already there. Two instances can run it at once: when this copy
/// fails but the other one left the version complete, that counts as done. Then removes, at best effort, the other
/// entries of `cli/` (other versions, temporary folders of cut copies): what cannot go becomes a warning.
pub fn install_cli(
    resources_python: &Path,
    home: &Path,
    version: &str,
) -> Result<InstallOutcome, SetupError> {
    let cli = home.join("cli");
    let target = cli.join(version);
    let mut copied = false;
    if !is_complete(&target) {
        if !is_complete(resources_python) {
            return Err(SetupError {
                path: resources_python.to_path_buf(),
                cause: "the bundled CLI folder is missing or has no gvsd/__init__.py".into(),
            });
        }
        match copy_in_place(resources_python, &cli, &target, version) {
            Ok(()) => copied = true,
            Err(_) if is_complete(&target) => {}
            Err(error) => return Err(error),
        }
    }
    Ok(InstallOutcome {
        copied,
        warnings: remove_others(&cli, &target),
        path: target,
    })
}

/// The copy of the CLI of `version` under `home`, `<home>/cli/<version>/`, if it is there whole; it copies and
/// removes nothing (the Vigía uses it so that it never touches the copy of the window).
pub fn installed_cli(home: &Path, version: &str) -> Option<PathBuf> {
    let target = home.join("cli").join(version);
    is_complete(&target).then_some(target)
}

/// Copies to a fresh temporary folder in `cli` and renames it to `target`; the temporary folder never stays.
fn copy_in_place(from: &Path, cli: &Path, target: &Path, version: &str) -> Result<(), SetupError> {
    fs::create_dir_all(cli).map_err(|e| fail(cli, e))?;
    if target.exists() && !is_complete(target) {
        // A folder without the package: a half thing from elsewhere (never a copy another instance just finished).
        // If it cannot go, the rename says so.
        let _ = fs::remove_dir_all(target);
    }
    let temp = cli.join(temp_name(version));
    let result = copy_tree(from, &temp)
        .and_then(|()| fs::rename(&temp, target).map_err(|e| fail(target, e)));
    if result.is_err() {
        let _ = fs::remove_dir_all(&temp);
    }
    result
}

/// Adds the failure of `result` to `warnings`, unless it is that `path` is already gone (another instance).
fn note(warnings: &mut Vec<String>, path: &Path, result: io::Result<()>) {
    if let Err(error) = result
        && error.kind() != io::ErrorKind::NotFound
    {
        warnings.push(fail(path, error).to_string());
    }
}

/// Removes every entry of `cli` but `target`; returns what could not be removed.
fn remove_others(cli: &Path, target: &Path) -> Vec<String> {
    let entries = match fs::read_dir(cli) {
        Ok(entries) => entries,
        Err(error) => return vec![fail(cli, error).to_string()],
    };
    let mut warnings = Vec::new();
    for entry in entries {
        let path = match entry {
            Ok(entry) => entry.path(),
            Err(error) => {
                warnings.push(fail(cli, error).to_string());
                continue;
            }
        };
        if path == target {
            continue;
        }
        let result = if path.is_dir() {
            fs::remove_dir_all(&path)
        } else {
            fs::remove_file(&path)
        };
        note(&mut warnings, &path, result);
    }
    warnings
}

/// `<python> -m gvsd` with `PYTHONPATH=<cli_dir>`, run from `cli_dir`: Python puts the working folder first in
/// `sys.path`, so it must be the copy itself (the user's), never a shared one like the temporary folder.
pub fn python_launcher(python: &Path, cli_dir: &Path) -> Launcher {
    Launcher::with_program(
        python,
        vec![OsString::from("-m"), OsString::from("gvsd")],
        vec![(OsString::from("PYTHONPATH"), cli_dir.as_os_str().to_owned())],
    )
    .with_working_dir(cli_dir)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_is_already_gone_is_not_a_warning() {
        let mut warnings = Vec::new();
        let gone = io::Error::from(io::ErrorKind::NotFound);
        note(&mut warnings, Path::new("/h/cli/0"), Err(gone));
        assert!(warnings.is_empty(), "{warnings:?}");
        let denied = io::Error::from(io::ErrorKind::PermissionDenied);
        note(&mut warnings, Path::new("/h/cli/0"), Err(denied));
        assert_eq!(warnings.len(), 1);
    }

    #[test]
    fn a_rename_onto_a_complete_copy_fails_and_leaves_no_temporary_folder() {
        let dir = std::env::temp_dir().join(format!("gvsd-setup-unit-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let (src, cli) = (dir.join("src"), dir.join("cli"));
        for folder in [&src, &cli.join("1")] {
            fs::create_dir_all(folder.join("gvsd")).unwrap();
            fs::write(folder.join("gvsd/__init__.py"), "").unwrap();
        }
        // Another instance finished between the check and the copy: its copy stays, ours goes.
        assert!(copy_in_place(&src, &cli, &cli.join("1"), "1").is_err());
        let names: Vec<_> = fs::read_dir(&cli)
            .unwrap()
            .map(|e| e.unwrap().file_name())
            .collect();
        assert_eq!(names, ["1"]);
        assert!(is_complete(&cli.join("1")));
        assert_ne!(temp_name("1"), temp_name("1"));
        let _ = fs::remove_dir_all(&dir);
    }
}
