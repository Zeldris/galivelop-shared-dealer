//! The registration of the Vigía at login: XDG autostart on Linux, `HKCU\...\Run` on Windows (v0.3 design).
//!
//! The pure core (the `.desktop` text, the command, the Windows value) is tested; the effects are the smallest
//! possible. The app redoes it on every start with [`sync_from_settings`]; Ajustes calls [`sync`].
use std::ffi::OsStr;
use std::path::{Path, PathBuf};

use crate::strings;
use crate::vigia_run::{ARGUMENT, VigiaDir};

/// The file of the XDG autostart, in the folder of the autostart entries.
pub const DESKTOP_FILE: &str = "gvsd-vigia.desktop";
/// The value of the Run key of Windows.
pub const RUN_VALUE: &str = "gvsd-vigia";
/// The Run key of the current user.
pub const RUN_KEY: &str = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run";

/// The program to start: the AppImage when the app runs as one, otherwise the current executable.
pub fn program(appimage: Option<&OsStr>, current_exe: &Path) -> PathBuf {
    match appimage {
        Some(path) if !path.is_empty() => PathBuf::from(path),
        _ => current_exe.to_path_buf(),
    }
}

/// An argument of `Exec=` of the desktop entry: quoted when it needs it (spec: `"` `` ` `` `$` `\` escaped with `\`).
fn exec_quote(text: &str) -> String {
    let plain = !text.is_empty()
        && text
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "/._-+,:@%".contains(c));
    if plain {
        return text.to_string();
    }
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' | '`' | '$' | '\\' => {
                out.push('\\');
                out.push(c);
            }
            '%' => out.push_str("%%"),
            _ => out.push(c),
        }
    }
    out.push('"');
    out
}

/// The content of the `.desktop` file: no window, it only starts the Vigía.
pub fn desktop_entry(program: &Path) -> String {
    format!(
        "[Desktop Entry]\nType=Application\nName=GVSDealer Vigía\nExec={} {ARGUMENT}\nTerminal=false\nNoDisplay=true\n\
         X-GNOME-Autostart-enabled=true\n",
        exec_quote(&program.to_string_lossy())
    )
}

/// The value of the Windows Run key: the path quoted, then the argument.
pub fn run_value(program: &Path) -> String {
    format!("\"{}\" {ARGUMENT}", program.display())
}

/// The folder of the autostart entries under a configuration folder.
pub fn autostart_dir(config_dir: &Path) -> PathBuf {
    config_dir.join("autostart")
}

/// Writes (`Some(program)`) or removes (`None`) the `.desktop` file in `dir`; a missing file to remove is fine.
pub fn apply_desktop(dir: &Path, program: Option<&Path>) -> Result<(), String> {
    let file = dir.join(DESKTOP_FILE);
    match program {
        Some(program) => {
            std::fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
            std::fs::write(&file, desktop_entry(program))
                .map_err(|e| format!("{}: {e}", file.display()))
        }
        None => match std::fs::remove_file(&file) {
            Ok(()) => Ok(()),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
            Err(e) => Err(format!("{}: {e}", file.display())),
        },
    }
}

/// Registers (`enabled`) or unregisters the Vigía at login on this system.
pub fn sync(enabled: bool) -> Result<(), String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let program = program(std::env::var_os("APPIMAGE").as_deref(), &exe);
    #[cfg(target_os = "windows")]
    {
        windows_run(enabled.then(|| run_value(&program)))
    }
    #[cfg(not(target_os = "windows"))]
    {
        let config = dirs::config_dir().ok_or("sin carpeta de configuración")?;
        apply_desktop(
            &autostart_dir(&config),
            enabled.then_some(program.as_path()),
        )
    }
}

#[cfg(target_os = "windows")]
fn windows_run(value: Option<String>) -> Result<(), String> {
    use std::process::Command;
    let removing = value.is_none();
    let mut command = Command::new("reg");
    match value {
        Some(value) => command.args([
            "add", RUN_KEY, "/v", RUN_VALUE, "/t", "REG_SZ", "/d", &value, "/f",
        ]),
        None => command.args(["delete", RUN_KEY, "/v", RUN_VALUE, "/f"]),
    };
    let output = command.output().map_err(|e| e.to_string())?;
    // Deleting what is not there is fine.
    if output.status.success() || (removing && output.status.code() == Some(1)) {
        return Ok(());
    }
    Err(String::from_utf8_lossy(&output.stderr).trim().to_string())
}

/// At the start of the app: registers or unregisters following `vigia.json` (on when there is no file). A failure
/// only goes to the log of the Vigía.
pub fn sync_from_settings() {
    let Some(dir) = VigiaDir::default_location() else {
        return;
    };
    if let Err(error) = sync(dir.minutes().is_some()) {
        dir.log(&strings::autostart_failed(&error));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp(name: &str) -> PathBuf {
        let dir =
            std::env::temp_dir().join(format!("gvsd-autostart-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        dir
    }

    #[test]
    fn the_appimage_wins_over_the_current_exe() {
        let exe = Path::new("/usr/bin/gvsd-app");
        assert_eq!(
            program(Some(OsStr::new("/opt/u/GVSD.AppImage")), exe),
            PathBuf::from("/opt/u/GVSD.AppImage")
        );
        assert_eq!(program(None, exe), exe);
        assert_eq!(program(Some(OsStr::new("")), exe), exe);
    }

    #[test]
    fn the_desktop_entry_runs_the_vigia_without_window() {
        let text = desktop_entry(Path::new("/opt/u/GVSD.AppImage"));
        assert!(
            text.contains("Exec=/opt/u/GVSD.AppImage --vigia\n"),
            "{text}"
        );
        assert!(text.contains("Terminal=false"));
        assert!(text.starts_with("[Desktop Entry]\n"));
        let spaced = desktop_entry(Path::new("/opt/u/My Apps/GVSD.AppImage"));
        assert!(
            spaced.contains("Exec=\"/opt/u/My Apps/GVSD.AppImage\" --vigia\n"),
            "{spaced}"
        );
    }

    #[test]
    fn the_windows_value_quotes_the_path() {
        assert_eq!(
            run_value(Path::new(r"C:\Program Files\GVSD\gvsd-app.exe")),
            r#""C:\Program Files\GVSD\gvsd-app.exe" --vigia"#
        );
    }

    #[test]
    fn it_writes_and_removes_the_entry_in_the_given_folder() {
        let dir = autostart_dir(&temp("apply"));
        let file = dir.join(DESKTOP_FILE);
        apply_desktop(&dir, Some(Path::new("/x/app"))).unwrap();
        assert!(
            std::fs::read_to_string(&file)
                .unwrap()
                .contains("Exec=/x/app --vigia")
        );
        apply_desktop(&dir, None).unwrap();
        assert!(!file.exists());
        // Removing what is not there is not an error.
        apply_desktop(&dir, None).unwrap();
        let _ = std::fs::remove_dir_all(dir.parent().unwrap());
    }
}
