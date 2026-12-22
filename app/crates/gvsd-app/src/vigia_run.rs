//! The `gvsd-app --vigia` mode: the loop without a window that watches the Buzón of every Repo (v0.3, decisions 1,
//! 3 and 4; ADR 0005). It only reads: one `inbox --all` per round, never `--ack` nor any write.
//!
//! Everything it keeps lives in the folder of the app (`dirs::config_dir()/gvsd-app/`, next to `state.json`):
//! - `vigia.json`, its settings (`{"enabled": bool, "minutes": n}`), written by Ajustes; see [`minutes`].
//! - `vigia-notified.json`, what was already notified ([`Notified`]), written atomically after each round.
//! - `vigia.log`, its log: errors, Notificaciones, start and stop; a line is appended and the file is cut to its
//!   last lines when it grows past [`LOG_CUT_BYTES`] (see [`last_lines`]).
//! - `vigia.lock` and `vigia.owner`, the single-instance lock (see [`acquire`]).
use std::cell::RefCell;
use std::fs::{self, File, OpenOptions, TryLockError};
use std::io;
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use gvsd_client::contract::{Inbox, Inboxes};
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
/// The size of the log from which it is cut (see [`last_lines`]).
pub const LOG_CUT_BYTES: u64 = 256 * 1024;
/// The most the log weighs right after a cut: below [`LOG_CUT_BYTES`], so long lines do not rewrite it every time.
const LOG_KEPT_BYTES: usize = LOG_CUT_BYTES as usize * 3 / 4;
/// How many times a file is written (the `rename` of Windows fails while an antivirus or the indexer has the file)
/// and the pause between tries.
#[cfg(windows)]
const WRITE_TRIES: u32 = 5;
#[cfg(not(windows))]
const WRITE_TRIES: u32 = 1;
const WRITE_PAUSE: Duration = Duration::from_millis(100);
/// How often a waiting Vigía looks at its settings and at whether it was replaced.
pub const TICK: Duration = Duration::from_secs(2);

/// Runs `write` up to `tries` times, with `pause` between them, and gives the last error.
fn retrying<E>(
    tries: u32,
    pause: Duration,
    sleep: &mut dyn FnMut(Duration),
    mut write: impl FnMut() -> Result<(), E>,
) -> Result<(), E> {
    let mut left = tries.max(1);
    loop {
        left -= 1;
        match write() {
            Err(_) if left > 0 => sleep(pause),
            other => return other,
        }
    }
}

/// `gvsd_setup::write_atomic`, tried again a few times on Windows.
fn write_atomic(path: &Path, content: &[u8]) -> Result<(), gvsd_setup::SetupError> {
    retrying(
        WRITE_TRIES,
        WRITE_PAUSE,
        &mut |pause| std::thread::sleep(pause),
        || gvsd_setup::write_atomic(path, content, false),
    )
}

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
        write_atomic(&self.path(SETTINGS_FILE), settings.to_json().as_bytes())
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
        write_atomic(&self.path(NOTIFIED_FILE), text.as_bytes()).map_err(|error| error.to_string())
    }

    /// Appends a line with the time to the log and, past [`LOG_CUT_BYTES`], cuts it to [`last_lines`]. The cut
    /// rewrites the file without a lock: a line another Vigía appends between the read and the write is lost. A log
    /// that cannot be written goes to stderr: nothing else stops for it.
    pub fn log(&self, text: &str) {
        use std::io::Write;
        let path = self.path(LOG_FILE);
        let line = format!("{} {text}\n", utc_stamp(SystemTime::now()));
        let appended = fs::create_dir_all(&self.dir)
            .and_then(|()| OpenOptions::new().create(true).append(true).open(&path))
            .and_then(|mut file| file.write_all(line.as_bytes()));
        if let Err(error) = appended {
            eprintln!("gvsd-app --vigia: {text} (log: {error})");
            return;
        }
        if fs::metadata(&path).is_ok_and(|meta| meta.len() > LOG_CUT_BYTES)
            && let Ok(old) = fs::read_to_string(&path)
        {
            let _ = write_atomic(&path, last_lines(&old).as_bytes());
        }
    }
}

/// The last lines of `text`: at most [`LOG_LINES`], and no more than fit in [`LOG_KEPT_BYTES`]. The last one always
/// stays, cut if it does not fit by itself.
pub fn last_lines(text: &str) -> String {
    let lines: Vec<&str> = text.lines().collect();
    let mut bytes = 0;
    let kept = lines
        .iter()
        .rev()
        .take(LOG_LINES)
        .enumerate()
        .take_while(|(at, line)| {
            bytes += line.len() + 1;
            *at == 0 || bytes <= LOG_KEPT_BYTES
        })
        .count();
    let mut out = lines[lines.len() - kept..].join("\n");
    let mut end = out.len().min(LOG_KEPT_BYTES - 1);
    while !out.is_char_boundary(end) {
        end -= 1;
    }
    out.truncate(end);
    out + "\n"
}

/// `old` with `line` at the end, without its first lines past [`LOG_LINES`].
pub fn with_line(old: &str, line: &str) -> String {
    let lines: Vec<&str> = old.lines().chain([line]).collect();
    let start = lines.len().saturating_sub(LOG_LINES);
    lines[start..].join("\n") + "\n"
}

