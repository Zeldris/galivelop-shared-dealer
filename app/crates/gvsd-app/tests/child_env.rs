//! `gvsd-app --check-child-env`, the smoke test of the packages (release.yml), run as the real binary with no display.
//!
//! Edge cases covered:
//! - with the environment of `AppRun`, python3 runs: exit 0.
//! - a broken environment the cleanup does not own (no APPDIR): the exit status of the child and the cause.
//! - no python3 on the PATH: it fails naming what it could not run.
//!
//! Without python3 the cases that need it skip in local and fail in the CI.
#![cfg(target_os = "linux")]

use std::process::{Command, Output};

const APPDIR: &str = "/tmp/.mount_gvsd";

fn python_is_missing() -> bool {
    if Command::new("python3").arg("--version").output().is_ok() {
        return false;
    }
    assert!(
        std::env::var_os("CI").is_none(),
        "python3 is missing in the CI"
    );
    eprintln!("skipped: python3 is not available");
    true
}

fn check(vars: &[(&str, &str)]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_gvsd-app"))
        .arg("--check-child-env")
        .env_remove("APPDIR")
        .envs(vars.iter().copied())
        .output()
        .expect("gvsd-app")
}

#[test]
fn a_child_runs_under_the_environment_of_apprun() {
    if python_is_missing() {
        return;
    }
    let output = check(&[
        ("APPDIR", APPDIR),
        ("PYTHONHOME", "/tmp/.mount_gvsd/usr/"),
        ("PYTHONPATH", "/tmp/.mount_gvsd/usr/share/pyshared/:"),
        ("PYTHONDONTWRITEBYTECODE", "1"),
    ]);
    let error = String::from_utf8_lossy(&output.stderr);
    assert!(output.status.success(), "{error}");
}

#[test]
fn a_broken_child_gives_its_status_and_the_cause() {
    if python_is_missing() {
        return;
    }
    let output = check(&[("PYTHONHOME", "/tmp/.mount_gvsd/usr/")]);
    let error = String::from_utf8_lossy(&output.stderr);
    // python3 dies with 1 when it cannot start.
    assert_eq!(output.status.code(), Some(1), "{error}");
    assert!(
        error.contains("a child of the app fails: python3 -c pass"),
        "{error}"
    );
    assert!(error.contains("No module named 'encodings'"), "{error}");
}

#[test]
fn a_child_that_cannot_start_is_named() {
    let output = check(&[("PATH", "/nonexistent")]);
    let error = String::from_utf8_lossy(&output.stderr);
    assert_eq!(output.status.code(), Some(1), "{error}");
    assert!(error.contains("cannot run python3"), "{error}");
}
