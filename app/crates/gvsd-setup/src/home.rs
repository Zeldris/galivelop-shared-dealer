use std::ffi::OsStr;
use std::path::{Component, Path, PathBuf};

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
/// `GVSD_HOME` made absolute (against `cwd`, `~` expanded) and normalized like `os.path.abspath`, else `~/.local/share/gvsd` on Linux and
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
        return normalized(absolute(expanded), os, cwd);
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

/// `os.path.normpath` for an absolute path: by its text, without following links, `..` above the root dropped.
fn normalized(path: PathBuf, os: Os, cwd: &Path) -> PathBuf {
    match os {
        Os::Linux => {
            let mut out = PathBuf::new();
            for part in path.components() {
                match part {
                    Component::CurDir => {}
                    Component::ParentDir => {
                        out.pop();
                    }
                    other => out.push(other),
                }
            }
            out
        }
        Os::Windows => normalized_windows(&path, cwd),
    }
}

/// `ntpath.abspath` by text (a Linux host does not know `\` nor drives): the drive or `\\server\share` stays, and a
/// rooted path without one takes the drive of `cwd`. `C:g` hangs from `cwd` when it is on that drive (from the root of the drive when not: the
/// folder of another drive is not known here).
fn normalized_windows(path: &Path, cwd: &Path) -> PathBuf {
    let text = path.to_string_lossy().replace('/', "\\");
    let (drive, rest) = if let Some(unc) = text.strip_prefix("\\\\") {
        let end = unc
            .match_indices('\\')
            .nth(1)
            .map_or(unc.len(), |(at, _)| at);
        text.split_at(2 + end)
    } else if text.as_bytes().get(1) == Some(&b':') {
        text.split_at(2)
    } else {
        ("", text.as_str())
    };
    let cwd = cwd.to_string_lossy().replace('/', "\\");
    let from = match cwd.get(..2) {
        Some(of_cwd)
            if drive.ends_with(':')
                && !rest.starts_with('\\')
                && of_cwd.eq_ignore_ascii_case(drive) =>
        {
            &cwd[2..]
        }
        _ => "",
    };
    let mut parts: Vec<&str> = Vec::new();
    for part in from.split('\\').chain(rest.split('\\')) {
        match part {
            "" | "." => {}
            ".." => {
                parts.pop();
            }
            other => parts.push(other),
        }
    }
    let drive = match cwd.get(..2) {
        Some(of_cwd) if drive.is_empty() && of_cwd.ends_with(':') => of_cwd,
        _ => drive,
    };
    PathBuf::from(format!("{drive}\\{}", parts.join("\\")))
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
