//! The `gvsd-app` binary: opens the window of GVSDealer, or runs the Vigía with `--vigia`.
// Release builds on Windows open no console window (h6-instalador.md); debug builds keep it for the logs.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use freya::prelude::{LaunchConfig, launch};

/// Takes out of the process what the AppImage's `AppRun` put there, so that no child inherits it.
#[cfg(target_os = "linux")]
fn clean_appimage_env() {
    let appdir = std::env::var_os("APPDIR");
    for (name, value) in gvsd_setup::clean_appimage_env(std::env::vars_os(), appdir.as_deref()) {
        // SAFETY: first thing in `main`, no other thread exists yet.
        unsafe {
            match value {
                Some(value) => std::env::set_var(name, value),
                None => std::env::remove_var(name),
            }
        }
    }
}

/// The smoke test of the Linux packages (release.yml): runs `python3 -c pass` with the environment every child of the
/// app inherits and ends with its status; no window.
#[cfg(target_os = "linux")]
fn check_child_env() -> std::process::ExitCode {
    use std::process::{Command, ExitCode};
    let output = match Command::new("python3").args(["-c", "pass"]).output() {
        Ok(output) => output,
        Err(error) => {
            eprintln!("gvsd-app: cannot run python3: {error}");
            return ExitCode::FAILURE;
        }
    };
    if output.status.success() {
        return ExitCode::SUCCESS;
    }
    eprintln!(
        "gvsd-app: a child of the app fails: python3 -c pass ({})\n{}",
        output.status,
        String::from_utf8_lossy(&output.stderr)
    );
    // Killed by a signal there is no code.
    let code = output
        .status
        .code()
        .and_then(|code| u8::try_from(code).ok());
    code.map_or(ExitCode::FAILURE, ExitCode::from)
}

fn main() -> std::process::ExitCode {
    #[cfg(target_os = "linux")]
    {
        // The cleanup goes first: the check runs with what it leaves, like any other child.
        clean_appimage_env();
        if std::env::args_os()
            .nth(1)
            .is_some_and(|arg| arg == "--check-child-env")
        {
            return check_child_env();
        }
    }
    // The Vigía: no window (ADR 0005).
    if std::env::args_os()
        .nth(1)
        .is_some_and(|arg| arg == gvsd_app::vigia_run::ARGUMENT)
    {
        return gvsd_app::vigia_run::main();
    }
    let config = gvsd_app::tokens::FONTS
        .into_iter()
        .fold(LaunchConfig::new(), |config, (name, data)| {
            config.with_font(name, data)
        });
    // Registers (or unregisters) the Vigía at login; a failure only goes to its log.
    gvsd_app::autostart::sync_from_settings();
    launch(config.with_window(gvsd_app::window()));
    std::process::ExitCode::SUCCESS
}
