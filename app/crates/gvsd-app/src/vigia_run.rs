//! The `gvsd-app --vigia` mode: the loop without a window that watches the Buzón of every Repo (v0.3, decisions 1,
//! 3 and 4; ADR 0005). It only reads: `repo list` and `inbox`, never `--ack` nor any write.
//!
//! Everything it keeps lives in the folder of the app (`dirs::config_dir()/gvsd-app/`, next to `state.json`):
//! - `vigia.json`, its settings (`{"enabled": bool, "minutes": n}`), written by Ajustes; see [`minutes`].
//! - `vigia-notified.json`, what was already notified ([`Notified`]), written atomically after each round.
//! - `vigia.log`, its log: errors, Notificaciones, start and stop; rewritten atomically, its last [`LOG_LINES`].
//! - `vigia.lock` and `vigia.owner`, the single-instance lock (see [`acquire`]).
use std::cell::RefCell;
use std::fs::{self, File, OpenOptions, TryLockError};
use std::io;
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use gvsd_client::contract::Inbox;
use gvsd_client::{CallError, Gvsd, Launcher};

use crate::strings;
use crate::update_check::{self, TagSource};
use crate::vigia::{Notification, Notified, round};

/// The argument that starts the Vigía instead of the window.
pub const ARGUMENT: &str = "--vigia";
/// The settings of the Vigía.
pub const SETTINGS_FILE: &str = "vigia.json";
/// What was already notified.
pub const NOTIFIED_FILE: &str = "vigia-notified.json";
/// The log.
pub const LOG_FILE: &str = "vigia.log";
/// The file the running Vigía holds locked.
pub const LOCK_FILE: &str = "vigia.lock";
/// The token of the Vigía that should be running: the newest one started.
pub const OWNER_FILE: &str = "vigia.owner";
/// The frequency by default, in minutes.
pub const DEFAULT_MINUTES: u32 = 5;
/// The lowest and highest frequency, in minutes.
pub const MIN_MINUTES: u32 = 1;
pub const MAX_MINUTES: u32 = 60;
/// How many lines the log keeps.
pub const LOG_LINES: usize = 1000;
/// How often a waiting Vigía looks at its settings and at whether it was replaced.
pub const TICK: Duration = Duration::from_secs(2);

/// The folder of the app, where the Vigía keeps its files; the tests give one of their own.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct VigiaDir {
    dir: PathBuf,
}

impl VigiaDir {
    pub fn new(dir: impl Into<PathBuf>) -> Self {
        Self { dir: dir.into() }
    }

    /// The folder of the person's configuration (the one of `state.json`), if the system has one.
    pub fn default_location() -> Option<Self> {
        dirs::config_dir().map(|dir| Self::new(dir.join("gvsd-app")))
    }

    pub fn path(&self, name: &str) -> PathBuf {
        self.dir.join(name)
    }

    /// The frequency of the settings file, in minutes; `None` is off (see [`minutes`]).
    pub fn minutes(&self) -> Option<u32> {
        minutes(fs::read_to_string(self.path(SETTINGS_FILE)).ok().as_deref())
    }

    /// The settings as saved (the defaults without a file).
    pub fn load_settings(&self) -> Settings {
        Settings::from_text(fs::read_to_string(self.path(SETTINGS_FILE)).ok().as_deref())
    }

    /// Saves the settings atomically; the Vigía running reads them again by itself every [`TICK`].
    pub fn save_settings(&self, settings: Settings) -> Result<(), String> {
        gvsd_setup::write_atomic(
            &self.path(SETTINGS_FILE),
            settings.to_json().as_bytes(),
            false,
        )
        .map_err(|error| error.to_string())
    }

    /// What was notified; a missing or unreadable file is the empty state.
    pub fn load_notified(&self) -> Notified {
        fs::read_to_string(self.path(NOTIFIED_FILE))
            .map(|text| Notified::from_json(&text))
            .unwrap_or_default()
    }

    pub fn save_notified(&self, notified: &Notified) -> Result<(), String> {
        let text = notified.to_json() + "\n";
        gvsd_setup::write_atomic(&self.path(NOTIFIED_FILE), text.as_bytes(), false)
            .map_err(|error| error.to_string())
    }

    /// Adds a line with the time to the log, keeping its last [`LOG_LINES`]. A log that cannot be written goes to
    /// stderr: nothing else stops for it.
    pub fn log(&self, text: &str) {
        let path = self.path(LOG_FILE);
        let old = fs::read_to_string(&path).unwrap_or_default();
        let content = with_line(&old, &format!("{} {text}", utc_stamp(SystemTime::now())));
        if let Err(error) = gvsd_setup::write_atomic(&path, content.as_bytes(), false) {
            eprintln!("gvsd-app --vigia: {text} (log: {error})");
        }
    }
}

