//! Runs `gvsd … --json` (h5-app.md §Llamar a `gvsd`): one blocking call per command, with a time limit.
//!
//! No async runtime: the UI calls this from a thread (`blocking::unblock`). Every call carries `--json` and
//! `--via gvsd-app`, and `--repo` when the command acts as a repo (the app does not run inside one). The options go
//! first (a free value as `--option=<value>`) and the positionals after `--`, so a text that starts with `-` is never
//! read as an option. The child runs in the temporary folder of the system, outside any repo, unless a working folder
//! is given: `<python> -m gvsd` puts its working folder first in `sys.path`, so it gets one the user owns.
use std::ffi::OsString;
use std::fmt;
use std::io::Read;
use std::path::PathBuf;
use std::process::{Child, Command, ExitStatus, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::de::DeserializeOwned;

use crate::contract::{Inbox, Inboxes, Init, Message, MessageList, Repos, WriteAnswer};
use crate::error::{CliError, ErrorAnswer};

/// The variable that names the `gvsd` binary; without it, `gvsd` from the PATH.
pub const BIN_VARIABLE: &str = "GVSD_BIN";
/// What the app writes in `actor.via`.
pub const VIA: &str = "gvsd-app";
/// The time limit of a call by default.
pub const DEFAULT_TIMEOUT: Duration = Duration::from_secs(90);
/// How much of the end of stderr a failure keeps.
pub const STDERR_TAIL: usize = 4096;
const POLL: Duration = Duration::from_millis(20);
/// How long a call past its limit has, after `SIGINT`, before its group is killed. `gvsd` runs each git in a session
/// of its own (out of reach of a signal to its group) and, on `KeyboardInterrupt`, kills it and waits up to
/// `_REAP_SECONDS` (5 s, `gvsd/git.py`) for its output: 5 s plus a margin for Python to unwind.
pub const INTERRUPT_GRACE: Duration = Duration::from_secs(7);

/// The filters of `list`.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ListFilters {
    pub channel: Option<String>,
    pub status: Option<String>,
    pub from: Option<String>,
    pub to: Option<String>,
    /// Closed messages and old announcements too.
    pub all: bool,
}

