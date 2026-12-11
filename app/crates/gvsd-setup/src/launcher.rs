//! The `gvsd` launchers on the PATH for the agents (Q-50 a): a small script per shell that runs the copy of the CLI.
//! Pure builders plus an atomic writer; nothing here reads the real environment (the caller passes it).

use std::ffi::OsStr;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use crate::cli::SetupError;
use crate::home::Os;

/// The line that tells our launchers from a `gvsd` someone else put there.
pub const LAUNCHER_MARK: &str = "gvsd-app launcher";

/// The Python code the launchers run: `-m gvsd` would put the working folder first in `sys.path` (a planted `gvsd/`
/// there would run), and the CLI needs the caller's working folder (the `origin` of the current Repo). So `-c`, whose
/// entry for the working folder (`''`) is dropped before anything is imported, then the package run as `__main__`.
const SH_CODE: &str = "import sys; sys.path[:] = [p for p in sys.path if p]; import runpy; \
                       runpy.run_module(\"gvsd\", run_name=\"__main__\", alter_sys=True)";

/// The folder of the launchers: `~/.local/bin` on Linux, `%LOCALAPPDATA%\gvsd\bin` on Windows
/// (`%USERPROFILE%\AppData\Local` without it). Not moved by `GVSD_HOME`: it is the folder that goes on the PATH.
/// Without `HOME` (Linux) or without both Windows variables it refuses: a relative folder would write into the
/// working folder of whoever launched the app.
pub fn launcher_dir(env: &dyn Fn(&str) -> Option<String>, os: Os) -> Result<PathBuf, SetupError> {
    let get = |name: &str| env(name).filter(|value| !value.is_empty());
    let refuse = |names: &str| SetupError {
        path: PathBuf::from(names),
        cause: format!("{names} is not set: the launcher folder cannot be told"),
    };
    Ok(match os {
        Os::Linux => PathBuf::from(get("HOME").ok_or_else(|| refuse("HOME"))?)
            .join(".local")
            .join("bin"),
        Os::Windows => match get("LOCALAPPDATA") {
            Some(base) => PathBuf::from(base),
            None => PathBuf::from(
                get("USERPROFILE").ok_or_else(|| refuse("LOCALAPPDATA and USERPROFILE"))?,
            )
            .join("AppData")
            .join("Local"),
        }
        .join("gvsd")
        .join("bin"),
    })
}

/// `text` between single quotes for `sh`, each `'` as `'\''` (never `printf %q`: bash-only, see APP-1).
pub fn sh_quote(text: &str) -> String {
    format!("'{}'", text.replace('\'', "'\\''"))
}

/// A path as `sh` sees it: as is on Linux; on Windows (Git Bash) with `/` for `\` (Git Bash takes `C:/…`).
fn sh_path(path: &Path, os: Os) -> String {
    let text = path.to_string_lossy();
    match os {
        Os::Linux => text.into_owned(),
        Os::Windows => text.replace('\\', "/"),
    }
}

/// The `sh` launcher: Linux `~/.local/bin/gvsd`, and the extensionless `gvsd` of Git Bash on Windows.
pub fn sh_launcher(python: &Path, cli_dir: &Path, os: Os) -> String {
    format!(
        "#!/bin/sh\n\
         # {LAUNCHER_MARK}: written by GVSDealer, rewritten when it changes version; remove this line to keep yours.\n\
         PYTHONPATH={cli}\n\
         export PYTHONPATH\n\
         exec {python} -c {code} \"$@\"\n",
        cli = sh_quote(&sh_path(cli_dir, os)),
        python = sh_quote(&sh_path(python, os)),
        code = sh_quote(SH_CODE),
    )
}

/// A Windows path for a `.cmd` file: the `%LOCALAPPDATA%` or `%USERPROFILE%` prefix as the variable, so a user name
/// with `ñ` or `é` reaches Python whole (cmd reads the file in the console code page, the variable is Unicode).
fn cmd_path(path: &Path, env: &dyn Fn(&str) -> Option<String>) -> String {
    let text = path.to_string_lossy().into_owned();
    for name in ["LOCALAPPDATA", "USERPROFILE"] {
        let Some(base) = env(name).filter(|value| !value.is_empty()) else {
            continue;
        };
        let base = base.trim_end_matches('\\');
        let matches = text.len() > base.len()
            && text.is_char_boundary(base.len())
            && text[..base.len()].eq_ignore_ascii_case(base)
            && text[base.len()..].starts_with('\\');
        if matches {
            return format!("%{name}%{}", &text[base.len()..]);
        }
    }
    text
}