/// `old` with `line` at the end, without its first lines past [`LOG_LINES`].
pub fn with_line(old: &str, line: &str) -> String {
    let lines: Vec<&str> = old.lines().chain([line]).collect();
    let start = lines.len().saturating_sub(LOG_LINES);
    lines[start..].join("\n") + "\n"
}

/// The frequency of the content of the settings file, in minutes, or `None` when the Vigía is off.
///
/// Off: `"enabled": false` or `"minutes": 0`. Otherwise `minutes` from [`MIN_MINUTES`] to [`MAX_MINUTES`] (more is
/// [`MAX_MINUTES`]); no file, no `minutes` or anything unreadable is [`DEFAULT_MINUTES`]: on by default (decision 2).
pub fn minutes(text: Option<&str>) -> Option<u32> {
    let Some(settings) = text.and_then(|text| serde_json::from_str::<serde_json::Value>(text).ok())
    else {
        return Some(DEFAULT_MINUTES);
    };
    if settings.get("enabled") == Some(&serde_json::Value::Bool(false)) {
        return None;
    }
    match settings.get("minutes").and_then(serde_json::Value::as_u64) {
        Some(0) => None,
        Some(n) => Some(
            u32::try_from(n)
                .unwrap_or(MAX_MINUTES)
                .clamp(MIN_MINUTES, MAX_MINUTES),
        ),
        None => Some(DEFAULT_MINUTES),
    }
}

/// The settings of the Vigía as Ajustes shows and saves them.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Settings {
    pub enabled: bool,
    pub minutes: u32,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            enabled: true,
            minutes: DEFAULT_MINUTES,
        }
    }
}

impl Settings {
    /// The settings of the content of the file: the same reading as [`minutes`], keeping the frequency while off.
    pub fn from_text(text: Option<&str>) -> Self {
        let stored = text
            .and_then(|text| serde_json::from_str::<serde_json::Value>(text).ok())
            .and_then(|value| value.get("minutes").and_then(serde_json::Value::as_u64))
            .filter(|n| *n > 0)
            .map(|n| clamp_minutes(i64::try_from(n).unwrap_or(i64::MAX)));
        Self {
            enabled: minutes(text).is_some(),
            minutes: stored.unwrap_or(DEFAULT_MINUTES),
        }
    }

    pub fn to_json(self) -> String {
        format!(
            "{{\"enabled\": {}, \"minutes\": {}}}\n",
            self.enabled,
            clamp_minutes(i64::from(self.minutes))
        )
    }
}

/// `value` as a frequency: from [`MIN_MINUTES`] to [`MAX_MINUTES`].
pub fn clamp_minutes(value: i64) -> u32 {
    u32::try_from(value.clamp(i64::from(MIN_MINUTES), i64::from(MAX_MINUTES)))
        .unwrap_or(DEFAULT_MINUTES)
}

/// `at` as UTC, `YYYY-MM-DDThh:mm:ssZ`.
pub fn utc_stamp(at: SystemTime) -> String {
    let secs = at
        .duration_since(UNIX_EPOCH)
        .map_or(0, |since| since.as_secs());
    let days = i64::try_from(secs / 86_400).unwrap_or(0);
    let rest = secs % 86_400;
    // Days to a civil date (H. Hinnant, «chrono-Compatible Low-Level Date Algorithms»).
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        rest / 3600,
        rest % 3600 / 60,
        rest % 60
    )
}

/// The calls of a round, with what failed for the log. There is nothing to write or acknowledge with.
pub trait Source {
    /// The Repos of the data repo, `owner/name`.
    fn repos(&self) -> Result<Vec<String>, String>;
    /// The Buzón of `repo`, refreshed: without the network, `--no-refresh` would leave out the Peticiones whose
    /// Espera a git tag already meets (`gvsd/versions.py`), so every Buzón asks the remote (a fetch that brings
    /// nothing when it did not change).
    fn inbox(&self, repo: &str) -> Result<Inbox, String>;
}

/// The same calls as the client answers them, with why they failed.
pub trait Calls {
    fn repos(&self) -> Result<Vec<String>, CallError>;
    fn inbox(&self, repo: &str) -> Result<Inbox, CallError>;
}

impl Calls for Launcher {
    fn repos(&self) -> Result<Vec<String>, CallError> {
        Gvsd::repo_list(self).map(|repos| repos.repos.into_iter().map(|repo| repo.repo).collect())
    }

    fn inbox(&self, repo: &str) -> Result<Inbox, CallError> {
        Gvsd::inbox(self, repo)
    }
}

/// The [`Source`] of the Vigía: its client, picked again when a call cannot even start (not on an error of
/// `gvsd`). The window of another version removes the copy of the CLI this one runs from, and a Python can go away:
/// the call is then repeated once with the new pick.
pub struct Relaunching<C> {
    client: RefCell<C>,
    pick: Box<dyn Fn() -> C>,
}

