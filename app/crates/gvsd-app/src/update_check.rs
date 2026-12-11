//! The daily check of a new version, run by the Vigía (VER-1, step 2a).
//!
//! It asks `git ls-remote --tags` of [`update::REPO_URL`] at most once every 24 hours and keeps the answer in
//! `update.json`, in the folder of the Vigía (`VigiaDir::path(UPDATE_FILE)`):
//!
//! ```json
//! {"checked": "2026-12-11T13:05:09Z", "newest": "0.4.0", "notified": "0.4.0"}
//! ```
//! - `checked`: UTC stamp of the last successful check (`YYYY-MM-DDThh:mm:ssZ`); a failed one does not write it.
//! - `newest`: the highest stable version above the installed one, or `null` when there is none.
//! - `notified`: the last version a Notificación was shown for, or `null`; written only when it was shown.
//!
//! The app reads it with [`read_update`] (the pending new version, or `None`; a missing or corrupt file is `None`).
use std::process::Command;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};

use crate::strings;
use crate::update::{self, Version, newest_after, parse_stable_tags};
use crate::vigia::Notification;
use crate::vigia_run::{Notifier, VigiaDir, utc_stamp};

/// The file of the check, in the folder of the Vigía.
pub const UPDATE_FILE: &str = "update.json";
/// The time between two checks.
pub const INTERVAL: Duration = Duration::from_secs(24 * 3600);

/// The content of [`UPDATE_FILE`].
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Update {
    pub checked: Option<String>,
    pub newest: Option<String>,
    pub notified: Option<String>,
}

impl Update {
    /// The file as saved; missing, unreadable or corrupt is the empty state.
    pub fn load(dir: &VigiaDir) -> Self {
        std::fs::read_to_string(dir.path(UPDATE_FILE))
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default()
    }

    pub fn save(&self, dir: &VigiaDir) -> Result<(), String> {
        let text = serde_json::to_string(self).map_err(|e| e.to_string())? + "\n";
        gvsd_setup::write_atomic(&dir.path(UPDATE_FILE), text.as_bytes(), false)
            .map_err(|e| e.to_string())
    }
}

/// The new version waiting, if the last check found one (for the app).
pub fn read_update(dir: &VigiaDir) -> Option<Version> {
    Update::load(dir).newest.as_deref().and_then(Version::parse)
}

/// The tags of the public repo.
pub trait TagSource {
    /// The output of `git ls-remote --tags`, or why it failed.
    fn ls_remote(&self) -> Result<String, String>;
}

/// The real one: runs `git ls-remote --tags` on the public repo.
pub struct GitTags;

impl TagSource for GitTags {
    fn ls_remote(&self) -> Result<String, String> {
        let out = Command::new("git")
            .args(["ls-remote", "--tags", update::REPO_URL])
            .env("GIT_TERMINAL_PROMPT", "0")
            .output()
            .map_err(|e| format!("git: {e}"))?;
        if !out.status.success() {
            let err = String::from_utf8_lossy(&out.stderr);
            let last = err
                .lines()
                .rev()
                .find(|l| !l.trim().is_empty())
                .unwrap_or("");
            return Err(format!(
                "git ls-remote ended with {} ({})",
                out.status,
                last.trim()
            ));
        }
        Ok(String::from_utf8_lossy(&out.stdout).into_owned())
    }
}