/// The `gvsd.cmd` launcher for `cmd` and PowerShell on Windows.
pub fn cmd_launcher(python: &Path, cli_dir: &Path, env: &dyn Fn(&str) -> Option<String>) -> String {
    format!(
        "@echo off\r\n\
         rem {LAUNCHER_MARK}: written by GVSDealer, rewritten when it changes version; remove this line to keep yours.\r\n\
         rem Known limit: a \"%\" in a path is expanded by cmd.\r\n\
         setlocal\r\n\
         set \"PYTHONPATH={cli}\"\r\n\
         \"{python}\" -c \"{code}\" %*\r\n\
         exit /b %ERRORLEVEL%\r\n",
        cli = cmd_path(cli_dir, env),
        python = cmd_path(python, env),
        code = SH_CODE.replace('"', "'"),
    )
}

/// The launchers of a platform: file name and content.
pub fn launchers(
    python: &Path,
    cli_dir: &Path,
    os: Os,
    env: &dyn Fn(&str) -> Option<String>,
) -> Vec<(&'static str, String)> {
    match os {
        Os::Linux => vec![("gvsd", sh_launcher(python, cli_dir, os))],
        Os::Windows => vec![
            ("gvsd.cmd", cmd_launcher(python, cli_dir, env)),
            ("gvsd", sh_launcher(python, cli_dir, os)),
        ],
    }
}

/// Whether `path` is one of our launchers (carries the mark).
pub fn is_ours(path: &Path) -> bool {
    fs::read(path).is_ok_and(|bytes| {
        bytes
            .windows(LAUNCHER_MARK.len())
            .any(|window| window == LAUNCHER_MARK.as_bytes())
    })
}

/// The word between the single quotes of [`sh_quote`] at the start of `text`.
fn sh_unquote(text: &str) -> Option<String> {
    let mut out = String::new();
    let mut rest = text.strip_prefix('\'')?;
    loop {
        let end = rest.find('\'')?;
        out.push_str(&rest[..end]);
        match rest[end + 1..].strip_prefix("\\''") {
            Some(next) => {
                out.push('\'');
                rest = next;
            }
            None => return Some(out),
        }
    }
}

/// Whether the Python and the copy of the CLI that one of our launchers (`.cmd` or `sh`) names are still there,
/// without running it: on Windows the app never launches a `.cmd`. A launcher it cannot read is not healthy.
pub fn launcher_targets_exist(path: &Path, env: &dyn Fn(&str) -> Option<String>) -> bool {
    let Ok(text) = fs::read_to_string(path) else {
        return false;
    };
    let (mut python, mut cli) = (None, None);
    for line in text.lines() {
        if let Some(value) = line.strip_prefix("set \"PYTHONPATH=") {
            cli = value.strip_suffix('"').map(|v| expand_windows(v, env));
        } else if let Some(value) = line.strip_prefix("PYTHONPATH=") {
            cli = sh_unquote(value);
        } else if let Some(value) = line.strip_prefix("exec ") {
            python = sh_unquote(value);
        } else if let Some(value) = line.strip_prefix('"') {
            python = value.split_once('"').map(|(v, _)| expand_windows(v, env));
        }
    }
    python.is_some_and(|p| Path::new(&p).is_file()) && cli.is_some_and(|c| is_copy(Path::new(&c)))
}

fn is_copy(folder: &Path) -> bool {
    folder.join("gvsd").join("__init__.py").is_file()
}

static TEMP_COUNTER: AtomicU64 = AtomicU64::new(0);

/// Writes `content` to `path` through a sibling temporary file renamed at the end; `0755` on Unix.
pub fn write_atomic(path: &Path, content: &[u8], executable: bool) -> Result<(), SetupError> {
    let fail = |path: &Path, error: io::Error| SetupError {
        path: path.to_path_buf(),
        cause: error.to_string(),
    };
    let dir = path.parent().unwrap_or(Path::new("."));
    fs::create_dir_all(dir).map_err(|e| fail(dir, e))?;
    let name = path
        .file_name()
        .unwrap_or(OsStr::new("file"))
        .to_string_lossy();
    // Unique per call: two threads of one process (the pid) must not share the temporary file.
    let count = TEMP_COUNTER.fetch_add(1, Ordering::Relaxed);
    let temp = dir.join(format!(".{name}.{}.{count}.tmp", std::process::id()));
    let result = fs::write(&temp, content)
        .and_then(|()| set_mode(&temp, executable))
        .and_then(|()| fs::rename(&temp, path))
        .map_err(|e| fail(path, e));
    if result.is_err() {
        let _ = fs::remove_file(&temp);
    }
    result
}