impl<C: Calls> Relaunching<C> {
    /// Picks the first client.
    pub fn new(pick: impl Fn() -> C + 'static) -> Self {
        Self {
            client: RefCell::new(pick()),
            pick: Box::new(pick),
        }
    }

    fn call<T>(&self, call: impl Fn(&C) -> Result<T, CallError>) -> Result<T, String> {
        let first = call(&self.client.borrow());
        let result = match first {
            Err(CallError::NotStarted { .. }) => {
                let fresh = (self.pick)();
                let again = call(&fresh);
                *self.client.borrow_mut() = fresh;
                again
            }
            other => other,
        };
        result.map_err(|error| describe(&error))
    }
}

impl<C: Calls> Source for Relaunching<C> {
    fn repos(&self) -> Result<Vec<String>, String> {
        self.call(Calls::repos)
    }

    fn inbox(&self, repo: &str) -> Result<Inbox, String> {
        self.call(|client| client.inbox(repo))
    }
}

/// A failed call for the log: what failed and the last line of its stderr, if any.
fn describe(error: &CallError) -> String {
    match error
        .stderr()
        .and_then(|stderr| stderr.lines().rev().find(|line| !line.trim().is_empty()))
    {
        Some(line) => format!("{error} ({})", line.trim()),
        None => error.to_string(),
    }
}

/// Shows a Notificación.
pub trait Notifier {
    fn notify(&self, notification: &Notification) -> Result<(), String>;
}

/// Until the Notificaciones of the system: writes them to the log.
pub struct LogNotifier<'a>(pub &'a VigiaDir);

impl Notifier for LogNotifier<'_> {
    fn notify(&self, notification: &Notification) -> Result<(), String> {
        self.0.log(&strings::vigia_notified(
            &notification.title,
            &notification.body,
        ));
        Ok(())
    }
}

/// The Notificación of the system (`notify-rust`: zbus on Linux, the native ones on Windows and macOS). No click
/// action: it opens the app only where the system lets it. What depends on the machine is not tested.
pub struct SystemNotifier;

impl Notifier for SystemNotifier {
    fn notify(&self, notification: &Notification) -> Result<(), String> {
        notify_rust::Notification::new()
            .appname(strings::APP_NAME)
            .summary(&notification.title)
            .body(&notification.body)
            .show()
            .map(|_| ())
            .map_err(|error| error.to_string())
    }
}

/// Shows through `inner` and, when it worked, writes what was shown to the log; an error is returned as it is.
pub struct Logged<'a, N: Notifier>(pub &'a VigiaDir, pub N);

impl<N: Notifier> Notifier for Logged<'_, N> {
    fn notify(&self, notification: &Notification) -> Result<(), String> {
        self.1.notify(notification)?;
        LogNotifier(self.0).notify(notification)
    }
}

/// One round: `repo list`, the Buzón of every Repo (refreshed, see [`Source::inbox`]), one Notificación for what is
/// new; the state to keep. A Repo with an error brings nothing (it is tried again in the next round); a failed
/// `repo list` or Notificación keeps `before`, so nothing is lost. Errors go to `log`.
pub fn one_round(
    source: &dyn Source,
    notifier: &dyn Notifier,
    before: &Notified,
    log: &mut dyn FnMut(&str),
) -> Notified {
    let repos = match source.repos() {
        Ok(repos) => repos,
        Err(error) => {
            log(&strings::vigia_repos_failed(&error));
            return before.clone();
        }
    };
    let inboxes: Vec<(String, Result<Inbox, String>)> = repos
        .into_iter()
        .map(|repo| {
            let inbox = source.inbox(&repo);
            if let Err(error) = &inbox {
                log(&strings::vigia_inbox_failed(&repo, error));
            }
            (repo, inbox)
        })
        .collect();
    let round = round(&inboxes, before);
    if let Some(notification) = &round.notification
        && let Err(error) = notifier.notify(notification)
    {
        log(&strings::vigia_notify_failed(&error));
        return before.clone();
    }
    round.notified
}

/// The token of this process for [`OWNER_FILE`]: its pid and the time it started (a pid alone can be reused).
pub fn token() -> String {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |since| since.as_nanos());
    format!("{} {nanos}", std::process::id())
}

/// The single-instance lock, held while it lives: the system releases it when the process ends, however it ends.
#[derive(Debug)]
pub struct Lock {
    _file: File,
    owner: PathBuf,
    token: String,
}

impl Lock {
    /// Whether a newer Vigía has asked for the place: [`OWNER_FILE`] names another token. An unreadable file says
    /// nothing (it may be being replaced).
    pub fn replaced(&self) -> bool {
        replaced(&self.owner, &self.token)
    }
}

fn replaced(owner: &Path, token: &str) -> bool {
    fs::read_to_string(owner).is_ok_and(|text| text.trim() != token)
}