/// The commands the app runs. The UI depends on this trait, so its tests can use a fake client.
pub trait Gvsd {
    /// `repo list`.
    fn repo_list(&self) -> Result<Repos, CallError>;
    /// `inbox --repo <repo>`.
    fn inbox(&self, repo: &str) -> Result<Inbox, CallError>;
    /// `inbox --all`: the inbox of every registered repo in one call.
    fn inboxes(&self) -> Result<Inboxes, CallError>;
    /// `list` with its filters.
    fn list(&self, filters: &ListFilters) -> Result<MessageList, CallError>;
    /// `show <id>`.
    fn show(&self, id: &str) -> Result<Message, CallError>;
    /// `ack <id> --repo <repo>`.
    fn ack(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError>;
    /// `accept <id> --person --repo <repo>`: only the person decides.
    fn accept(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError>;
    /// `reject <id> --person [--reason <text>] --repo <repo>`.
    fn reject(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError>;
    /// `close <id> [--reason <text>] --repo <repo>`.
    fn close(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError>;
    /// `withdraw <id> [--reason <text>] --repo <repo>`.
    fn withdraw(
        &self,
        repo: &str,
        id: &str,
        reason: Option<&str>,
    ) -> Result<WriteAnswer, CallError>;
    /// `reply <id> <text> --repo <repo>`.
    fn reply(&self, repo: &str, id: &str, text: &str) -> Result<WriteAnswer, CallError>;
    /// `gvsd agree <id> --person [--reason=…]` as `repo`, a Consumer of a change of contract (v0.6).
    fn agree(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError>;
    /// `gvsd object <id> --person --reason=…` as `repo`, a Consumer of a change of contract (v0.6); the
    /// reason is required by the CLI.
    fn object(&self, repo: &str, id: &str, reason: &str) -> Result<WriteAnswer, CallError>;
    /// `init --data=<data> [--create]`: sets up the data repo (`init` takes no `--via`, it writes no event).
    fn init(&self, data: &str, create: bool) -> Result<Init, CallError>;
}

/// Why a call gave no document.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CallError {
    /// The CLI refused (exit 1 with `{"error": …}`): its code, message and reason, to show as they are.
    Cli(CliError),
    /// The process could not start (no `gvsd`, not executable…).
    NotStarted { program: String, error: String },
    /// It ended with a code other than 0 and 1, or by a signal (`code` is `None`).
    ExitCode { code: Option<i32>, stderr: String },
    /// What it printed is not the expected JSON.
    BadOutput { error: String, stderr: String },
    /// It did not end within the time limit and was killed.
    Timeout { limit: Duration, stderr: String },
}

impl CallError {
    /// Whether it is that of a `gvsd` older than `inbox --all`: argparse does not know the option.
    pub fn lacks_inbox_all(&self) -> bool {
        matches!(self, Self::Cli(cli)
            if cli.code == "usage" && cli.message.contains("unrecognized arguments: --all"))
    }

    /// A stable code: the CLI's own, or one of the app for the other failures.
    pub fn code(&self) -> &str {
        match self {
            Self::Cli(error) => &error.code,
            Self::NotStarted { .. } => "not_started",
            Self::ExitCode { .. } => "exit_code",
            Self::BadOutput { .. } => "bad_output",
            Self::Timeout { .. } => "timeout",
        }
    }

    /// The end of stderr, for the failures of the app.
    pub fn stderr(&self) -> Option<&str> {
        match self {
            Self::ExitCode { stderr, .. }
            | Self::BadOutput { stderr, .. }
            | Self::Timeout { stderr, .. } => Some(stderr),
            Self::Cli(_) | Self::NotStarted { .. } => None,
        }
    }
}

impl fmt::Display for CallError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Cli(error) => match &error.reason {
                Some(reason) => write!(f, "{} ({}): {}", error.code, reason, error.message),
                None => write!(f, "{}: {}", error.code, error.message),
            },
            Self::NotStarted { program, error } => write!(f, "cannot run {program}: {error}"),
            Self::ExitCode {
                code: Some(code), ..
            } => write!(f, "gvsd ended with code {code}"),
            Self::ExitCode { code: None, .. } => write!(f, "gvsd was ended by a signal"),
            Self::BadOutput { error, .. } => write!(f, "gvsd gave an unexpected answer: {error}"),
            Self::Timeout { limit, .. } => {
                write!(f, "gvsd did not answer in {} s", limit.as_secs_f64())
            }
        }
    }
}

impl std::error::Error for CallError {}

/// The real client: runs the `gvsd` binary.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Launcher {
    program: PathBuf,
    /// Arguments before the command (`-m gvsd` when the program is Python).
    leading: Vec<OsString>,
    /// Variables added to the environment of the child (`PYTHONPATH`).
    env: Vec<(OsString, OsString)>,
    /// The working folder of the child; `None` is the temporary folder of the system.
    working_dir: Option<PathBuf>,
    timeout: Duration,
}

impl Launcher {
    /// Runs `program` with the default time limit.
    pub fn new(program: impl Into<PathBuf>) -> Self {
        Self {
            program: program.into(),
            leading: Vec::new(),
            env: Vec::new(),
            working_dir: None,
            timeout: DEFAULT_TIMEOUT,
        }
    }

    /// Runs `program` with `leading` arguments before the command and `env` added to its environment, e.g. Python
    /// with `["-m", "gvsd"]` and `PYTHONPATH=<folder>`.
    pub fn with_program(
        program: impl Into<PathBuf>,
        leading: Vec<OsString>,
        env: Vec<(OsString, OsString)>,
    ) -> Self {
        Self {
            leading,
            env,
            ..Self::new(program)
        }
    }

    /// The binary of `GVSD_BIN` or, without it, `gvsd` from the PATH.
    pub fn from_env() -> Self {
        Self::from_variable(std::env::var_os(BIN_VARIABLE))
    }