#[cfg(unix)]
fn set_mode(path: &Path, executable: bool) -> io::Result<()> {
    use std::os::unix::fs::PermissionsExt;
    let mode = if executable { 0o755 } else { 0o644 };
    fs::set_permissions(path, fs::Permissions::from_mode(mode))
}

#[cfg(not(unix))]
fn set_mode(_path: &Path, _executable: bool) -> io::Result<()> {
    Ok(())
}

/// Whether `path` is a file a shell would run: on Unix with an execute bit (a shell skips the others); elsewhere any file.
fn is_runnable(path: &Path) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::metadata(path)
            .is_ok_and(|meta| meta.is_file() && meta.permissions().mode() & 0o111 != 0)
    }
    #[cfg(not(unix))]
    {
        path.is_file()
    }
}

/// What the Preparación row says about `gvsd` on the PATH.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum LauncherState {
    /// Ours, already up to date, and the first `gvsd` on the PATH (or, with none found, its folder is on the PATH).
    Ok,
    /// Ours, written or rewritten now, and the first on the PATH (or, with none found, its folder is on the PATH).
    Written,
    /// Ours, but another launcher of ours comes first on the PATH: the agents run that one.
    Shadowed(PathBuf),
    /// A `gvsd` without the mark: never touched, the app does not use it.
    Foreign(PathBuf),
    /// The launcher folder is not on the PATH; `hint` is the line to add (Linux) or `None` (Windows: the user PATH
    /// is set by `add_to_user_path`, seen by new terminals only).
    NotOnPath { dir: PathBuf, hint: Option<String> },
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LauncherOutcome {
    pub state: LauncherState,
    /// The launchers written by this call.
    pub written: Vec<PathBuf>,
}

/// The line that puts `~/.local/bin` on the PATH (the app never edits `~/.bashrc`).
pub const LINUX_PATH_HINT: &str = "export PATH=\"$HOME/.local/bin:$PATH\"";

/// Writes the launchers of `os` in `dir` (only the missing ones and ours with another content: another version or
/// Python), never one without the mark, then says what the agents get when they call `gvsd` with `path_var`.
pub fn install_launchers(
    python: &Path,
    cli_dir: &Path,
    dir: &Path,
    os: Os,
    env: &dyn Fn(&str) -> Option<String>,
) -> Result<LauncherOutcome, SetupError> {
    let mut written = Vec::new();
    let mut foreign = None;
    for (name, content) in launchers(python, cli_dir, os, env) {
        let path = dir.join(name);
        match fs::read(&path) {
            Ok(current) if current == content.as_bytes() && is_runnable(&path) => continue,
            Ok(_) if !is_ours(&path) => {
                foreign.get_or_insert(path);
                continue;
            }
            Ok(_) => {}
            Err(error) if error.kind() == io::ErrorKind::NotFound => {}
            Err(error) => {
                return Err(SetupError {
                    path,
                    cause: error.to_string(),
                });
            }
        }
        write_atomic(&path, content.as_bytes(), true)?;
        written.push(path);
    }
    let path_var = env("PATH").unwrap_or_default();
    // Windows: `cmd` and PowerShell (PATHEXT) and Git Bash (no extension) can each find another `gvsd`; each one counts.
    let found: Vec<PathBuf> = lookup_on_path(&path_var, os, env("PATHEXT").as_deref()).all();
    let done = || {
        if written.is_empty() {
            LauncherState::Ok
        } else {
            LauncherState::Written
        }
    };
    let state = if let Some(other) = found.iter().find(|f| !is_ours(f)) {
        LauncherState::Foreign(other.clone())
    } else if let Some(other) = foreign {
        LauncherState::Foreign(other)
    } else if let Some(first) = found
        .iter()
        .find(|f| !f.parent().is_some_and(|p| same_dir(p, dir, os)))
    {
        LauncherState::Shadowed(first.clone())
    } else if !found.is_empty() || path_has_dir(&path_var, dir, os) {
        done()
    } else {
        LauncherState::NotOnPath {
            dir: dir.to_path_buf(),
            hint: (os == Os::Linux).then(|| LINUX_PATH_HINT.to_string()),
        }
    };
    Ok(LauncherOutcome { state, written })
}

