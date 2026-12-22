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

/// An argument of `Exec=` of the desktop entry. `%` is always doubled; quoted when it needs it, and inside the
/// quotes `"` `` ` `` `$` `\` are escaped with `\` in the Exec value and that bar is doubled again in the file.
/// A control character (line breaks included) is an error.
fn exec_quote(text: &str) -> Result<String, String> {
    if text.chars().any(char::is_control) {
        return Err(format!("la ruta tiene un carácter de control: {text:?}"));
    }
    let plain = !text.is_empty()
        && text
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "/._-+,:@%".contains(c));
    let mut out = String::new();
    if !plain {
        out.push('"');
    }
    for c in text.chars() {
        match c {
            '"' | '`' | '$' if !plain => {
                out.push_str("\\\\");
                out.push(c);
            }
            '\\' if !plain => out.push_str("\\\\\\\\"),
            '%' => out.push_str("%%"),
            _ => out.push(c),
        }
    }
    if !plain {
        out.push('"');
    }
    Ok(out)
}

/// The path as UTF-8 without control characters, or why it cannot be registered.
fn checked_path(program: &Path) -> Result<&str, String> {
    let text = program
        .to_str()
        .ok_or_else(|| format!("la ruta no es UTF-8: {}", program.display()))?;
    if text.chars().any(char::is_control) {
        return Err(format!("la ruta tiene un carácter de control: {text:?}"));
    }
    Ok(text)
}

/// The content of the `.desktop` file: no window, it only starts the Vigía.
pub fn desktop_entry(program: &Path) -> Result<String, String> {
    Ok(format!(
        "[Desktop Entry]\nType=Application\nName=GVSDealer Vigía\nExec={} {ARGUMENT}\nTerminal=false\nNoDisplay=true\n\
         X-GNOME-Autostart-enabled=true\n",
        exec_quote(checked_path(program)?)?
    ))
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
            std::fs::write(&file, desktop_entry(program)?)
                .map_err(|e| format!("{}: {e}", file.display()))
        }
        None => match std::fs::remove_file(&file) {
            Ok(()) => Ok(()),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
            Err(e) => Err(format!("{}: {e}", file.display())),
        },
    }
}

/// The program that starts the Vigía on this system.
fn current_program() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    Ok(program(std::env::var_os("APPIMAGE").as_deref(), &exe))
}

/// Whether `os` (a value of `std::env::consts::OS`) registers with the XDG autostart: only Linux does.
fn uses_xdg(os: &str) -> bool {
    os == "linux"
}

/// Whether `program` is a development build (`cargo run`: a `target/debug` or `target/<triple>/debug` folder), which
/// must not be registered at login: it would start a binary that the next `cargo clean` deletes.
fn is_dev_build(program: &Path) -> bool {
    let parts: Vec<_> = program.components().map(|c| c.as_os_str()).collect();
    parts.iter().enumerate().any(|(i, part)| {
        *part == OsStr::new("target")
            && parts[i + 1..]
                .iter()
                .take(2)
                .any(|next| *next == OsStr::new("debug"))
    })
}

/// Registers (`enabled`) or unregisters the Vigía at login on this system.
pub fn sync(enabled: bool) -> Result<(), String> {
    let program = current_program()?;
    checked_path(&program)?;
    #[cfg(target_os = "windows")]
    {
        if enabled && is_dev_build(&program) {
            return Ok(());
        }
        windows_run(enabled.then(|| run_value(&program)))
    }
    #[cfg(not(target_os = "windows"))]
    {
        let config = dirs::config_dir().ok_or("sin carpeta de configuración")?;
        sync_xdg(enabled, &program, std::env::consts::OS, &config)
    }
}

/// The XDG registration of `program` under `config`: only on Linux (`os`), and never a development build.
#[cfg_attr(target_os = "windows", allow(dead_code))]
fn sync_xdg(enabled: bool, program: &Path, os: &str, config: &Path) -> Result<(), String> {
    if !uses_xdg(os) || (enabled && is_dev_build(program)) {
        return Ok(());
    }
    apply_desktop(&autostart_dir(config), enabled.then_some(program))
}

/// Whether the Vigía is registered at login now.
fn registered() -> bool {
    #[cfg(target_os = "windows")]
    {
        windows_reg(&query_args()).is_ok_and(|code| code == 0)
    }
    #[cfg(not(target_os = "windows"))]
    {
        dirs::config_dir().is_some_and(|c| registered_xdg(std::env::consts::OS, &c))
    }
}

/// Whether the XDG entry is registered under `config`: never where `os` does not use it, so a file left there by
/// the v0.3 does not keep the Vigía from starting.
#[cfg_attr(target_os = "windows", allow(dead_code))]
fn registered_xdg(os: &str, config: &Path) -> bool {
    uses_xdg(os) && autostart_dir(config).join(DESKTOP_FILE).exists()
}