/// Seconds since the epoch of a [`utc_stamp`] (`None` when it is not one).
fn stamp_secs(stamp: &str) -> Option<u64> {
    let b = stamp.as_bytes();
    if b.len() != 20
        || b[4] != b'-'
        || b[7] != b'-'
        || b[10] != b'T'
        || b[13] != b':'
        || b[16] != b':'
        || b[19] != b'Z'
    {
        return None;
    }
    let n = |r: std::ops::Range<usize>| stamp.get(r)?.parse::<i64>().ok();
    let (y, m, d) = (n(0..4)?, n(5..7)?, n(8..10)?);
    let (h, mi, s) = (n(11..13)?, n(14..16)?, n(17..19)?);
    if !(1..=12).contains(&m) || !(1..=31).contains(&d) || h > 23 || mi > 59 || s > 60 {
        return None;
    }
    // Civil date to days (H. Hinnant), the inverse of `utc_stamp`.
    let y = y - i64::from(m <= 2);
    let era = y.div_euclid(400);
    let yoe = y.rem_euclid(400);
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146_097 + doe - 719_468;
    u64::try_from(days * 86_400 + h * 3600 + mi * 60 + s).ok()
}

/// The check of the Vigía's loop: does nothing within [`INTERVAL`] of the last good check; otherwise asks `tags`,
/// saves `checked` and `newest`, and notifies a version above `notified` (saving `notified` only if it was shown).
/// Without network (or any error) nothing is saved, so the next round tries again; errors go to `log`.
pub fn check(
    dir: &VigiaDir,
    tags: &dyn TagSource,
    notifier: &dyn Notifier,
    installed: &str,
    now: SystemTime,
    log: &mut dyn FnMut(&str),
) {
    let mut state = Update::load(dir);
    let now_secs = now.duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    if let Some(last) = state.checked.as_deref().and_then(stamp_secs)
        && now_secs < last + INTERVAL.as_secs()
        && last <= now_secs
    {
        return;
    }
    let output = match tags.ls_remote() {
        Ok(output) => output,
        Err(error) => {
            log(&strings::update_check_failed(&error));
            return;
        }
    };
    let newest = newest_after(installed, &parse_stable_tags(&output));
    state.checked = Some(utc_stamp(now));
    state.newest = newest.map(|v| v.to_string());
    if let Some(version) = newest
        && state.notified.as_deref().and_then(Version::parse) < Some(version)
    {
        let notification = Notification {
            title: strings::update_title(&version.to_string()),
            body: strings::UPDATE_BODY.to_string(),
        };
        match notifier.notify(&notification) {
            Ok(()) => state.notified = Some(version.to_string()),
            Err(error) => log(&strings::vigia_notify_failed(&error)),
        }
    }
    if let Err(error) = state.save(dir) {
        log(&strings::vigia_save_failed(&error));
    }
}

#[cfg(test)]
mod tests {
    use std::cell::{Cell, RefCell};
    use std::fs;

    use super::*;

    struct Tags {
        output: Result<String, String>,
        calls: Cell<usize>,
    }

    fn tags(output: Result<&str, &str>) -> Tags {
        Tags {
            output: output.map(String::from).map_err(String::from),
            calls: Cell::new(0),
        }
    }

    impl TagSource for Tags {
        fn ls_remote(&self) -> Result<String, String> {
            self.calls.set(self.calls.get() + 1);
            self.output.clone()
        }
    }

    #[derive(Default)]
    struct Shown {
        fail: bool,
        shown: RefCell<Vec<Notification>>,
    }

    impl Notifier for Shown {
        fn notify(&self, notification: &Notification) -> Result<(), String> {
            self.shown.borrow_mut().push(notification.clone());
            if self.fail {
                Err("no daemon".into())
            } else {
                Ok(())
            }
        }
    }