/// The separator of PATH entries.
fn separator(os: Os) -> char {
    match os {
        Os::Linux => ':',
        Os::Windows => ';',
    }
}

/// What each family of shells finds as `gvsd` on the PATH.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct PathLookup {
    /// Windows `cmd` and PowerShell: `gvsd` plus an extension of `PATHEXT` (`.COM;.EXE;.BAT;.CMD` without it).
    pub with_ext: Option<PathBuf>,
    /// Linux shells, and Git Bash on Windows: the extensionless `gvsd`.
    pub bare: Option<PathBuf>,
}

impl PathLookup {
    /// What was found, `with_ext` first.
    pub fn all(&self) -> Vec<PathBuf> {
        self.with_ext
            .iter()
            .chain(self.bare.iter())
            .cloned()
            .collect()
    }
}

/// The `gvsd` each family of shells finds walking `path_var`; `runnable` says whether a candidate is a file the shell
/// would run (the OS part, so the logic is tested on any system). Relative entries (`.`) are skipped: they mean another
/// folder for each process, one of them the temporary folder the app calls from. Windows: the `PATHEXT` search and
/// the extensionless one are separate, each with its own first hit.
pub fn lookup_on_path_with(
    path_var: &str,
    os: Os,
    pathext: Option<&str>,
    runnable: &dyn Fn(&Path) -> bool,
) -> PathLookup {
    let folders: Vec<&Path> = path_var
        .split(separator(os))
        .filter(|entry| Path::new(entry).is_absolute())
        .map(Path::new)
        .collect();
    let bare = folders
        .iter()
        .map(|folder| folder.join("gvsd"))
        .find(|candidate| runnable(candidate));
    let with_ext = match os {
        Os::Linux => None,
        Os::Windows => {
            let list = pathext
                .filter(|value| !value.is_empty())
                .unwrap_or(".COM;.EXE;.BAT;.CMD");
            let extensions: Vec<String> = list
                .split(';')
                .filter(|ext| !ext.is_empty())
                .map(str::to_ascii_lowercase)
                .collect();
            folders
                .iter()
                .flat_map(|folder| {
                    extensions
                        .iter()
                        .map(move |ext| folder.join(format!("gvsd{ext}")))
                })
                .find(|candidate| runnable(candidate))
        }
    };
    PathLookup { with_ext, bare }
}

/// [`lookup_on_path_with`] against the real disk.
pub fn lookup_on_path(path_var: &str, os: Os, pathext: Option<&str>) -> PathLookup {
    lookup_on_path_with(path_var, os, pathext, &is_runnable)
}

/// The first `gvsd` found: the `PATHEXT` one on Windows (what `cmd` runs), else the extensionless one.
pub fn find_on_path(path_var: &str, os: Os, pathext: Option<&str>) -> Option<PathBuf> {
    let lookup = lookup_on_path(path_var, os, pathext);
    lookup.with_ext.or(lookup.bare)
}

/// Folder equality as the platform sees it: Windows ignores case and the trailing `\` or `/`.
fn same_dir(a: &Path, b: &Path, os: Os) -> bool {
    same_entry(&a.to_string_lossy(), &b.to_string_lossy(), os)
}

fn same_entry(a: &str, b: &str, os: Os) -> bool {
    match os {
        Os::Linux => a.trim_end_matches('/') == b.trim_end_matches('/'),
        Os::Windows => {
            let norm = |s: &str| s.replace('/', "\\").trim_end_matches('\\').to_lowercase();
            norm(a) == norm(b)
        }
    }
}

fn path_has_dir(path_var: &str, dir: &Path, os: Os) -> bool {
    path_var
        .split(separator(os))
        .any(|entry| !entry.is_empty() && same_entry(entry, &dir.to_string_lossy(), os))
}

