//! Edge cases covered:
//! - no APPDIR (or empty): nothing changes.
//! - path lists: only the entries inside APPDIR go; the user's own stay, in order; a sibling folder that merely
//!   starts with the same text stays; the empty entry `AppRun` leaves goes; nothing left -> removed.
//! - lists without an entry inside APPDIR, PYTHONHOME and PYTHONDONTWRITEBYTECODE of the user: untouched.
//! - APPDIR and APPIMAGE stay.
//! - APPDIR through a symlink: entries written with the resolved folder or with APPDIR itself go.
//! - a real python3 with the environment of `AppRun` dies for lack of `encodings`, and runs after the changes;
//!   without python3 it skips in local and fails in the CI.
#![cfg(unix)]

use gvsd_setup::{EnvChange, clean_appimage_env};
use std::ffi::{OsStr, OsString};

const APPDIR: &str = "/tmp/.mount_gvsd";

fn changes(pairs: &[(&str, &str)], appdir: Option<&str>) -> Vec<EnvChange> {
    let vars = pairs.iter().map(|(k, v)| (k.into(), v.into()));
    clean_appimage_env(vars, appdir.map(OsStr::new))
}

fn set(name: &str, value: &str) -> EnvChange {
    (name.into(), Some(value.into()))
}

fn removed(name: &str) -> EnvChange {
    (OsString::from(name), None)
}

#[test]
fn nothing_changes_without_appdir() {
    let vars = [
        ("PATH", "/tmp/.mount_gvsd/usr/bin:/usr/bin"),
        ("PYTHONHOME", "/tmp/.mount_gvsd/usr/"),
    ];
    assert_eq!(changes(&vars, None), []);
    assert_eq!(changes(&vars, Some("")), []);
}

#[test]
fn only_what_is_inside_the_image_goes() {
    let vars = [
        ("APPDIR", APPDIR),
        ("APPIMAGE", "/opt/u/GVSDealer.AppImage"),
        (
            "PATH",
            "/tmp/.mount_gvsd/usr/bin/:/opt/u/bin:/tmp/.mount_gvsd-mine/bin:/usr/bin",
        ),
        ("LD_LIBRARY_PATH", "/tmp/.mount_gvsd/usr/lib/:"),
        (
            "QT_PLUGIN_PATH",
            "/tmp/.mount_gvsd/usr/lib/qt5/plugins/:/opt/qt",
        ),
        ("XDG_DATA_DIRS", "/usr/share:"),
        ("PYTHONHOME", "/tmp/.mount_gvsd/usr/"),
        ("PYTHONDONTWRITEBYTECODE", "1"),
    ];
    assert_eq!(
        changes(&vars, Some(APPDIR)),
        [
            set("PATH", "/opt/u/bin:/tmp/.mount_gvsd-mine/bin:/usr/bin"),
            removed("LD_LIBRARY_PATH"),
            set("QT_PLUGIN_PATH", "/opt/qt"),
            removed("PYTHONHOME"),
            removed("PYTHONDONTWRITEBYTECODE"),
        ]
    );
}

#[test]
fn an_appdir_behind_a_symlink_is_the_same_image() {
    let base = std::env::temp_dir().join(format!("gvsd-appdir-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&base);
    std::fs::create_dir_all(base.join("real")).unwrap();
    std::os::unix::fs::symlink(base.join("real"), base.join("link")).unwrap();
    let link = base.join("link");
    let real = std::fs::canonicalize(&link).unwrap();
    let (link, real) = (link.to_str().unwrap(), real.to_str().unwrap());
    let path = format!("{real}/usr/bin:{link}/bin:/usr/bin");
    let home = format!("{real}/usr/");
    let found = changes(&[("PATH", &path), ("PYTHONHOME", &home)], Some(link));
    std::fs::remove_dir_all(&base).unwrap();
    assert_eq!(found, [set("PATH", "/usr/bin"), removed("PYTHONHOME")]);
}

#[test]
fn the_python_settings_of_the_user_stay() {
    let vars = [
        ("PYTHONHOME", "/opt/python"),
        ("PYTHONDONTWRITEBYTECODE", "1"),
    ];
    assert_eq!(changes(&vars, Some(APPDIR)), []);
}

#[cfg(target_os = "linux")]
#[test]
fn python_runs_once_the_environment_of_apprun_is_cleaned() {
    use std::process::Command;
    if Command::new("python3").arg("--version").output().is_err() {
        assert!(
            std::env::var_os("CI").is_none(),
            "python3 is missing in the CI"
        );
        eprintln!("skipped: python3 is not available");
        return;
    }
    let apprun = [
        ("PYTHONHOME", "/tmp/.mount_gvsd/usr/"),
        ("PYTHONPATH", "/tmp/.mount_gvsd/usr/share/pyshared/:"),
        ("PYTHONDONTWRITEBYTECODE", "1"),
    ];
    let python = || {
        let mut command = Command::new("python3");
        command.args(["-c", "pass"]).envs(apprun);
        command
    };

    let broken = python().output().unwrap();
    let error = String::from_utf8_lossy(&broken.stderr);
    assert!(!broken.status.success());
    assert!(error.contains("No module named 'encodings'"), "{error}");

    let mut cleaned = python();
    for (name, value) in changes(&apprun, Some(APPDIR)) {
        match value {
            Some(value) => cleaned.env(name, value),
            None => cleaned.env_remove(name),
        };
    }
    let fixed = cleaned.output().unwrap();
    assert!(
        fixed.status.success(),
        "{}",
        String::from_utf8_lossy(&fixed.stderr)
    );
}