    /// The binary of the value of `GVSD_BIN` (unset or empty: `gvsd` from the PATH).
    pub fn from_variable(value: Option<OsString>) -> Self {
        match value {
            Some(program) if !program.is_empty() => Self::new(program),
            _ => Self::new("gvsd"),
        }
    }

    /// Another time limit (the tests use a short one).
    pub fn with_timeout(mut self, timeout: Duration) -> Self {
        self.timeout = timeout;
        self
    }

    /// Another working folder for the child. `<python> -m gvsd` needs one only the user can write: Python puts it
    /// first in `sys.path`, so a `gvsd/` or `json.py` planted there by someone else would run as the user.
    pub fn with_working_dir(mut self, dir: impl Into<PathBuf>) -> Self {
        self.working_dir = Some(dir.into());
        self
    }

    /// One more variable for the environment of the child.
    pub fn with_env(mut self, name: impl Into<OsString>, value: impl Into<OsString>) -> Self {
        self.env.push((name.into(), value.into()));
        self
    }

    pub fn program(&self) -> &PathBuf {
        &self.program
    }

    /// The arguments that go before the command.
    pub fn leading(&self) -> &[OsString] {
        &self.leading
    }

    /// The variables added to the environment of the child.
    pub fn env(&self) -> &[(OsString, OsString)] {
        &self.env
    }

    /// The working folder given with [`Self::with_working_dir`], if any.
    pub fn working_dir(&self) -> Option<&PathBuf> {
        self.working_dir.as_ref()
    }

    pub fn timeout(&self) -> Duration {
        self.timeout
    }

    /// `gvsd --version`: the line it prints (`gvsd <version>`), to check that the CLI runs.
    pub fn version(&self) -> Result<String, CallError> {
        let ran = self.run(&[OsString::from("--version")])?;
        match ran.status.code() {
            Some(0) => Ok(String::from_utf8_lossy(&ran.stdout).trim().to_string()),
            code => Err(CallError::ExitCode {
                code,
                stderr: ran.stderr,
            }),
        }
    }

    /// The arguments of a call: the command, `--json`, `--via gvsd-app`, `--repo` if it acts as one, the other
    /// `options` (each one word: `--person`, `--reason=<text>`) and then `--` and the `positionals`.
    pub fn arguments(
        command: &[&str],
        repo: Option<&str>,
        options: &[String],
        positionals: &[&str],
    ) -> Vec<OsString> {
        Self::arguments_with(command, repo, options, positionals, true)
    }

    /// As [`Self::arguments`]; `via` false leaves `--via` out (`init` does not take it).
    fn arguments_with(
        command: &[&str],
        repo: Option<&str>,
        options: &[String],
        positionals: &[&str],
        via: bool,
    ) -> Vec<OsString> {
        let mut args: Vec<OsString> = command.iter().map(OsString::from).collect();
        args.push("--json".into());
        if via {
            args.extend(["--via", VIA].map(OsString::from));
        }
        if let Some(repo) = repo {
            args.extend(["--repo", repo].map(OsString::from));
        }
        args.extend(options.iter().map(OsString::from));
        if !positionals.is_empty() {
            args.push("--".into());
            args.extend(positionals.iter().map(OsString::from));
        }
        args
    }

    /// Runs one command and reads its document, which must be of `kind` when given (the answer of a write has none).
    pub fn call<T: DeserializeOwned>(
        &self,
        command: &[&str],
        repo: Option<&str>,
        options: &[String],
        positionals: &[&str],
        kind: Option<&str>,
    ) -> Result<T, CallError> {
        self.call_with(command, repo, options, positionals, kind, true)
    }