    fn dir(name: &str) -> VigiaDir {
        let path = std::env::temp_dir().join(format!("gvsd-update-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir_all(&path).expect("folder");
        VigiaDir::new(path)
    }

    const OUT: &str = "aaa\trefs/tags/v0.2.0\nbbb\trefs/tags/v0.4.0\nccc\trefs/tags/v0.5.0b1\n";
    const T0: u64 = 1_796_994_309;
    fn at(secs: u64) -> SystemTime {
        UNIX_EPOCH + Duration::from_secs(secs)
    }

    fn run(d: &VigiaDir, t: &Tags, n: &Shown, now: SystemTime, log: &mut Vec<String>) {
        check(d, t, n, "0.2.0", now, &mut |l| log.push(l.to_string()));
    }

    #[test]
    fn once_a_day_and_notified_once_per_version() {
        let d = dir("daily");
        let (t, n, mut log) = (tags(Ok(OUT)), Shown::default(), Vec::new());
        run(&d, &t, &n, at(T0), &mut log);
        assert_eq!(read_update(&d), Some(Version(0, 4, 0)));
        assert_eq!(n.shown.borrow().len(), 1);
        assert_eq!(n.shown.borrow()[0].title, "Versión 0.4.0 disponible");
        run(&d, &t, &n, at(T0 + 3600), &mut log);
        assert_eq!(t.calls.get(), 1);
        run(&d, &t, &n, at(T0 + 86_400), &mut log);
        assert_eq!(t.calls.get(), 2);
        assert_eq!(n.shown.borrow().len(), 1);
        let saved = Update::load(&d);
        assert_eq!(saved.notified.as_deref(), Some("0.4.0"));
        assert_eq!(
            saved.checked.as_deref(),
            Some(utc_stamp(at(T0 + 86_400)).as_str())
        );
        // A higher one is notified again.
        let t = tags(Ok("a\trefs/tags/v0.4.1\n"));
        run(&d, &t, &n, at(T0 + 3 * 86_400), &mut log);
        assert_eq!(n.shown.borrow().len(), 2);
        assert!(log.is_empty(), "{log:?}");
        let _ = fs::remove_dir_all(d.path(""));
    }

    #[test]
    fn nothing_higher_does_not_notify() {
        let d = dir("none");
        let (t, n, mut log) = (
            tags(Ok("a\trefs/tags/v0.2.0\n")),
            Shown::default(),
            Vec::new(),
        );
        run(&d, &t, &n, at(T0), &mut log);
        assert!(n.shown.borrow().is_empty());
        assert_eq!(read_update(&d), None);
        assert!(Update::load(&d).checked.is_some());
        let _ = fs::remove_dir_all(d.path(""));
    }

    #[test]
    fn a_network_error_marks_nothing_and_a_failed_notification_is_retried() {
        let d = dir("error");
        let (n, mut log) = (Shown::default(), Vec::new());
        run(&d, &tags(Err("sin red")), &n, at(T0), &mut log);
        assert_eq!(log, ["No se pudo comprobar si hay versión nueva: sin red"]);
        assert!(!d.path(UPDATE_FILE).exists());
        let failing = Shown {
            fail: true,
            ..Shown::default()
        };
        run(&d, &tags(Ok(OUT)), &failing, at(T0), &mut log);
        let saved = Update::load(&d);
        assert_eq!(
            (saved.newest.as_deref(), saved.notified),
            (Some("0.4.0"), None)
        );
        // Within the day, but the new version is still to be notified only after the next check.
        run(&d, &tags(Ok(OUT)), &n, at(T0 + 86_400), &mut log);
        assert_eq!(Update::load(&d).notified.as_deref(), Some("0.4.0"));
        let _ = fs::remove_dir_all(d.path(""));
    }

    #[test]
    fn a_corrupt_file_is_tolerated() {
        let d = dir("corrupt");
        fs::write(d.path(UPDATE_FILE), "{not json").expect("write");
        assert_eq!(read_update(&d), None);
        let (t, n, mut log) = (tags(Ok(OUT)), Shown::default(), Vec::new());
        run(&d, &t, &n, at(T0), &mut log);
        assert_eq!(read_update(&d), Some(Version(0, 4, 0)));
        fs::write(d.path(UPDATE_FILE), r#"{"checked": "x", "newest": "no"}"#).expect("write");
        assert_eq!(read_update(&d), None);
        assert_eq!(stamp_secs(&utc_stamp(at(T0))), Some(T0));
        assert_eq!(stamp_secs("x"), None);
        let _ = fs::remove_dir_all(d.path(""));
    }
}
