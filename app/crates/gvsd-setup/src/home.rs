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
    let variable = if os == Os::Windows {
        "USERPROFILE"
    } else {
        "HOME"
    };
    // Like `_user_dir` in `gvsd/home.py`: the variable, else the system's answer (`expanduser("~")`).
    #[allow(deprecated)]
    let user = || {
        get(variable)
            .map(PathBuf::from)
            .or_else(std::env::home_dir)
            .filter(|dir| !dir.as_os_str().is_empty())
            .unwrap_or_else(|| cwd.to_path_buf())
    };
    let tilde_rest = |raw: &str| -> Option<String> {
        let rest = raw.strip_prefix("~/");
        let rest = match (rest, os) {
            (None, Os::Windows) => raw.strip_prefix("~\\"),
            _ => rest,
        };
        rest.map(str::to_string)
    };
    let absolute = |path: PathBuf| {
        if path.is_absolute() || (os == Os::Windows && windows_absolute(&path)) {
            path
        } else {
            cwd.join(path)
        }
    };
    if let Some(raw) = get("GVSD_HOME") {
        let expanded = if raw == "~" {
            user()
        } else if let Some(rest) = tilde_rest(&raw) {
            user().join(rest)
        } else {
            PathBuf::from(raw)
        };
        return absolute(expanded);
    }
    let dir = match os {
        Os::Windows => match get("LOCALAPPDATA") {
            Some(base) => PathBuf::from(base),
            None => user().join("AppData").join("Local"),
        },
        Os::Linux => user().join(".local").join("share"),
    };
    absolute(dir).join("gvsd")
}

/// A Windows absolute path judged by its text (a Linux host's `is_absolute` does not know drives).
fn windows_absolute(path: &Path) -> bool {
    let text = path.to_string_lossy();
    let bytes = text.as_bytes();
    text.starts_with('\\')
        || text.starts_with('/')
        || (bytes.len() >= 2 && bytes[0].is_ascii_alphabetic() && bytes[1] == b':')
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