    fn call_with<T: DeserializeOwned>(
        &self,
        command: &[&str],
        repo: Option<&str>,
        options: &[String],
        positionals: &[&str],
        kind: Option<&str>,
        via: bool,
    ) -> Result<T, CallError> {
        let args = Self::arguments_with(command, repo, options, positionals, via);
        let ran = self.run(&args)?;
        match ran.status.code() {
            Some(0) => read_document(&ran.stdout, kind).map_err(|error| CallError::BadOutput {
                error,
                stderr: ran.stderr,
            }),
            Some(1) => match serde_json::from_slice::<ErrorAnswer>(&ran.stdout) {
                Ok(answer) => Err(CallError::Cli(answer.error)),
                Err(error) => Err(CallError::BadOutput {
                    error: error.to_string(),
                    stderr: ran.stderr,
                }),
            },
            code => Err(CallError::ExitCode {
                code,
                stderr: ran.stderr,
            }),
        }
    }

    fn run(&self, args: &[OsString]) -> Result<Ran, CallError> {
        let mut command = Command::new(&self.program);
        command
            .args(&self.leading)
            .args(args)
            .envs(self.env.iter().map(|(name, value)| (name, value)))
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            // Not where the app was opened: gvsd reads the `origin` of its folder (data repo, waits).
            .current_dir(self.working_dir.clone().unwrap_or_else(std::env::temp_dir));
        // Its own process group, so a timeout reaches gvsd and whatever it started in that group.
        own_group(&mut command);
        no_window(&mut command);
        let mut child = command.spawn().map_err(|error| CallError::NotStarted {
            program: self.program.display().to_string(),
            error: error.to_string(),
        })?;
        let mut stdout = child.stdout.take().expect("stdout is piped");
        let out = thread::spawn(move || {
            let mut bytes = Vec::new();
            // A read error leaves what was read: the JSON check reports it.
            let _ = stdout.read_to_end(&mut bytes);
            bytes
        });
        let tail = Arc::new(Mutex::new(Vec::new()));
        let err = child.stderr.take().map(|stderr| {
            let tail = Arc::clone(&tail);
            thread::spawn(move || keep_tail(stderr, &tail))
        });

        let status = match wait_until(&mut child, Instant::now() + self.timeout) {
            Some(status) => status,
            None => {
                kill(&mut child);
                // The readers are not joined: a grandchild that escaped the group could keep the pipes open.
                return Err(CallError::Timeout {
                    limit: self.timeout,
                    stderr: tail_text(&tail),
                });
            }
        };
        let stdout = out.join().unwrap_or_default();
        if let Some(err) = err {
            let _ = err.join();
        }
        Ok(Ran {
            status,
            stdout,
            stderr: tail_text(&tail),
        })
    }
}

impl Default for Launcher {
    fn default() -> Self {
        Self::from_env()
    }
}

impl Gvsd for Launcher {
    fn repo_list(&self) -> Result<Repos, CallError> {
        self.call(&["repo", "list"], None, &[], &[], Some(REPOS))
    }

    fn inbox(&self, repo: &str) -> Result<Inbox, CallError> {
        self.call(&["inbox"], Some(repo), &[], &[], Some(INBOX))
    }

    fn inboxes(&self) -> Result<Inboxes, CallError> {
        self.call(&["inbox"], None, &["--all".into()], &[], Some(INBOXES))
    }

    fn list(&self, filters: &ListFilters) -> Result<MessageList, CallError> {
        let mut options = Vec::new();
        for (option, value) in [
            ("--channel", &filters.channel),
            ("--status", &filters.status),
            ("--from", &filters.from),
            ("--to", &filters.to),
        ] {
            if let Some(value) = value {
                options.push(format!("{option}={value}"));
            }
        }
        if filters.all {
            options.push("--all".into());
        }
        self.call(&["list"], None, &options, &[], Some(LIST))
    }

    fn show(&self, id: &str) -> Result<Message, CallError> {
        self.call(&["show"], None, &[], &[id], Some(MESSAGE))
    }