/// Starts `gvsd-app --vigia` apart from this process (its lock keeps it from running twice).
pub fn launch() -> Result<(), String> {
    spawn_vigia(&current_program()?)
}

fn spawn_vigia(program: &Path) -> Result<(), String> {
    use std::process::{Command, Stdio};
    let mut command = Command::new(program);
    command
        .arg(ARGUMENT)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        command.process_group(0);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        const DETACHED_PROCESS: u32 = 0x0000_0008;
        command.creation_flags(CREATE_NO_WINDOW | DETACHED_PROCESS);
    }
    command.spawn().map(|_| ()).map_err(|e| e.to_string())
}

/// The arguments of `reg` to look for the Run value.
#[cfg_attr(not(windows), allow(dead_code))]
fn query_args() -> Vec<String> {
    ["query", RUN_KEY, "/v", RUN_VALUE]
        .map(String::from)
        .to_vec()
}

/// The arguments of `reg` to write (`Some(value)`) or delete (`None`) the Run value.
#[cfg_attr(not(windows), allow(dead_code))]
fn change_args(value: Option<&str>) -> Vec<String> {
    match value {
        Some(value) => [
            "add", RUN_KEY, "/v", RUN_VALUE, "/t", "REG_SZ", "/d", value, "/f",
        ]
        .map(String::from)
        .to_vec(),
        None => ["delete", RUN_KEY, "/v", RUN_VALUE, "/f"]
            .map(String::from)
            .to_vec(),
    }
}

/// `reg.exe` from `System32` when `SystemRoot` is known, otherwise the one in the path.
#[cfg_attr(not(windows), allow(dead_code))]
fn reg_program(system_root: Option<&OsStr>) -> PathBuf {
    match system_root {
        Some(root) if !root.is_empty() => Path::new(root).join("System32").join("reg.exe"),
        _ => PathBuf::from("reg"),
    }
}

/// Runs `reg` and gives its exit code (an error text when it cannot run or has no code).
#[cfg(target_os = "windows")]
fn windows_reg(args: &[String]) -> Result<i32, String> {
    let output = std::process::Command::new(reg_program(std::env::var_os("SystemRoot").as_deref()))
        .args(args)
        .output()
        .map_err(|e| e.to_string())?;
    output
        .status
        .code()
        .ok_or_else(|| String::from_utf8_lossy(&output.stderr).trim().to_string())
}

#[cfg(target_os = "windows")]
fn windows_run(value: Option<String>) -> Result<(), String> {
    if value.is_none() {
        // The code 1 of `reg delete` is not only «it was not there»: look first.
        match windows_reg(&query_args())? {
            0 => {}
            1 => return Ok(()),
            code => return Err(format!("reg query: código {code}")),
        }
    }
    match windows_reg(&change_args(value.as_deref()))? {
        0 => Ok(()),
        code => Err(format!("reg: código {code}")),
    }
}

/// The decision at the start: follows `enabled`, and launches the Vigía when it was not registered yet (so it is
/// already running this session). A failure only goes to `log`; nothing blocks.
fn start_with(
    enabled: bool,
    was_registered: bool,
    sync: fn(bool) -> Result<(), String>,
    launch: fn() -> Result<(), String>,
    log: &mut dyn FnMut(String),
) {
    if let Err(error) = sync(enabled) {
        log(strings::autostart_failed(&error));
        return;
    }
    if enabled
        && !was_registered
        && let Err(error) = launch()
    {
        log(strings::autostart_failed(&error));
    }
}