/// `%NAME%` replaced by `env(NAME)` (unknown names stay as they are), as Windows expands a `REG_EXPAND_SZ`.
fn expand_windows(text: &str, env: &dyn Fn(&str) -> Option<String>) -> String {
    let mut out = String::new();
    let mut rest = text;
    while let Some(start) = rest.find('%') {
        out.push_str(&rest[..start]);
        let after = &rest[start + 1..];
        match after.find('%') {
            Some(end) if end > 0 => {
                let name = &after[..end];
                match env(name) {
                    Some(value) => out.push_str(&value),
                    None => out.push_str(&rest[start..start + end + 2]),
                }
                rest = &after[end + 1..];
            }
            _ => {
                out.push('%');
                rest = after;
            }
        }
    }
    out.push_str(rest);
    out
}

/// The user PATH with `dir` added at the end, or `None` when it is already there (case-insensitive, with or without
/// the trailing `\`, raw or after expanding `%VARIABLES%`). The rest stays as it was, empty entries (`;;`) included.
pub fn user_path_with(
    current: &str,
    dir: &str,
    env: &dyn Fn(&str) -> Option<String>,
) -> Option<String> {
    let present = current.split(';').any(|entry| {
        !entry.trim().is_empty()
            && (same_entry(entry.trim(), dir, Os::Windows)
                || same_entry(&expand_windows(entry.trim(), env), dir, Os::Windows))
    });
    if present {
        return None;
    }
    if current.is_empty() {
        return Some(dir.to_string());
    }
    let separator = if current.ends_with(';') { "" } else { ";" };
    Some(format!("{current}{separator}{dir}"))
}

/// Adds `dir` to the `Path` of `HKCU\Environment` if missing, keeping its type (`REG_EXPAND_SZ` or `REG_SZ`) and
/// contents (never `setx`, which cuts at 1024 characters), then tells the running programs. Only new terminals see
/// it. Returns whether it changed anything.
#[cfg(windows)]
pub fn add_to_user_path(dir: &Path) -> Result<bool, SetupError> {
    let env = |name: &str| std::env::var(name).ok();
    registry::add(&dir.to_string_lossy(), &env).map_err(|cause| SetupError {
        path: PathBuf::from(r"HKCU\Environment\Path"),
        cause,
    })
}

#[cfg(windows)]
mod registry {
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::Foundation::ERROR_FILE_NOT_FOUND;
    use windows_sys::Win32::System::Registry::{
        HKEY, HKEY_CURRENT_USER, KEY_QUERY_VALUE, KEY_SET_VALUE, REG_EXPAND_SZ, REG_SZ,
        REG_VALUE_TYPE, RegCloseKey, RegOpenKeyExW, RegQueryValueExW, RegSetValueExW,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        HWND_BROADCAST, SMTO_ABORTIFHUNG, SendMessageTimeoutW, WM_SETTINGCHANGE,
    };

    fn wide(text: &str) -> Vec<u16> {
        text.encode_utf16().chain(Some(0)).collect()
    }

    struct Key(HKEY);

    impl Drop for Key {
        fn drop(&mut self) {
            unsafe { RegCloseKey(self.0) };
        }
    }