/// Takes the place of the Vigía: a new one replaces the old one (decisions «Por defecto»).
///
/// It opens [`LOCK_FILE`], writes its `token` to [`OWNER_FILE`] and waits for the lock (`File::try_lock`: `flock` on
/// Unix, `LockFileEx` on Windows); the old Vigía sees that the owner is another one within a [`TICK`] of its wait and
/// ends, releasing it. A dead Vigía holds nothing: the system releases its lock. `None` when an even newer Vigía
/// takes the owner file before this one gets the lock: that one runs and this one ends. An error leaves the owner
/// as it was, so the running Vigía goes on: the lock file is opened before the owner is written, and a lock that
/// fails gives the owner back ([`give_back`]).
pub fn acquire(
    dir: &VigiaDir,
    token: &str,
    sleep: &mut dyn FnMut(Duration),
) -> io::Result<Option<Lock>> {
    acquire_with(dir, token, sleep, &mut File::try_lock)
}

fn acquire_with(
    dir: &VigiaDir,
    token: &str,
    sleep: &mut dyn FnMut(Duration),
    try_lock: &mut dyn FnMut(&File) -> Result<(), TryLockError>,
) -> io::Result<Option<Lock>> {
    fs::create_dir_all(&dir.dir)?;
    let file = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(dir.path(LOCK_FILE))?;
    let owner = dir.path(OWNER_FILE);
    let previous = fs::read_to_string(&owner).ok();
    gvsd_setup::write_atomic(&owner, format!("{token}\n").as_bytes(), false)
        .map_err(|error| io::Error::other(error.to_string()))?;
    loop {
        match try_lock(&file) {
            Ok(()) => break,
            Err(TryLockError::WouldBlock) => {}
            Err(TryLockError::Error(error)) => {
                give_back(&owner, token, previous.as_deref());
                return Err(error);
            }
        }
        if replaced(&owner, token) {
            return Ok(None);
        }
        sleep(TICK);
    }
    if replaced(&owner, token) {
        return Ok(None);
    }
    Ok(Some(Lock {
        _file: file,
        owner,
        token: token.to_string(),
    }))
}

/// Undoes the announcement of a Vigía that could not take the lock: if [`OWNER_FILE`] still names `token`, it names
/// the one before again (or goes, if there was none). At best effort: this Vigía is ending with an error anyway.
fn give_back(owner: &Path, token: &str, previous: Option<&str>) {
    if !fs::read_to_string(owner).is_ok_and(|text| text.trim() == token) {
        return;
    }
    match previous {
        Some(text) => {
            let _ = gvsd_setup::write_atomic(owner, text.as_bytes(), false);
        }
        None => {
            let _ = fs::remove_file(owner);
        }
    }
}

/// Why the loop ended.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Stop {
    /// Turned off in the settings.
    Off,
    /// A newer Vigía took the place.
    Replaced,
}

/// The loop: a round, then a wait of the frequency of the settings, read again every [`TICK`] (a change applies at
/// once; off ends it), as is whether a newer Vigía took the place. `sleep` waits; the tests give one of their own.
pub fn run(
    dir: &VigiaDir,
    lock: &Lock,
    source: &dyn Source,
    notifier: &dyn Notifier,
    tags: &dyn TagSource,
    sleep: &mut dyn FnMut(Duration),
) -> Stop {
    let mut notified = dir.load_notified();
    loop {
        if lock.replaced() {
            return Stop::Replaced;
        }
        if dir.minutes().is_none() {
            return Stop::Off;
        }
        let after = one_round(source, notifier, &notified, &mut |text| dir.log(text));
        if after != notified {
            match dir.save_notified(&after) {
                Ok(()) => notified = after,
                // Kept in memory: the next round does not notify it again, and tries to save it again.
                Err(error) => {
                    dir.log(&strings::vigia_save_failed(&error));
                    notified = after;
                }
            }
        }
        update_check::check(
            dir,
            tags,
            notifier,
            env!("CARGO_PKG_VERSION"),
            SystemTime::now(),
            &mut |text| dir.log(text),
        );
        let mut waited = Duration::ZERO;
        loop {
            let Some(minutes) = dir.minutes() else {
                return Stop::Off;
            };
            if waited >= Duration::from_secs(u64::from(minutes) * 60) {
                break;
            }
            sleep(TICK);
            waited += TICK;
            if lock.replaced() {
                return Stop::Replaced;
            }
        }
    }
}