/// At the start of the app: registers or unregisters following `vigia.json` (on when there is no file). A failure
/// only goes to the log of the Vigía.
pub fn sync_from_settings() {
    let Some(dir) = VigiaDir::default_location() else {
        return;
    };
    let enabled = dir.minutes().is_some();
    start_with(enabled, registered(), sync, launch, &mut |text| {
        dir.log(&text)
    });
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
        let text = desktop_entry(Path::new("/opt/u/GVSD.AppImage")).unwrap();
        assert!(
            text.contains("Exec=/opt/u/GVSD.AppImage --vigia\n"),
            "{text}"
        );
        assert!(text.contains("Terminal=false"));
        assert!(text.starts_with("[Desktop Entry]\n"));
        let spaced = desktop_entry(Path::new("/opt/u/My Apps/GVSD.AppImage")).unwrap();
        assert!(
            spaced.contains("Exec=\"/opt/u/My Apps/GVSD.AppImage\" --vigia\n"),
            "{spaced}"
        );
    }

    #[test]
    fn only_linux_uses_xdg_and_a_dev_build_is_not_registered() {
        assert!(uses_xdg("linux"));
        assert!(!uses_xdg("macos"));
        assert!(is_dev_build(Path::new("/h/r/app/target/debug/gvsd-app")));
        assert!(is_dev_build(Path::new(
            "/h/r/target/x86_64-unknown-linux-gnu/debug/gvsd-app"
        )));
        assert!(!is_dev_build(Path::new("/opt/u/GVSD.AppImage")));
        assert!(!is_dev_build(Path::new("/h/target/release/gvsd-app")));
    }

    #[test]
    fn sync_registers_only_a_real_build_on_linux() {
        let config = temp("sync");
        let file = autostart_dir(&config).join(DESKTOP_FILE);
        let dev = Path::new("/h/r/app/target/debug/gvsd-app");
        sync_xdg(true, dev, "linux", &config).unwrap();
        assert!(!file.exists(), "a development build is not registered");
        sync_xdg(true, Path::new("/x/app"), "macos", &config).unwrap();
        assert!(!file.exists(), "macOS has no XDG autostart");
        sync_xdg(true, Path::new("/x/app"), "linux", &config).unwrap();
        assert!(file.exists());
        sync_xdg(false, dev, "linux", &config).unwrap();
        assert!(!file.exists(), "turning it off always removes it");
        let _ = std::fs::remove_dir_all(&config);
    }

    #[test]
    fn an_old_desktop_entry_does_not_count_outside_linux() {
        let config = temp("registered");
        assert!(!registered_xdg("linux", &config));
        apply_desktop(&autostart_dir(&config), Some(Path::new("/x/app"))).unwrap();
        assert!(registered_xdg("linux", &config));
        assert!(!registered_xdg("macos", &config), "the file of the v0.3");
        let _ = std::fs::remove_dir_all(&config);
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

    #[test]
    fn exec_quote_escapes_each_reserved_character() {
        assert_eq!(exec_quote("/opt/u/a b").unwrap(), "\"/opt/u/a b\"");
        assert_eq!(exec_quote("/opt/u/50%").unwrap(), "/opt/u/50%%");
        assert_eq!(exec_quote("/opt/u/a %1").unwrap(), "\"/opt/u/a %%1\"");
        assert_eq!(exec_quote("/opt/u/a\"b").unwrap(), "\"/opt/u/a\\\\\"b\"");
        assert_eq!(exec_quote("/opt/u/a`b").unwrap(), "\"/opt/u/a\\\\`b\"");
        assert_eq!(exec_quote("/opt/u/a$b").unwrap(), "\"/opt/u/a\\\\$b\"");
        assert_eq!(exec_quote("/opt/u/a\\b").unwrap(), "\"/opt/u/a\\\\\\\\b\"");
    }

    #[test]
    fn a_control_character_or_a_non_utf8_path_is_refused() {
        for bad in ["/opt/u/a\nb", "/opt/u/a\rb", "/opt/u/a\tb"] {
            let error = exec_quote(bad).unwrap_err();
            assert!(error.contains("control"), "{error}");
            assert!(
                desktop_entry(Path::new(bad))
                    .unwrap_err()
                    .contains("control")
            );
        }
        #[cfg(unix)]
        {
            use std::os::unix::ffi::OsStrExt;
            let path = Path::new(OsStr::from_bytes(b"/opt/u/\xff"));
            assert!(desktop_entry(path).unwrap_err().contains("UTF-8"));
        }
    }

    #[test]
    fn the_reg_arguments_and_program() {
        assert_eq!(query_args()[0], "query");
        assert_eq!(change_args(None)[0], "delete");
        assert_eq!(change_args(Some("v"))[7], "v");
        assert_eq!(
            reg_program(Some(OsStr::new("/opt/u/Win"))),
            Path::new("/opt/u/Win").join("System32").join("reg.exe")
        );
        assert_eq!(reg_program(None), PathBuf::from("reg"));
    }

    #[test]
    fn start_launches_only_when_it_registers_for_the_first_time() {
        use std::sync::atomic::{AtomicU32, Ordering};
        static LAUNCHED: AtomicU32 = AtomicU32::new(0);
        fn ok(_: bool) -> Result<(), String> {
            Ok(())
        }
        fn launch() -> Result<(), String> {
            LAUNCHED.fetch_add(1, Ordering::SeqCst);
            Err("no".into())
        }
        let mut logs = Vec::new();
        start_with(true, true, ok, launch, &mut |t| logs.push(t));
        start_with(false, false, ok, launch, &mut |t| logs.push(t));
        assert_eq!(LAUNCHED.load(Ordering::SeqCst), 0);
        start_with(true, false, ok, launch, &mut |t| logs.push(t));
        assert_eq!(LAUNCHED.load(Ordering::SeqCst), 1);
        assert_eq!(logs.len(), 1, "a failed launch only goes to the log");
    }
}