    pub fn add(dir: &str, env: &dyn Fn(&str) -> Option<String>) -> Result<bool, String> {
        let subkey = wide("Environment");
        let name = wide("Path");
        let mut handle: HKEY = null_mut();
        let status = unsafe {
            RegOpenKeyExW(
                HKEY_CURRENT_USER,
                subkey.as_ptr(),
                0,
                KEY_QUERY_VALUE | KEY_SET_VALUE,
                &mut handle,
            )
        };
        if status != 0 {
            return Err(format!("cannot open the key (error {status})"));
        }
        let key = Key(handle);
        let mut kind: REG_VALUE_TYPE = 0;
        let mut size: u32 = 0;
        let status = unsafe {
            RegQueryValueExW(
                key.0,
                name.as_ptr(),
                null(),
                &mut kind,
                null_mut(),
                &mut size,
            )
        };
        let (current, kind) = if status == ERROR_FILE_NOT_FOUND {
            (String::new(), REG_EXPAND_SZ)
        } else if status != 0 {
            return Err(format!("cannot read the value (error {status})"));
        } else if kind != REG_SZ && kind != REG_EXPAND_SZ {
            return Err(format!(
                "the value is of type {kind}, not a string: left as it is"
            ));
        } else {
            let mut buffer = vec![0u16; (size as usize).div_ceil(2) + 1];
            let mut bytes = (buffer.len() * 2) as u32;
            let status = unsafe {
                RegQueryValueExW(
                    key.0,
                    name.as_ptr(),
                    null(),
                    &mut kind,
                    buffer.as_mut_ptr().cast(),
                    &mut bytes,
                )
            };
            if status != 0 {
                return Err(format!("cannot read the value (error {status})"));
            }
            buffer.truncate(bytes as usize / 2);
            while buffer.last() == Some(&0) {
                buffer.pop();
            }
            (
                String::from_utf16(&buffer).map_err(|e| e.to_string())?,
                kind,
            )
        };
        let Some(new) = super::user_path_with(&current, dir, env) else {
            return Ok(false);
        };
        let data = wide(&new);
        let status = unsafe {
            RegSetValueExW(
                key.0,
                name.as_ptr(),
                0,
                kind,
                data.as_ptr().cast(),
                (data.len() * 2) as u32,
            )
        };
        if status != 0 {
            return Err(format!("cannot write the value (error {status})"));
        }
        let area = wide("Environment");
        unsafe {
            SendMessageTimeoutW(
                HWND_BROADCAST,
                WM_SETTINGCHANGE,
                0,
                area.as_ptr() as isize,
                SMTO_ABORTIFHUNG,
                5000,
                null_mut(),
            )
        };
        Ok(true)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn none(_: &str) -> Option<String> {
        None
    }

    #[test]
    fn user_path_decisions() {
        let dir = r"C:\Prof\Añe\AppData\Local\gvsd\bin";
        let env =
            |name: &str| (name == "LOCALAPPDATA").then(|| r"C:\Prof\Añe\AppData\Local".to_string());
        // Missing: appended, contents and type kept, `;;` kept.
        assert_eq!(
            user_path_with(r"C:\a;;%USERPROFILE%\b", dir, &env).as_deref(),
            Some(r"C:\a;;%USERPROFILE%\b;C:\Prof\Añe\AppData\Local\gvsd\bin")
        );
        // Empty and trailing `;`.
        assert_eq!(user_path_with("", dir, &env).as_deref(), Some(dir));
        assert_eq!(
            user_path_with(r"C:\a;", dir, &env).as_deref(),
            Some(r"C:\a;C:\Prof\Añe\AppData\Local\gvsd\bin")
        );
        // Already there: other case, trailing `\`, `/`, or as `%LOCALAPPDATA%`.
        assert_eq!(
            user_path_with(r"C:\a;c:\prof\añe\appdata\local\GVSD\bin\", dir, &env),
            None
        );
        assert_eq!(
            user_path_with("C:/Prof/Añe/AppData/Local/gvsd/bin", dir, &env),
            None
        );
        assert_eq!(
            user_path_with(r"%LOCALAPPDATA%\gvsd\bin;C:\a", dir, &env),
            None
        );
        // A prefix is not the folder.
        assert!(user_path_with(r"C:\Prof\Añe\AppData\Local\gvsd\bin2", dir, &none).is_some());
    }

    #[test]
    fn expansion_keeps_unknown_and_lone_percent() {
        let env = |name: &str| (name == "A").then(|| "x".to_string());
        assert_eq!(expand_windows("%A%\\%B%\\100%", &env), "x\\%B%\\100%");
    }

    #[test]
    fn cmd_paths_use_the_variables() {
        let env =
            |name: &str| (name == "LOCALAPPDATA").then(|| r"C:\Prof\Añe\AppData\Local".to_string());
        let text = cmd_launcher(
            Path::new(r"C:\Python313\python.exe"),
            Path::new(r"C:\Prof\Añe\AppData\Local\gvsd\cli\1"),
            &env,
        );
        assert!(
            text.contains("set \"PYTHONPATH=%LOCALAPPDATA%\\gvsd\\cli\\1\"\r\n"),
            "{text}"
        );
        assert!(
            text.contains("\"C:\\Python313\\python.exe\" -c \"import sys;"),
            "{text}"
        );
        assert!(
            text.contains("run_module('gvsd'") && text.contains("%*\r\n"),
            "{text}"
        );
        assert!(text.contains(LAUNCHER_MARK));
    }

    #[test]
    fn windows_sh_launcher_uses_forward_slashes() {
        let text = sh_launcher(
            Path::new(r"C:\Py\python.exe"),
            Path::new(r"C:\it's\cli"),
            Os::Windows,
        );
        assert!(text.contains("PYTHONPATH='C:/it'\\''s/cli'\n"), "{text}");
        assert!(text.contains("exec 'C:/Py/python.exe' -c '"), "{text}");
    }
}
