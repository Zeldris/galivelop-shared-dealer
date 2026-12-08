use gvsd_client::Launcher;
use std::ffi::OsString;
use std::fmt;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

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
    pub copied: bool,
    pub path: PathBuf,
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

/// Copies `resources_python` to `<home>/cli/<version>/` through a sibling temporary folder renamed at the
/// end; copies nothing if that version is already there; removes the other entries of `cli/`.
pub fn install_cli(
    resources_python: &Path,
    home: &Path,
    version: &str,
) -> Result<InstallOutcome, SetupError> {
    let cli = home.join("cli");
    let target = cli.join(version);
    let copied = !target.join("gvsd").join("__init__.py").is_file();
    if copied {
        if !resources_python.join("gvsd").join("__init__.py").is_file() {
            return Err(SetupError {
                path: resources_python.to_path_buf(),
                cause: "the bundled CLI folder is missing or has no gvsd/__init__.py".into(),
            });
        }
        fs::create_dir_all(&cli).map_err(|e| fail(&cli, e))?;
        let temp = cli.join(format!(".{version}.tmp"));
        if temp.exists() {
            fs::remove_dir_all(&temp).map_err(|e| fail(&temp, e))?;
        }
        if target.exists() {
            // A folder without the package: a half thing from elsewhere.
            fs::remove_dir_all(&target).map_err(|e| fail(&target, e))?;
        }
        if let Err(error) = copy_tree(resources_python, &temp) {
            let _ = fs::remove_dir_all(&temp);
            return Err(error);
        }
        fs::rename(&temp, &target).map_err(|e| fail(&target, e))?;
    }
    for entry in fs::read_dir(&cli).map_err(|e| fail(&cli, e))? {
        let path = entry.map_err(|e| fail(&cli, e))?.path();
        if path != target {
            let result = if path.is_dir() {
                fs::remove_dir_all(&path)
            } else {
                fs::remove_file(&path)
            };
            result.map_err(|e| fail(&path, e))?;
        }
    }
    Ok(InstallOutcome {
        copied,
        path: target,
    })
}

/// `<python> -m gvsd` with `PYTHONPATH=<cli_dir>`.
pub fn python_launcher(python: &Path, cli_dir: &Path) -> Launcher {
    Launcher::with_program(
        python,
        vec![OsString::from("-m"), OsString::from("gvsd")],
        vec![(OsString::from("PYTHONPATH"), cli_dir.as_os_str().to_owned())],
    )
}