/// The frequency of the content of the settings file, in minutes, or `None` when the Vigía is off.
///
/// Off: `"enabled": false`. Otherwise `minutes` from [`MIN_MINUTES`] to [`MAX_MINUTES`] (more is [`MAX_MINUTES`]);
/// no file, no `minutes`, `0` (it is not a frequency) or anything unreadable is [`DEFAULT_MINUTES`]: on by default
/// (decision 2).
pub fn minutes(text: Option<&str>) -> Option<u32> {
    let Some(settings) = text.and_then(|text| serde_json::from_str::<serde_json::Value>(text).ok())
    else {
        return Some(DEFAULT_MINUTES);
    };
    if settings.get("enabled") == Some(&serde_json::Value::Bool(false)) {
        return None;
    }
    match settings.get("minutes").and_then(serde_json::Value::as_u64) {
        Some(0) => Some(DEFAULT_MINUTES),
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

/// The call of a round, with what failed for the log. There is nothing to write or acknowledge with.
pub trait Source {
    /// The Buzón of every Repo of the data repo from one call, refreshed: without the network, `--no-refresh` would
    /// leave out the Peticiones whose Espera a git tag already meets (`gvsd/versions.py`), so the call asks the
    /// remote (a fetch that brings nothing when it did not change).
    fn inboxes(&self) -> Result<Vec<Inbox>, String>;
}

/// The same call as the client answers it, with why it failed.
pub trait Calls {
    fn inboxes(&self) -> Result<Inboxes, CallError>;
}

impl Calls for Launcher {
    fn inboxes(&self) -> Result<Inboxes, CallError> {
        Gvsd::inboxes(self)
    }
}

/// The [`Source`] of the Vigía: its client, picked again when a call cannot even start or its `gvsd` is
/// too old for `inbox --all` (not on another error of `gvsd`). The window of another version removes the copy of the
/// CLI this one runs from, a Python can go away, and a Vigía that started before the copy of its version was made has
/// the `gvsd` of the PATH: the call is then repeated once with the new pick.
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
            Err(error) if matches!(error, CallError::NotStarted { .. }) || lacks_all(&error) => {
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
    fn inboxes(&self) -> Result<Vec<Inbox>, String> {
        self.call(Calls::inboxes).map(|answer| answer.inboxes)
    }
}

/// Whether `error` is that of a `gvsd` older than `inbox --all`.
fn lacks_all(error: &CallError) -> bool {
    matches!(error, CallError::Cli(cli)
        if cli.code == "usage" && cli.message.contains("unrecognized arguments: --all"))
}

/// A failed call for the log: what failed and the last line of its stderr, if any. A `gvsd` older than `inbox --all`
/// is said to need an update; there is no other way of asking it.
fn describe(error: &CallError) -> String {
    if lacks_all(error) {
        return strings::vigia_gvsd_outdated(&error.to_string());
    }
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

/// One round: the Buzones of every Repo in one call (see [`Source::inboxes`]), one Notificación for what is new;
/// the state to keep. A failed call or Notificación keeps `before`, so nothing is lost and the next round tries
/// again. Errors go to `log`.
pub fn one_round(
    source: &dyn Source,
    notifier: &dyn Notifier,
    before: &Notified,
    log: &mut dyn FnMut(&str),
) -> Notified {
    one_round_until(source, notifier, before, log, &|| false)
}

/// [`one_round`] that looks at `stop` once the call answers: if it is true nothing is notified and `before` is kept,
/// so what a Vigía that is ending did not show is news for the next one.
pub fn one_round_until(
    source: &dyn Source,
    notifier: &dyn Notifier,
    before: &Notified,
    log: &mut dyn FnMut(&str),
    stop: &dyn Fn() -> bool,
) -> Notified {
    let inboxes = match source.inboxes() {
        Ok(inboxes) => inboxes,
        Err(error) => {
            log(&strings::vigia_inboxes_failed(&error));
            return before.clone();
        }
    };
    if stop() {
        return before.clone();
    }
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
    acquire_with(dir, token, sleep, &mut File::try_lock, &term::requested)
}

fn acquire_with(
    dir: &VigiaDir,
    token: &str,
    sleep: &mut dyn FnMut(Duration),
    try_lock: &mut dyn FnMut(&File) -> Result<(), TryLockError>,
    stop: &dyn Fn() -> bool,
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
    write_atomic(&owner, format!("{token}\n").as_bytes())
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
        if stop() {
            // The system asked it to end while it waited: the one that runs goes on.
            give_back(&owner, token, previous.as_deref());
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
            let _ = write_atomic(owner, text.as_bytes());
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
    /// The system asked it to end (SIGTERM).
    Signal,
}

/// What the loop needs from the machine: waiting, the clock and whether it was asked to end; the tests give their own.
pub struct Env<'a> {
    pub sleep: &'a mut dyn FnMut(Duration),
    /// The time: the wait is measured with it, not by counting [`TICK`]s (a suspended machine does not sleep them).
    pub clock: &'a dyn Fn() -> SystemTime,
    pub stop: &'a dyn Fn() -> bool,
}

/// Passes to `log` the errors of the check of the version once while they are the same: without `git` in the PATH
/// every round would write the same line.
#[derive(Default)]
struct OnceLogged(Vec<String>);

impl OnceLogged {
    /// Runs `check` with a log that skips the errors it already gave in the previous round; a round without one
    /// forgets it.
    fn round(&mut self, log: &mut dyn FnMut(&str), check: impl FnOnce(&mut dyn FnMut(&str))) {
        let mut now = Vec::new();
        check(&mut |text| {
            if !self.0.iter().any(|before| before == text) {
                log(text);
            }
            now.push(text.to_string());
        });
        self.0 = now;
    }
}

/// The loop: a round, then a wait of the frequency of the settings, read again every [`TICK`] (a change applies at
/// once; off ends it), as is whether a newer Vigía took the place or the system asked it to end.
pub fn run(
    dir: &VigiaDir,
    lock: &Lock,
    source: &dyn Source,
    notifier: &dyn Notifier,
    tags: &dyn TagSource,
    env: &mut Env,
) -> Stop {
    let mut notified = dir.load_notified();
    let mut check_error = OnceLogged::default();
    loop {
        if (env.stop)() {
            return Stop::Signal;
        }
        if lock.replaced() {
            return Stop::Replaced;
        }
        if dir.minutes().is_none() {
            return Stop::Off;
        }
        let after = one_round_until(
            source,
            notifier,
            &notified,
            &mut |text| dir.log(text),
            env.stop,
        );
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
        if (env.stop)() {
            return Stop::Signal;
        }
        check_error.round(&mut |text| dir.log(text), |log| {
            update_check::check(
                dir,
                tags,
                notifier,
                env!("CARGO_PKG_VERSION"),
                SystemTime::now(),
                log,
            );
        });
        let mut started = (env.clock)();
        let mut last = started;
        loop {
            let Some(minutes) = dir.minutes() else {
                return Stop::Off;
            };
            let wait = Duration::from_secs(u64::from(minutes) * 60);
            let now = (env.clock)();
            if now < last {
                // The wall clock went back: the count starts again from here.
                started = now;
            }
            last = now;
            if now.duration_since(started).unwrap_or_default() >= wait {
                break;
            }
            (env.sleep)(TICK);
            if (env.stop)() {
                return Stop::Signal;
            }
            if lock.replaced() {
                return Stop::Replaced;
            }
        }
    }
}

/// Whether the system asked this process to end (SIGTERM or SIGINT), see [`catch`].
#[cfg(unix)]
mod term {
    use std::sync::atomic::{AtomicBool, Ordering};

    static REQUESTED: AtomicBool = AtomicBool::new(false);

    unsafe extern "C" {
        fn signal(signum: i32, handler: extern "C" fn(i32)) -> usize;
    }

    extern "C" fn handler(_: i32) {
        REQUESTED.store(true, Ordering::SeqCst);
    }

    /// SIGINT and SIGTERM (2 and 15 on Linux and macOS) only set a flag the loop looks at.
    pub fn catch() {
        for signum in [2, 15] {
            // SAFETY: `handler` only stores in an atomic, which is allowed in a signal handler.
            unsafe { signal(signum, handler) };
        }
    }

    pub fn requested() -> bool {
        REQUESTED.load(Ordering::SeqCst)
    }
}

#[cfg(not(unix))]
mod term {
    pub fn catch() {}
    pub fn requested() -> bool {
        false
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
    term::catch();
    let mut sleep = |duration| std::thread::sleep(duration);
    let lock = match acquire(&dir, &token(), &mut sleep) {
        Ok(Some(lock)) => lock,
        Ok(None) => {
            dir.log(if term::requested() {
                strings::VIGIA_SIGNAL
            } else {
                strings::VIGIA_REPLACED
            });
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
        &mut Env {
            sleep: &mut sleep,
            clock: &SystemTime::now,
            stop: &term::requested,
        },
    );
    dir.log(match stop {
        Stop::Off => strings::VIGIA_OFF,
        Stop::Replaced => strings::VIGIA_REPLACED,
        Stop::Signal => strings::VIGIA_SIGNAL,
    });
    ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use std::cell::Cell;
    use std::collections::VecDeque;
    use std::rc::Rc;

    use gvsd_client::ErrorAnswer;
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

    /// A fake `gvsd` that counts its calls; it can only read. It gives its answers in order, the last one from then
    /// on; without any it is offline.
    #[derive(Default)]
    struct FakeSource {
        answers: RefCell<VecDeque<Result<Vec<Inbox>, String>>>,
        calls: Cell<usize>,
    }

    impl FakeSource {
        fn answering(answers: impl IntoIterator<Item = Result<Vec<Inbox>, String>>) -> Self {
            Self {
                answers: RefCell::new(answers.into_iter().collect()),
                ..Self::default()
            }
        }
    }

    impl Source for FakeSource {
        fn inboxes(&self) -> Result<Vec<Inbox>, String> {
            self.calls.set(self.calls.get() + 1);
            let mut answers = self.answers.borrow_mut();
            if answers.len() > 1 {
                answers.pop_front().expect("more than one")
            } else {
                answers
                    .front()
                    .cloned()
                    .unwrap_or_else(|| Err("sin red".into()))
            }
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
        FakeSource::answering([Ok(vec![
            inbox("acme/a", Vec::new()),
            inbox("acme/b", vec![item("M1", "t1")]),
        ])])
    }

    /// [`one_round`] and what it logged.
    fn logged_round(
        source: &dyn Source,
        notifier: &FakeNotifier,
        before: &Notified,
    ) -> (Notified, Vec<String>) {
        let mut log = Vec::new();
        let after = one_round(source, &notifier, before, &mut |line| {
            log.push(line.to_string())
        });
        (after, log)
    }

    #[test]
    fn a_round_is_one_call_for_every_repo() {
        let source = two_repos();
        let notifier = FakeNotifier::default();
        let (after, log) = logged_round(&source, &notifier, &Notified::default());
        assert_eq!(source.calls.get(), 1);
        assert!(log.is_empty(), "{log:?}");
        let shown = notifier.shown.borrow();
        assert_eq!(shown.len(), 1);
        assert_eq!(shown[0].body, "Petición de origen-M1: titulo M1");
        assert_eq!(after.0.keys().collect::<Vec<_>>(), ["acme/b"]);
    }

    #[test]
    fn a_stale_answer_is_read_like_any_other() {
        let mut stale = inbox("acme/b", vec![item("M1", "t1")]);
        stale.stale = true;
        let notifier = FakeNotifier::default();
        let (after, log) = logged_round(
            &FakeSource::answering([Ok(vec![stale])]),
            &notifier,
            &Notified::default(),
        );
        assert!(log.is_empty(), "{log:?}");
        assert_eq!(notifier.shown.borrow().len(), 1);
        assert_eq!(after.0.keys().collect::<Vec<_>>(), ["acme/b"]);
    }

    #[test]
    fn an_empty_data_repo_is_silent() {
        let source = FakeSource::answering([Ok(Vec::new())]);
        let notifier = FakeNotifier::default();
        let (after, log) = logged_round(&source, &notifier, &Notified::default());
        assert_eq!(after, Notified::default());
        assert!(log.is_empty(), "{log:?}");
        assert!(notifier.shown.borrow().is_empty());
    }

    #[test]
    fn a_round_with_what_was_notified_is_silent() {
        let source = two_repos();
        let notifier = FakeNotifier::default();
        let first = one_round(&source, &notifier, &Notified::default(), &mut |_| {});
        let second = one_round(&source, &notifier, &first, &mut |_| {});
        assert_eq!(notifier.shown.borrow().len(), 1);
        assert_eq!(second, first);
    }

    #[test]
    fn a_failed_call_or_notification_keeps_the_state() {
        let before = one_round(
            &two_repos(),
            &FakeNotifier::default(),
            &Notified::default(),
            &mut |_| {},
        );
        let offline = FakeSource::default();
        let notifier = FakeNotifier::default();
        let (after, log) = logged_round(&offline, &notifier, &before);
        assert_eq!(after, before);
        assert_eq!(offline.calls.get(), 1);
        assert_eq!(log, ["No se pudieron leer los Buzones: sin red"]);
        assert!(notifier.shown.borrow().is_empty());

        let failing = FakeNotifier {
            fail: true,
            ..FakeNotifier::default()
        };
        let (kept, log) = logged_round(&two_repos(), &failing, &Notified::default());
        assert_eq!(kept, Notified::default());
        assert_eq!(
            log,
            ["No se pudo enseñar la Notificación: no notification daemon"]
        );
    }

    #[test]
    fn after_a_failed_round_the_saved_state_stays_and_only_what_is_new_is_notified() {
        let temp = TempDir::new("failed-round");
        let dir = &temp.0;
        fs::write(dir.path(SETTINGS_FILE), r#"{"minutes": 1}"#).expect("settings");
        let lock = acquire(dir, "me 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        let first = inbox("acme/a", vec![item("M1", "t1")]);
        let more = inbox("acme/a", vec![item("M1", "t1"), item("M2", "t1")]);
        let source = FakeSource::answering([
            Ok(vec![first]),
            Err("gvsd did not answer in 90 s".to_string()),
            Ok(vec![more]),
        ]);
        let notifier = FakeNotifier::default();
        let clock = Clock::new();
        let saved = RefCell::new(Vec::new());
        let mut sleep = |_| {
            saved
                .borrow_mut()
                .push((source.calls.get(), dir.load_notified()));
            clock.advance(Duration::from_secs(60));
            if source.calls.get() == 3 {
                fs::write(dir.path(SETTINGS_FILE), r#"{"enabled": false}"#).expect("off");
            }
        };
        let stop = run(
            dir,
            &lock,
            &source,
            &notifier,
            &NoTags,
            &mut clock.env(&mut sleep, &|| false),
        );
        assert_eq!(stop, Stop::Off);
        let saved = saved.borrow();
        assert_eq!((saved[0].0, saved[1].0), (1, 2));
        assert_eq!(saved[1].1, saved[0].1, "the failed round saved nothing");
        assert_eq!(saved[1].1.0["acme/a"].len(), 1);
        let bodies: Vec<String> = notifier
            .shown
            .borrow()
            .iter()
            .map(|n| n.body.clone())
            .collect();
        assert_eq!(
            bodies,
            [
                "Petición de origen-M1: titulo M1",
                "Petición de origen-M2: titulo M2"
            ]
        );
        let log = fs::read_to_string(dir.path(LOG_FILE)).expect("log");
        assert_eq!(log.lines().count(), 1, "{log}");
        assert!(
            log.ends_with("No se pudieron leer los Buzones: gvsd did not answer in 90 s\n"),
            "{log}"
        );
    }

    /// The whole chain with the real client: a `gvsd` that answers with the saved sample of `gvsd.inboxes/1` and
    /// writes down what it was asked.
    #[cfg(unix)]
    #[test]
    fn the_real_client_runs_gvsd_once_per_round() {
        let temp = TempDir::new("one-process");
        let package = temp.0.dir.join("gvsd");
        fs::create_dir_all(&package).expect("the package");
        fs::write(package.join("__init__.py"), "").expect("init");
        fs::write(
            package.join("sample.json"),
            include_str!("../../gvsd-client/tests/fixtures/inboxes.json"),
        )
        .expect("sample");
        // It also answers `repo list` and `inbox --repo`, so a round that asked for them would go on and be seen.
        fs::write(
            package.join("__main__.py"),
            r#"import json, pathlib, sys
here = pathlib.Path(__file__).parent
with (here / "calls").open("a") as calls:
    calls.write(" ".join(sys.argv[1:]) + "\n")
doc = json.loads((here / "sample.json").read_text())
if "--all" in sys.argv:
    print(json.dumps(doc))
elif sys.argv[1] == "repo":
    repos = [{"kind": "gvsd.repo/1", "repo": box["repo"], "short": box["repo"], "added": doc["at"],
              "subscriptions": []} for box in doc["inboxes"]]
    print(json.dumps({"kind": "gvsd.repos/1", "repos": repos}))
else:
    repo = [arg for arg in sys.argv if "acme/" in arg][0].split("=")[-1]
    print(json.dumps([box for box in doc["inboxes"] if box["repo"] == repo][0]))
"#,
        )
        .expect("main");
        let cli = temp.0.dir.clone();
        let source =
            Relaunching::new(move || gvsd_setup::python_launcher(Path::new("python3"), &cli));
        let notifier = FakeNotifier::default();
        let (after, log) = logged_round(&source, &notifier, &Notified::default());
        assert!(log.is_empty(), "{log:?}");
        let calls = fs::read_to_string(package.join("calls")).expect("calls");
        assert_eq!(calls, "inbox --json --via gvsd-app --all\n");
        assert_eq!(notifier.shown.borrow().len(), 1);
        assert_eq!(after.0.keys().collect::<Vec<_>>(), ["acme/gart"]);
    }

    /// The `gvsd` of this checkout, run with a data folder, a git identity and a data repo of its own.
    #[cfg(unix)]
    fn real_gvsd(temp: &Path) -> Launcher {
        let checkout = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
        gvsd_setup::python_launcher(Path::new("python3"), &checkout)
            .with_env("GVSD_HOME", temp.join("home"))
            .with_env("GVSD_DATA", temp.join("data.git"))
            .with_env("GIT_CONFIG_GLOBAL", temp.join("gitconfig"))
            .with_env("GIT_CONFIG_NOSYSTEM", "1")
    }

    /// Runs one command of that `gvsd`, or `git`, and requires it to end well.
    #[cfg(unix)]
    fn setup_command(launcher: &Launcher, program: &Path, args: &[&str]) {
        let mut command = std::process::Command::new(program);
        command.args(args);
        command.envs(launcher.env().iter().map(|(name, value)| (name, value)));
        let output = command.output().expect("it runs");
        assert!(
            output.status.success(),
            "{args:?}: {}{}",
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        );
    }

    #[cfg(unix)]
    #[test]
    fn a_round_reads_the_real_gvsd_over_a_temporary_data_repo() {
        let temp = TempDir::new("real-gvsd");
        let root = &temp.0.dir;
        fs::write(
            root.join("gitconfig"),
            "[user]\n\tname = t\n\temail = t@example.com\n",
        )
        .expect("gitconfig");
        let launcher = real_gvsd(root);
        let data = root.join("data.git");
        let data = data.to_str().expect("utf-8");
        setup_command(
            &launcher,
            Path::new("git"),
            &["init", "-q", "--bare", "-b", "main", data],
        );
        for args in [
            &["init", "--create", "--data", data][..],
            &["repo", "add", "acme/a"],
            &["repo", "add", "acme/b"],
            &[
                "send", "b", "--repo", "a", "--type", "consulta", "--title", "hola",
            ],
        ] {
            let args: Vec<&str> = ["-m", "gvsd"].iter().chain(args).copied().collect();
            setup_command(&launcher, Path::new("python3"), &args);
        }
        let source = Relaunching::new(move || real_gvsd(&temp.0.dir));
        let notifier = FakeNotifier::default();
        let (after, log) = logged_round(&source, &notifier, &Notified::default());
        assert!(log.is_empty(), "{log:?}");
        assert_eq!(notifier.shown.borrow().len(), 1);
        assert!(notifier.shown.borrow()[0].body.contains("hola"));
        assert_eq!(after.0.keys().collect::<Vec<_>>(), ["acme/b"]);
    }

    /// A client that answers with a Repo of its name, or cannot start, or fails as `gvsd`.
    struct FakeCalls {
        name: &'static str,
        fails: Option<CallError>,
    }

    impl Calls for FakeCalls {
        fn inboxes(&self) -> Result<Inboxes, CallError> {
            match &self.fails {
                Some(error) => Err(error.clone()),
                None => Ok(Inboxes {
                    kind: "gvsd.inboxes/1".to_string(),
                    at: "2026-01-01".to_string(),
                    inboxes: vec![inbox(self.name, Vec::new())],
                    stale: false,
                    synced: None,
                }),
            }
        }
    }

    /// The Repos of the answer of `source`.
    fn repos_of(source: &dyn Source) -> Result<Vec<String>, String> {
        source
            .inboxes()
            .map(|inboxes| inboxes.into_iter().map(|inbox| inbox.repo).collect())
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
        assert_eq!(repos_of(&source), Ok(vec!["new".to_string()]));
        assert_eq!(picks.get(), 2);
        // The new pick stays.
        assert_eq!(repos_of(&source), Ok(vec!["new".to_string()]));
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
            repos_of(&source),
            Err("gvsd ended with code 2 (boom)".to_string())
        );
        assert_eq!(picks.get(), 1);
        // One that still cannot start after picking again says so, and is picked again in the next call.
        let (source, picks) = relaunching(vec![FakeCalls {
            name: "gone",
            fails: Some(not_started()),
        }]);
        assert_eq!(
            repos_of(&source),
            Err("cannot run /h/cli/0.2.0/python: No such file or directory".to_string())
        );
        assert_eq!(picks.get(), 2);
        let _ = repos_of(&source);
        assert_eq!(picks.get(), 3);
    }

    /// What `gvsd` 0.7.0 prints for `inbox --all --json`.
    fn without_all() -> CallError {
        let old = ErrorAnswer::parse(
            r#"{"error": {"code": "usage", "message": "unrecognized arguments: --all (usage: gvsd [-h] [--version] command ...)"}}"#,
        )
        .expect("the answer");
        CallError::Cli(old.error)
    }

    #[test]
    fn a_gvsd_without_all_is_picked_again_once_the_new_copy_is_there() {
        let (source, picks) = relaunching(vec![
            FakeCalls {
                name: "path",
                fails: Some(without_all()),
            },
            FakeCalls {
                name: "copy",
                fails: None,
            },
        ]);
        assert_eq!(repos_of(&source), Ok(vec!["copy".to_string()]));
        assert_eq!(repos_of(&source), Ok(vec!["copy".to_string()]));
        assert_eq!(picks.get(), 2);
    }

    #[test]
    fn a_gvsd_without_all_is_logged_as_one_to_update() {
        let (source, picks) = relaunching(vec![FakeCalls {
            name: "old",
            fails: Some(without_all()),
        }]);
        let notifier = FakeNotifier::default();
        let (after, log) = logged_round(&source, &notifier, &Notified::default());
        assert_eq!(after, Notified::default());
        assert_eq!(
            log,
            [
                "No se pudieron leer los Buzones: hay que actualizar gvsd, este no conoce `inbox --all`: usage: \
                 unrecognized arguments: --all (usage: gvsd [-h] [--version] command ...)"
            ]
        );
        // Picked again, in vain: one line, and the next round picks once more.
        assert_eq!(picks.get(), 2);
        // Another usage error is told as it is.
        let other = ErrorAnswer::parse(r#"{"error": {"code": "usage", "message": "bad"}}"#)
            .expect("the answer");
        assert_eq!(describe(&CallError::Cli(other.error)), "usage: bad");
    }

    #[test]
    fn the_frequency_is_five_by_default_from_one_to_sixty_and_zero_is_the_default() {
        assert_eq!(minutes(None), Some(5));
        assert_eq!(minutes(Some("not json")), Some(5));
        assert_eq!(minutes(Some("{}")), Some(5));
        assert_eq!(minutes(Some(r#"{"minutes": "10"}"#)), Some(5));
        assert_eq!(minutes(Some(r#"{"minutes": -3}"#)), Some(5));
        assert_eq!(minutes(Some(r#"{"minutes": 1}"#)), Some(1));
        assert_eq!(minutes(Some(r#"{"minutes": 60}"#)), Some(60));
        assert_eq!(minutes(Some(r#"{"minutes": 61}"#)), Some(60));
        assert_eq!(minutes(Some(r#"{"minutes": 99999999999}"#)), Some(60));
        // 0 is not a frequency: it neither turns the Vigía off nor is saved as another one without saying.
        assert_eq!(minutes(Some(r#"{"minutes": 0}"#)), Some(5));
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
            assert!(ticks < 500, "the lock was not released");
            match old.borrow_mut().take() {
                Some(held) => {
                    assert!(held.replaced());
                    drop(held);
                }
                // A process another test is starting holds a copy of the file until its `exec`.
                None => std::thread::sleep(Duration::from_millis(10)),
            }
        })
        .expect("io")
        .expect("the lock");
        assert!(ticks >= 1);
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
        let broken = acquire_with(
            &temp.0,
            "new 2",
            &mut |_| panic!("no wait"),
            &mut |_| Err(TryLockError::Error(io::Error::other("lock broken"))),
            &|| false,
        )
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
        acquire_with(
            &fresh.0,
            "new 2",
            &mut |_| {},
            &mut |_| Err(TryLockError::Error(io::Error::other("lock broken"))),
            &|| false,
        )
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
        let clock = Clock::new();
        let mut sleep = |duration| {
            clock.advance(duration);
            // Two rounds, then off in the middle of the second wait.
            if clock.elapsed() == Duration::from_secs(90) {
                fs::write(dir.path(SETTINGS_FILE), r#"{"enabled": false}"#).expect("off");
            }
        };
        let slept = || clock.elapsed();
        let stop = run(
            dir,
            &lock,
            &source,
            &notifier,
            &NoTags,
            &mut clock.env(&mut sleep, &|| false),
        );
        let slept = slept();
        assert_eq!(stop, Stop::Off);
        assert_eq!(slept, Duration::from_secs(90));
        assert_eq!(source.calls.get(), 2);
        assert_eq!(notifier.shown.borrow().len(), 1);
        assert_eq!(dir.load_notified().0.keys().collect::<Vec<_>>(), ["acme/b"]);

        fs::write(dir.path(SETTINGS_FILE), r#"{"minutes": 1}"#).expect("on");
        let mut sleep = |_| fs::write(dir.path(OWNER_FILE), "newer 2\n").expect("owner");
        let stop = run(
            dir,
            &lock,
            &source,
            &notifier,
            &NoTags,
            &mut clock.env(&mut sleep, &|| false),
        );
        assert_eq!(stop, Stop::Replaced);
        assert_eq!(notifier.shown.borrow().len(), 1);
    }

    /// A clock that only moves when the test says so (what the fake sleep advances).
    struct Clock {
        base: SystemTime,
        passed: Cell<Duration>,
    }

    impl Clock {
        fn new() -> Self {
            Self {
                base: SystemTime::now(),
                passed: Cell::new(Duration::ZERO),
            }
        }
        fn advance(&self, by: Duration) {
            self.passed.set(self.passed.get() + by);
        }
        fn elapsed(&self) -> Duration {
            self.passed.get()
        }
        fn back(&self, by: Duration) {
            self.passed.set(self.passed.get() - by);
        }
        fn now(&self) -> SystemTime {
            self.base + self.passed.get()
        }
        fn env<'a>(
            &'a self,
            sleep: &'a mut dyn FnMut(Duration),
            stop: &'a dyn Fn() -> bool,
        ) -> Env<'a> {
            // Leaked on purpose (tests only): the field wants a reference that lives as long as `'a`.
            Env {
                sleep,
                clock: Box::leak(Box::new(move || self.now())),
                stop,
            }
        }
    }

    #[test]
    fn the_wait_follows_the_clock_not_the_count_of_ticks() {
        let temp = TempDir::new("clock");
        let dir = &temp.0;
        fs::write(dir.path(SETTINGS_FILE), r#"{"minutes": 5}"#).expect("settings");
        let lock = acquire(dir, "me 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        let source = two_repos();
        let clock = Clock::new();
        let mut sleeps = 0;
        let mut sleep = |_| {
            sleeps += 1;
            // The machine was suspended for ten minutes during the first tick.
            clock.advance(Duration::from_secs(600));
            if sleeps == 2 {
                fs::write(dir.path(SETTINGS_FILE), r#"{"enabled": false}"#).expect("off");
            }
        };
        let stop = run(
            dir,
            &lock,
            &source,
            &FakeNotifier::default(),
            &NoTags,
            &mut clock.env(&mut sleep, &|| false),
        );
        assert_eq!(stop, Stop::Off);
        assert_eq!(
            source.calls.get(),
            2,
            "the second round came after one tick, not after 150"
        );
    }

    /// A source of tags that is not there (no `git` in the PATH).
    struct NoGit;

    impl TagSource for NoGit {
        fn ls_remote(&self) -> Result<String, String> {
            Err("git: not found".into())
        }
    }

    #[test]
    fn the_same_check_error_is_logged_once_and_again_after_a_good_round() {
        let temp = TempDir::new("nogit");
        let dir = &temp.0;
        fs::write(dir.path(SETTINGS_FILE), r#"{"minutes": 1}"#).expect("settings");
        let lock = acquire(dir, "me 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        let source = FakeSource::answering([Ok(Vec::new())]);
        let clock = Clock::new();
        let mut rounds = 0;
        let mut sleep = |duration| {
            clock.advance(duration);
            if clock.elapsed() >= Duration::from_secs(60 * 3 - 2) {
                fs::write(dir.path(SETTINGS_FILE), r#"{"enabled": false}"#).expect("off");
            }
            rounds += 1;
        };
        let stop = run(
            dir,
            &lock,
            &source,
            &FakeNotifier::default(),
            &NoGit,
            &mut clock.env(&mut sleep, &|| false),
        );
        assert_eq!(stop, Stop::Off);
        assert!(rounds > 60);
        let log = fs::read_to_string(dir.path(LOG_FILE)).expect("log");
        let errors = log.lines().filter(|l| l.contains("git: not found")).count();
        assert_eq!(errors, 1, "{log}");
    }

    #[test]
    fn a_wall_clock_that_goes_back_restarts_the_count() {
        let temp = TempDir::new("clock-back");
        let dir = &temp.0;
        fs::write(dir.path(SETTINGS_FILE), r#"{"minutes": 1}"#).expect("settings");
        let lock = acquire(dir, "me 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        let source = two_repos();
        let clock = Clock::new();
        clock.advance(Duration::from_secs(7200));
        let mut sleeps = 0;
        let mut sleep = |_| {
            sleeps += 1;
            if sleeps == 1 {
                clock.advance(Duration::from_secs(50));
            } else if sleeps == 2 {
                // Back an hour: the 50 s already counted do not carry over.
                clock.back(Duration::from_secs(3600));
            } else {
                clock.advance(Duration::from_secs(30));
            }
            if sleeps == 4 {
                fs::write(dir.path(SETTINGS_FILE), r#"{"enabled": false}"#).expect("off");
            }
        };
        let stop = run(
            dir,
            &lock,
            &source,
            &FakeNotifier::default(),
            &NoTags,
            &mut clock.env(&mut sleep, &|| false),
        );
        assert_eq!(stop, Stop::Off);
        assert_eq!(
            source.calls.get(),
            1,
            "no second round: 30 + 30 s after the jump back"
        );
    }

    #[test]
    fn a_signal_stops_before_notifying_and_while_waiting_for_the_lock() {
        let source = two_repos();
        let notifier = FakeNotifier::default();
        let before = Notified::default();
        let after = one_round_until(&source, &notifier, &before, &mut |_| {}, &|| true);
        assert_eq!(after, before);
        assert_eq!(source.calls.get(), 1);
        assert!(notifier.shown.borrow().is_empty());

        let temp = TempDir::new("signal-lock");
        let waited = acquire_with(
            &temp.0,
            "new 2",
            &mut |_| panic!("no wait"),
            &mut |_| Err(TryLockError::WouldBlock),
            &|| true,
        )
        .expect("io");
        assert!(waited.is_none());
    }

    #[test]
    fn a_signal_ends_the_loop() {
        let temp = TempDir::new("signal");
        let dir = &temp.0;
        let lock = acquire(dir, "me 1", &mut |_| panic!("free"))
            .expect("io")
            .expect("the lock");
        let clock = Clock::new();
        let asked = Cell::new(false);
        let mut sleep = |duration| {
            clock.advance(duration);
            asked.set(true);
        };
        let stop = run(
            dir,
            &lock,
            &two_repos(),
            &FakeNotifier::default(),
            &NoTags,
            &mut clock.env(&mut sleep, &|| asked.get()),
        );
        assert_eq!(stop, Stop::Signal);
    }

    #[test]
    fn a_write_is_tried_again_after_a_pause_and_gives_the_last_error() {
        let mut pauses = Vec::new();
        let mut calls = 0;
        let ok = retrying(3, Duration::from_millis(7), &mut |p| pauses.push(p), || {
            calls += 1;
            if calls < 3 { Err("busy") } else { Ok(()) }
        });
        assert_eq!((ok, calls), (Ok(()), 3));
        assert_eq!(pauses, [Duration::from_millis(7); 2]);
        let mut calls = 0;
        let err = retrying(2, Duration::ZERO, &mut |_| {}, || {
            calls += 1;
            Err::<(), _>(format!("error {calls}"))
        });
        assert_eq!(err, Err("error 2".to_string()));
    }

    #[cfg(unix)]
    #[test]
    fn the_log_is_appended_not_rewritten() {
        use std::io::Write;
        let temp = TempDir::new("append");
        let dir = &temp.0;
        dir.log("first");
        // Another Vigía has the file open: a rewrite by rename would leave its next line in a deleted file.
        let mut other = OpenOptions::new()
            .append(true)
            .open(dir.path(LOG_FILE))
            .expect("open");
        dir.log("second");
        other.write_all(b"other\n").expect("write");
        let log = fs::read_to_string(dir.path(LOG_FILE)).expect("log");
        let lines: Vec<&str> = log.lines().collect();
        assert_eq!(lines.len(), 3, "{log}");
        assert!(lines[0].ends_with("first") && lines[1].ends_with("second") && lines[2] == "other");
    }

    #[test]
    fn a_log_past_its_size_is_cut_to_its_last_lines() {
        let temp = TempDir::new("cut");
        let dir = &temp.0;
        let long = "x".repeat(150);
        let old: String = (0..LOG_LINES + 1000)
            .map(|n| format!("{n} {long}\n"))
            .collect();
        assert!(old.len() as u64 > LOG_CUT_BYTES);
        fs::write(dir.path(LOG_FILE), old).expect("log");
        dir.log("last");
        let log = fs::read_to_string(dir.path(LOG_FILE)).expect("log");
        assert_eq!(log.lines().count(), LOG_LINES);
        assert!(log.lines().last().is_some_and(|l| l.ends_with("last")));
        assert!(log.starts_with("1001 "), "{}", &log[..10]);
    }

    #[test]
    fn long_lines_are_cut_below_the_size_so_the_next_line_is_only_appended() {
        let temp = TempDir::new("cut-long");
        let dir = &temp.0;
        let long = "x".repeat(1000);
        let old: String = (0..LOG_LINES).map(|n| format!("{n} {long}\n")).collect();
        fs::write(dir.path(LOG_FILE), old).expect("log");
        dir.log("first");
        let cut = fs::read_to_string(dir.path(LOG_FILE)).expect("log");
        assert!(cut.len() <= LOG_KEPT_BYTES, "{}", cut.len());
        assert!(cut.lines().last().is_some_and(|l| l.ends_with("first")));
        dir.log("second");
        let log = fs::read_to_string(dir.path(LOG_FILE)).expect("log");
        assert!(log.starts_with(&cut), "the second line rewrote the log");
    }

    #[test]
    fn a_last_line_longer_than_the_cut_stays_cut() {
        let cut = last_lines(&format!("old\n12 {}\n", "ñ".repeat(LOG_KEPT_BYTES)));
        assert!(cut.starts_with("12 ñ") && cut.ends_with("ñ\n"));
        assert!(cut.len() <= LOG_KEPT_BYTES, "{}", cut.len());
        assert!(cut.len() > LOG_KEPT_BYTES - 3, "{}", cut.len());
    }

    #[test]
    fn every_error_of_the_previous_round_is_logged_once() {
        let mut once = OnceLogged::default();
        let mut lines = Vec::new();
        for _ in 0..2 {
            once.round(&mut |text| lines.push(text.to_string()), |log| {
                log("a");
                log("b");
            });
        }
        assert_eq!(lines, ["a", "b"]);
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
        assert_eq!(
            Settings::from_text(Some(r#"{"minutes": 0}"#)),
            Settings::default()
        );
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
