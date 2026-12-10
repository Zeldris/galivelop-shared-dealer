use std::ffi::OsStr;
use std::path::{Path, PathBuf};

/// The platforms the setup knows; a value so tests can ask for the other one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Os {
    Linux,
    Windows,
}

impl Os {
    pub fn current() -> Self {
        if cfg!(windows) {
            Os::Windows
        } else {
            Os::Linux
        }
    }
}

/// The gvsd folder. Mirrors `home_dir` in `gvsd/home.py` (same rule, no XDG_DATA_HOME there):
/// `GVSD_HOME` made absolute (against `cwd`, `~` expanded), else `~/.local/share/gvsd` on Linux and
/// `%LOCALAPPDATA%\gvsd` on Windows (`%USERPROFILE%\AppData\Local` without it).
pub fn gvsd_home(env: &dyn Fn(&str) -> Option<String>, os: Os, cwd: &Path) -> PathBuf {
    let get = |name: &str| env(name).filter(|value| !value.is_empty());
    if let Some(raw) = get("GVSD_HOME") {
        let user = || {
            let variable = if os == Os::Windows {
                "USERPROFILE"
            } else {
                "HOME"
            };
            get(variable).unwrap_or_default()
        };
        let expanded = if raw == "~" {
            PathBuf::from(user())
        } else if let Some(rest) = raw.strip_prefix("~/").or_else(|| raw.strip_prefix("~\\")) {
            PathBuf::from(user()).join(rest)
        } else {
            PathBuf::from(raw)
        };
        return if expanded.is_absolute() {
            expanded
        } else {
            cwd.join(expanded)
        };
    }
    match os {
        Os::Windows => match get("LOCALAPPDATA") {
            Some(base) => PathBuf::from(base),
            None => PathBuf::from(get("USERPROFILE").unwrap_or_default())
                .join("AppData")
                .join("Local"),
        }
        .join("gvsd"),
        Os::Linux => PathBuf::from(get("HOME").unwrap_or_default())
            .join(".local")
            .join("share")
            .join("gvsd"),
    }
}

/// The `python` folder bundled with the app, or `None` (the bare binary carries no CLI).
/// Windows: next to the executable; Linux with `APPDIR` (AppImage): `$APPDIR/usr/lib/<exe name>`;
/// Linux without it (`.deb`): `/usr/lib/<exe name>`.
pub fn resources_dir(os: Os, exe: &Path, appdir: Option<&OsStr>) -> Option<PathBuf> {
    let base = match os {
        Os::Windows => exe.parent()?.to_path_buf(),
        Os::Linux => {
            let name = exe.file_name()?;
            let root = match appdir.filter(|value| !value.is_empty()) {
                Some(dir) => PathBuf::from(dir),
                None => PathBuf::from("/"),
            };
            root.join("usr").join("lib").join(name)
        }
    };
    let python = base.join("python");
    python
        .join("gvsd")
        .join("__init__.py")
        .is_file()
        .then_some(python)
}