    fn ack(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError> {
        self.call(&["ack"], Some(repo), &[], &[id], None)
    }

    fn accept(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError> {
        self.call(&["accept"], Some(repo), &[PERSON.into()], &[id], None)
    }

    fn reject(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        let options = with_reason(vec![PERSON.into()], reason);
        self.call(&["reject"], Some(repo), &options, &[id], None)
    }

    fn close(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        let options = with_reason(Vec::new(), reason);
        self.call(&["close"], Some(repo), &options, &[id], None)
    }

    fn withdraw(
        &self,
        repo: &str,
        id: &str,
        reason: Option<&str>,
    ) -> Result<WriteAnswer, CallError> {
        let options = with_reason(Vec::new(), reason);
        self.call(&["withdraw"], Some(repo), &options, &[id], None)
    }

    fn reply(&self, repo: &str, id: &str, text: &str) -> Result<WriteAnswer, CallError> {
        self.call(&["reply"], Some(repo), &[], &[id, text], None)
    }

    fn agree(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        let options = with_reason(vec![PERSON.into()], reason);
        self.call(&["agree"], Some(repo), &options, &[id], None)
    }

    fn object(&self, repo: &str, id: &str, reason: &str) -> Result<WriteAnswer, CallError> {
        let options = with_reason(vec![PERSON.into()], Some(reason));
        self.call(&["object"], Some(repo), &options, &[id], None)
    }

    fn init(&self, data: &str, create: bool) -> Result<Init, CallError> {
        let mut options = vec![format!("--data={data}")];
        if create {
            options.push("--create".into());
        }
        self.call_with(&["init"], None, &options, &[], None, false)
    }
}

const PERSON: &str = "--person";
const REPOS: &str = "gvsd.repos/1";
const INBOX: &str = "gvsd.inbox/1";
const INBOXES: &str = "gvsd.inboxes/1";
const LIST: &str = "gvsd.list/1";
const MESSAGE: &str = "gvsd.message/1";

/// `CREATE_NO_WINDOW`: a child of a program without console opens no black window.
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Makes `command` start without a console window on Windows; nothing elsewhere. Every child of the app (Python,
/// git, `gh`) goes through it.
pub fn no_window(command: &mut Command) -> &mut Command {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command
}

/// Puts the child of `command` in a process group of its own on Unix, so [`kill_group`] reaches whatever it starts
/// in that group; nothing elsewhere.
pub fn own_group(command: &mut Command) -> &mut Command {
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        command.process_group(0);
    }
    command
}

/// Kills `child` and what it started, and reaps it. On Unix, `SIGKILL` to its group (started with [`own_group`]).
/// On Windows, `taskkill /T /F` on its tree, while the child still lives (`py -3` waiting for its `python.exe`);
/// then the child itself, in case `taskkill` could not run.
pub fn kill_group(child: &mut Child) {
    #[cfg(unix)]
    signal_group(child, "-KILL");
    #[cfg(windows)]
    kill_tree(child);
    let _ = child.kill();
    let _ = child.wait();
}

/// `taskkill /T /F /PID <pid>` from the system folder (never one found in the PATH or the working folder).
#[cfg(windows)]
fn kill_tree(child: &Child) {
    let root = std::env::var_os("SystemRoot").unwrap_or_else(|| OsString::from(r"C:\Windows"));
    let taskkill = PathBuf::from(root).join("System32").join("taskkill.exe");
    let mut command = Command::new(taskkill);
    command
        .args(["/T", "/F", "/PID", &child.id().to_string()])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    no_window(&mut command);
    let _ = command.status();
}

/// What a finished process left.
struct Ran {
    status: ExitStatus,
    stdout: Vec<u8>,
    stderr: String,
}

/// `--reason=<text>` in one word: a reason that starts with `-` stays its value.
fn with_reason(mut options: Vec<String>, reason: Option<&str>) -> Vec<String> {
    if let Some(reason) = reason {
        options.push(format!("--reason={reason}"));
    }
    options
}

/// The document of `stdout`, after checking its `kind` (a newer contract is not read as this one).
fn read_document<T: DeserializeOwned>(stdout: &[u8], kind: Option<&str>) -> Result<T, String> {
    #[derive(serde::Deserialize)]
    struct Kind {
        kind: Option<serde_json::Value>,
    }
    if let Some(expected) = kind {
        let found = serde_json::from_slice::<Kind>(stdout)
            .map_err(|error| format!("invalid JSON: {error}"))?
            .kind;
        if found.as_ref().and_then(|kind| kind.as_str()) != Some(expected) {
            let found = found.map_or_else(|| "none".to_string(), |kind| kind.to_string());
            return Err(format!("expected kind {expected}, got {found}"));
        }
    }
    serde_json::from_slice(stdout).map_err(|error| format!("invalid JSON: {error}"))
}

/// Waits for the child until `deadline`; `None` if it is still running then.
fn wait_until(child: &mut Child, deadline: Instant) -> Option<ExitStatus> {
    loop {
        match child.try_wait() {
            Ok(Some(status)) => return Some(status),
            Ok(None) if Instant::now() >= deadline => return None,
            Ok(None) => thread::sleep(POLL),
            // It cannot be waited for: treat it as one that does not end.
            Err(_) => return None,
        }
    }
}

/// Ends a call past its limit. On Unix, `SIGINT` to its group first: gvsd gets a `KeyboardInterrupt` and kills the
/// git processes it started in sessions of their own, which no signal to the group reaches (a `SIGKILL` would leave
/// them running). After `INTERRUPT_GRACE`, or as soon as gvsd ends, `SIGKILL` to the group for what is left.
/// A gvsd started with `SIGINT` ignored gets no `KeyboardInterrupt`: then only the `SIGKILL` arrives.
fn kill(child: &mut Child) {
    #[cfg(unix)]
    {
        signal_group(child, "-INT");
        let _ = wait_until(child, Instant::now() + INTERRUPT_GRACE);
    }
    kill_group(child);
}

/// Sends `signal` to the process group of the child (no libc: the `kill` of the system, `-pid` is the group).
#[cfg(unix)]
fn signal_group(child: &Child, signal: &str) {
    let _ = Command::new("kill")
        .args([signal, "--", &format!("-{}", child.id())])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
}

/// Reads `stderr` to the end, keeping only its last `STDERR_TAIL` bytes in `tail`.
fn keep_tail(mut stderr: impl Read, tail: &Mutex<Vec<u8>>) {
    let mut buffer = [0u8; 1024];
    loop {
        match stderr.read(&mut buffer) {
            Ok(0) | Err(_) => return,
            Ok(read) => {
                let mut kept = tail.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
                kept.extend_from_slice(&buffer[..read]);
                if kept.len() > STDERR_TAIL {
                    let extra = kept.len() - STDERR_TAIL;
                    kept.drain(..extra);
                }
            }
        }
    }
}

fn tail_text(tail: &Mutex<Vec<u8>>) -> String {
    let kept = tail.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
    String::from_utf8_lossy(&kept).into_owned()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_call_carries_json_and_via_and_the_repo_when_it_acts() {
        let args = Launcher::arguments(
            &["reject"],
            Some("acme/gart"),
            &["--person".into()],
            &["P-000001"],
        );
        let expected = [
            "reject",
            "--json",
            "--via",
            "gvsd-app",
            "--repo",
            "acme/gart",
            "--person",
            "--",
            "P-000001",
        ];
        assert_eq!(args, expected.map(OsString::from));
        assert_eq!(
            Launcher::arguments(&["repo", "list"], None, &[], &[]),
            ["repo", "list", "--json", "--via", "gvsd-app"].map(OsString::from)
        );
    }

    #[test]
    fn the_tail_of_stderr_keeps_only_its_last_bytes() {
        let tail = Mutex::new(Vec::new());
        let text = format!("{}END", "x".repeat(STDERR_TAIL * 2));
        keep_tail(text.as_bytes(), &tail);
        let kept = tail_text(&tail);
        assert_eq!(kept.len(), STDERR_TAIL);
        assert!(kept.ends_with("END"));
    }

    #[test]
    fn a_cli_error_shows_its_code_reason_and_message() {
        let error = CallError::Cli(CliError {
            code: "not_allowed".into(),
            message: "No".into(),
            reason: Some("wrong_repo".into()),
        });
        assert_eq!(error.code(), "not_allowed");
        assert_eq!(error.to_string(), "not_allowed (wrong_repo): No");
        assert_eq!(error.stderr(), None);
    }
}