/// `gvsd-app --vigia`: takes the place, picks the `gvsd` of the app and runs the loop until it is turned off or
/// replaced.
pub fn main() -> ExitCode {
    let Some(dir) = VigiaDir::default_location() else {
        eprintln!("gvsd-app --vigia: {}", strings::VIGIA_NO_FOLDER);
        return ExitCode::FAILURE;
    };
    if dir.minutes().is_none() {
        dir.log(strings::VIGIA_OFF);
        return ExitCode::SUCCESS;
    }
    let mut sleep = |duration| std::thread::sleep(duration);
    let lock = match acquire(&dir, &token(), &mut sleep) {
        Ok(Some(lock)) => lock,
        Ok(None) => {
            dir.log(strings::VIGIA_REPLACED);
            return ExitCode::SUCCESS;
        }
        Err(error) => {
            dir.log(&strings::vigia_lock_failed(&error.to_string()));
            return ExitCode::FAILURE;
        }
    };
    // The same `gvsd` as the window (GVSD_BIN, the copy of the CLI of this version with its Python, or the PATH),
    // without copying the CLI or writing launchers: that is for the window.
    let source = Relaunching::new(|| crate::setup::client(&crate::setup::System.choice()));
    dir.log(&strings::vigia_started(
        std::process::id(),
        dir.minutes().unwrap_or(DEFAULT_MINUTES),
    ));
    let stop = run(
        &dir,
        &lock,
        &source,
        &Logged(&dir, SystemNotifier),
        &update_check::GitTags,
        &mut sleep,
    );
    dir.log(match stop {
        Stop::Off => strings::VIGIA_OFF,
        Stop::Replaced => strings::VIGIA_REPLACED,
    });
    ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use std::cell::Cell;
    use std::collections::BTreeMap;
    use std::rc::Rc;

    use gvsd_client::contract::{Channel, InboxItem, PendingAction, Role, Status};

    use super::*;

    /// A folder of its own for a test, removed at the end.
    struct TempDir(VigiaDir);

    impl TempDir {
        fn new(name: &str) -> Self {
            let dir = std::env::temp_dir().join(format!(
                "gvsd-vigia-{name}-{}-{}",
                std::process::id(),
                token().replace(' ', "-")
            ));
            fs::create_dir_all(&dir).expect("the folder");
            Self(VigiaDir::new(dir))
        }
    }

    impl Drop for TempDir {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0.dir);
        }
    }

    fn item(id: &str, updated: &str) -> InboxItem {
        InboxItem {
            id: id.to_string(),
            short: id.to_string(),
            channel: Channel::Request,
            request_type: None,
            status: Status::Open,
            role: Role::Destination,
            action: PendingAction::Decide,
            from: format!("origen-{id}"),
            to: "yo".to_string(),
            title: format!("titulo {id}"),
            created: "2026-01-01".to_string(),
            updated: updated.to_string(),
            replies: 0,
            last_by: None,
        }
    }

    fn inbox(repo: &str, items: Vec<InboxItem>) -> Inbox {
        Inbox {
            kind: "gvsd.inbox/1".to_string(),
            repo: repo.to_string(),
            at: "2026-01-01".to_string(),
            items,
            stale: false,
            synced: None,
            ack: None,
        }
    }

    /// A fake `gvsd` that records every call; it can only list and read.
    #[derive(Default)]
    struct FakeSource {
        repos: Option<Vec<String>>,
        inboxes: BTreeMap<String, Result<Inbox, String>>,
        calls: RefCell<Vec<String>>,
    }

    impl Source for FakeSource {
        fn repos(&self) -> Result<Vec<String>, String> {
            self.calls.borrow_mut().push("repo list".into());
            self.repos.clone().ok_or_else(|| "sin red".to_string())
        }
        fn inbox(&self, repo: &str) -> Result<Inbox, String> {
            self.calls.borrow_mut().push(format!("inbox {repo}"));
            self.inboxes
                .get(repo)
                .cloned()
                .unwrap_or_else(|| Err("unknown".into()))
        }
    }

    #[derive(Default)]
    struct FakeNotifier {
        fail: bool,
        shown: RefCell<Vec<Notification>>,
    }

    impl Notifier for &FakeNotifier {
        fn notify(&self, notification: &Notification) -> Result<(), String> {
            (**self).notify(notification)
        }
    }

    impl Notifier for FakeNotifier {
        fn notify(&self, notification: &Notification) -> Result<(), String> {
            self.shown.borrow_mut().push(notification.clone());
            if self.fail {
                Err("no notification daemon".into())
            } else {
                Ok(())
            }
        }
    }

    /// A repo without tags: the check of the version finds nothing and stays out of the way.
    struct NoTags;

    impl TagSource for NoTags {
        fn ls_remote(&self) -> Result<String, String> {
            Ok(String::new())
        }
    }

    fn note() -> Notification {
        Notification {
            title: "T".into(),
            body: "B".into(),
        }
    }

    #[test]
    fn logged_writes_what_was_shown() {
        let tmp = TempDir::new("logged-ok");
        let fake = FakeNotifier::default();
        Logged(&tmp.0, &fake).notify(&note()).expect("shown");
        assert_eq!(fake.shown.borrow().len(), 1);
        let log = fs::read_to_string(tmp.0.dir.join(LOG_FILE)).expect("log");
        assert!(log.contains(&strings::vigia_notified("T", "B")), "{log}");
    }

    #[test]
    fn logged_returns_the_error_and_writes_nothing() {
        let tmp = TempDir::new("logged-err");
        let fake = FakeNotifier {
            fail: true,
            ..FakeNotifier::default()
        };
        let error = Logged(&tmp.0, &fake).notify(&note()).expect_err("fails");
        assert_eq!(error, "no notification daemon");
        assert!(!tmp.0.dir.join(LOG_FILE).exists());
    }

    fn two_repos() -> FakeSource {
        FakeSource {
            repos: Some(vec!["acme/a".into(), "acme/b".into()]),
            inboxes: BTreeMap::from([
                ("acme/a".to_string(), Err("sin red".to_string())),
                (
                    "acme/b".to_string(),
                    Ok(inbox("acme/b", vec![item("M1", "t1")])),
                ),
            ]),
            ..FakeSource::default()
        }
    }

    #[test]
    fn a_round_refreshes_every_inbox_and_skips_a_repo_without_network() {
        let source = two_repos();
        let notifier = FakeNotifier::default();
        let mut log = Vec::new();
        let after = one_round(&source, &notifier, &Notified::default(), &mut |line| {
            log.push(line.to_string())
        });
        assert_eq!(
            *source.calls.borrow(),
            ["repo list", "inbox acme/a", "inbox acme/b"]
        );
        assert_eq!(log, ["No se pudo leer el Buzón de acme/a: sin red"]);
        let shown = notifier.shown.borrow();
        assert_eq!(shown.len(), 1);
        assert_eq!(shown[0].body, "origen-M1: titulo M1");
        assert_eq!(after.0.keys().collect::<Vec<_>>(), ["acme/b"]);
    }

    #[test]
    fn a_round_with_what_was_notified_is_silent() {
        let source = two_repos();
        let notifier = FakeNotifier::default();
        let first = one_round(&source, &notifier, &Notified::default(), &mut |_| {});
        let second = one_round(&source, &notifier, &first, &mut |_| {});
        assert_eq!(notifier.shown.borrow().len(), 1);
        assert_eq!(second, first);
        // Only reads, never `--ack` nor a write: the source has nothing else to call.
        assert!(
            source
                .calls
                .borrow()
                .iter()
                .all(|call| call == "repo list" || call.starts_with("inbox "))
        );
    }

    #[test]
    fn a_failed_repo_list_or_notification_keeps_the_state() {
        let before = one_round(
            &two_repos(),
            &FakeNotifier::default(),
            &Notified::default(),
            &mut |_| {},
        );
        let offline = FakeSource::default();
        let mut log = Vec::new();
        let after = one_round(&offline, &FakeNotifier::default(), &before, &mut |line| {
            log.push(line.to_string())
        });
        assert_eq!(after, before);
        assert_eq!(*offline.calls.borrow(), ["repo list"]);
        assert_eq!(log, ["No se pudo leer la lista de Repos: sin red"]);

        let failing = FakeNotifier {
            fail: true,
            ..FakeNotifier::default()
        };
        let mut log = Vec::new();
        let kept = one_round(&two_repos(), &failing, &Notified::default(), &mut |line| {
            log.push(line.to_string())
        });
        assert_eq!(kept, Notified::default());
        assert_eq!(
            log.last().map(String::as_str),
            Some("No se pudo enseñar la Notificación: no notification daemon")
        );
    }

    /// A client that answers `repo list` with its name, or cannot start, or fails as `gvsd`.
    struct FakeCalls {
        name: &'static str,
        fails: Option<CallError>,
    }

    impl Calls for FakeCalls {
        fn repos(&self) -> Result<Vec<String>, CallError> {
            match &self.fails {
                Some(error) => Err(error.clone()),
                None => Ok(vec![self.name.to_string()]),
            }
        }
        fn inbox(&self, repo: &str) -> Result<Inbox, CallError> {
            self.repos().map(|_| inbox(repo, Vec::new()))
        }
    }

    fn not_started() -> CallError {
        CallError::NotStarted {
            program: "/h/cli/0.2.0/python".into(),
            error: "No such file or directory".into(),
        }
    }

    /// A [`Relaunching`] whose picks give `clients` in order (the last one from then on), and how many it made.
    fn relaunching(clients: Vec<FakeCalls>) -> (Relaunching<FakeCalls>, Rc<Cell<usize>>) {
        let picks = Rc::new(Cell::new(0));
        let counted = Rc::clone(&picks);
        let clients = RefCell::new(clients);
        let source = Relaunching::new(move || {
            counted.set(counted.get() + 1);
            let mut clients = clients.borrow_mut();
            if clients.len() > 1 {
                clients.remove(0)
            } else {
                FakeCalls {
                    name: clients[0].name,
                    fails: clients[0].fails.clone(),
                }
            }
        });
        (source, picks)
    }

    #[test]
    fn a_client_that_cannot_start_is_picked_again_and_the_call_repeated() {
        let (source, picks) = relaunching(vec![
            FakeCalls {
                name: "old",
                fails: Some(not_started()),
            },
            FakeCalls {
                name: "new",
                fails: None,
            },
        ]);
        assert_eq!(picks.get(), 1);
        assert_eq!(source.repos(), Ok(vec!["new".to_string()]));
        assert_eq!(picks.get(), 2);
        // The new pick stays.
        assert_eq!(
            source.inbox("acme/a").map(|inbox| inbox.repo),
            Ok("acme/a".into())
        );
        assert_eq!(picks.get(), 2);
    }

    #[test]
    fn an_error_of_gvsd_keeps_the_client() {
        let cli = CallError::ExitCode {
            code: Some(2),
            stderr: "boom\n".into(),
        };
        let (source, picks) = relaunching(vec![FakeCalls {
            name: "only",
            fails: Some(cli),
        }]);
        assert_eq!(
            source.repos(),
            Err("gvsd ended with code 2 (boom)".to_string())
        );
        assert_eq!(picks.get(), 1);
        // One that still cannot start after picking again says so, and is picked again in the next call.
        let (source, picks) = relaunching(vec![FakeCalls {
            name: "gone",
            fails: Some(not_started()),
        }]);
        assert_eq!(
            source.repos(),
            Err("cannot run /h/cli/0.2.0/python: No such file or directory".to_string())
        );
        assert_eq!(picks.get(), 2);
        let _ = source.repos();
        assert_eq!(picks.get(), 3);
    }

    #[test]
    fn the_frequency_is_five_by_default_from_one_to_sixty_and_zero_is_off() {
        assert_eq!(minutes(None), Some(5));
        assert_eq!(minutes(Some("not json")), Some(5));
        assert_eq!(minutes(Some("{}")), Some(5));
        assert_eq!(minutes(Some(r#"{"minutes": "10"}"#)), Some(5));
        assert_eq!(minutes(Some(r#"{"minutes": -3}"#)), Some(5));
        assert_eq!(minutes(Some(r#"{"minutes": 1}"#)), Some(1));
        assert_eq!(minutes(Some(r#"{"minutes": 60}"#)), Some(60));
        assert_eq!(minutes(Some(r#"{"minutes": 61}"#)), Some(60));
        assert_eq!(minutes(Some(r#"{"minutes": 99999999999}"#)), Some(60));
        assert_eq!(minutes(Some(r#"{"minutes": 0}"#)), None);
        assert_eq!(minutes(Some(r#"{"enabled": false, "minutes": 10}"#)), None);
        assert_eq!(
            minutes(Some(r#"{"enabled": true, "minutes": 10}"#)),
            Some(10)
        );
        let temp = TempDir::new("settings");
        assert_eq!(temp.0.minutes(), Some(5));
        fs::write(temp.0.path(SETTINGS_FILE), r#"{"minutes": 15}"#).expect("settings");
        assert_eq!(temp.0.minutes(), Some(15));
    }

    #[test]
    fn a_new_vigia_replaces_the_old_one_through_the_lock() {
        let temp = TempDir::new("lock");
        let old = acquire(&temp.0, "old 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        assert!(!old.replaced());
        // The new one waits; the old one sees it on its next tick and ends, releasing the lock.
        let old = RefCell::new(Some(old));
        let mut ticks = 0;
        let new = acquire(&temp.0, "new 2", &mut |duration| {
            assert_eq!(duration, TICK);
            ticks += 1;
            let held = old.borrow_mut().take().expect("asked once");
            assert!(held.replaced());
            drop(held);
        })
        .expect("io")
        .expect("the lock");
        assert_eq!(ticks, 1);
        assert!(!new.replaced());
        // A third one that is overtaken while it waits gives up without the lock.
        let overtaken = acquire(&temp.0, "third 3", &mut |_| {
            fs::write(temp.0.path(OWNER_FILE), "fourth 4\n").expect("owner");
        })
        .expect("io");
        assert!(overtaken.is_none());
        assert!(new.replaced());
    }

    #[test]
    fn a_vigia_that_cannot_take_the_lock_leaves_the_running_one_in_its_place() {
        let temp = TempDir::new("lock-error");
        let running = acquire(&temp.0, "old 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        let broken = acquire_with(&temp.0, "new 2", &mut |_| panic!("no wait"), &mut |_| {
            Err(TryLockError::Error(io::Error::other("lock broken")))
        })
        .expect_err("the lock fails");
        assert_eq!(broken.to_string(), "lock broken");
        assert!(!running.replaced());
        assert_eq!(
            fs::read_to_string(temp.0.path(OWNER_FILE)).expect("owner"),
            "old 1\n"
        );
        drop(running);

        // Without a Vigía before it, the owner file goes.
        let fresh = TempDir::new("lock-error-fresh");
        acquire_with(&fresh.0, "new 2", &mut |_| {}, &mut |_| {
            Err(TryLockError::Error(io::Error::other("lock broken")))
        })
        .expect_err("the lock fails");
        assert!(!fresh.0.path(OWNER_FILE).exists());

        // A lock file that cannot be opened never touches the owner.
        let unopenable = TempDir::new("lock-error-open");
        fs::write(unopenable.0.path(OWNER_FILE), "old 1\n").expect("owner");
        fs::create_dir(unopenable.0.path(LOCK_FILE)).expect("a folder in its place");
        acquire(&unopenable.0, "new 2", &mut |_| panic!("no wait")).expect_err("cannot open");
        assert_eq!(
            fs::read_to_string(unopenable.0.path(OWNER_FILE)).expect("owner"),
            "old 1\n"
        );
    }

    #[test]
    fn the_loop_saves_what_it_notified_and_stops_when_turned_off_or_replaced() {
        let temp = TempDir::new("loop");
        let dir = &temp.0;
        fs::write(dir.path(SETTINGS_FILE), r#"{"minutes": 1}"#).expect("settings");
        let lock = acquire(dir, "me 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        let source = two_repos();
        let notifier = FakeNotifier::default();
        let mut slept = Duration::ZERO;
        let stop = run(dir, &lock, &source, &notifier, &NoTags, &mut |duration| {
            slept += duration;
            // Two rounds, then off in the middle of the second wait.
            if slept == Duration::from_secs(90) {
                fs::write(dir.path(SETTINGS_FILE), r#"{"enabled": false}"#).expect("off");
            }
        });
        assert_eq!(stop, Stop::Off);
        assert_eq!(slept, Duration::from_secs(90));
        let rounds = source
            .calls
            .borrow()
            .iter()
            .filter(|c| *c == "repo list")
            .count();
        assert_eq!(rounds, 2);
        assert_eq!(notifier.shown.borrow().len(), 1);
        assert_eq!(dir.load_notified().0.keys().collect::<Vec<_>>(), ["acme/b"]);
        let log = fs::read_to_string(dir.path(LOG_FILE)).expect("the log");
        assert_eq!(log.lines().count(), 2);
        assert!(log.lines().all(|line| line.ends_with("acme/a: sin red")));

        fs::write(dir.path(SETTINGS_FILE), r#"{"minutes": 1}"#).expect("on");
        let stop = run(dir, &lock, &source, &notifier, &NoTags, &mut |_| {
            fs::write(dir.path(OWNER_FILE), "newer 2\n").expect("owner");
        });
        assert_eq!(stop, Stop::Replaced);
        assert_eq!(notifier.shown.borrow().len(), 1);
    }

    #[test]
    fn the_log_keeps_its_last_lines_with_the_time() {
        let old: String = (0..LOG_LINES).map(|n| format!("{n}\n")).collect();
        let new = with_line(&old, "last");
        assert_eq!(new.lines().count(), LOG_LINES);
        assert!(new.starts_with("1\n") && new.ends_with("last\n"));
        assert_eq!(with_line("", "one"), "one\n");
        let at = |secs| utc_stamp(UNIX_EPOCH + Duration::from_secs(secs));
        assert_eq!(at(0), "1970-01-01T00:00:00Z");
        assert_eq!(at(951_868_799), "2000-02-29T23:59:59Z");
        assert_eq!(at(1_796_994_309), "2026-12-11T13:05:09Z");
    }

    #[test]
    fn settings_read_clamp_and_write() {
        assert_eq!(Settings::from_text(None), Settings::default());
        let off = Settings::from_text(Some(r#"{"enabled": false, "minutes": 15}"#));
        assert_eq!((off.enabled, off.minutes), (false, 15));
        assert_eq!(Settings::from_text(Some(r#"{"minutes": 900}"#)).minutes, 60);
        assert!(!Settings::from_text(Some(r#"{"minutes": 0}"#)).enabled);
        assert_eq!(clamp_minutes(-3), 1);
        assert_eq!(clamp_minutes(0), 1);
        assert_eq!(clamp_minutes(61), 60);
        let saved = Settings {
            enabled: false,
            minutes: 99,
        };
        assert_eq!(
            Settings::from_text(Some(&saved.to_json())),
            Settings {
                enabled: false,
                minutes: 60
            }
        );
    }

    #[test]
    fn saved_settings_are_what_the_loop_reads() {
        let temp = TempDir::new("save-settings");
        let dir = &temp.0;
        dir.save_settings(Settings {
            enabled: true,
            minutes: 20,
        })
        .unwrap();
        assert_eq!(dir.minutes(), Some(20));
        dir.save_settings(Settings {
            enabled: false,
            minutes: 20,
        })
        .unwrap();
        assert_eq!(dir.minutes(), None);
        assert_eq!(dir.load_settings().minutes, 20);
    }
}
