//! Runs `gvsd … --json` (h5-app.md §Llamar a `gvsd`): one blocking call per command, with a time limit.
//!
//! No async runtime: the UI calls this from a thread (`blocking::unblock`). Every call carries `--json` and
//! `--via gvsd-app`, and `--repo` when the command acts as a repo (the app does not run inside one).
use std::ffi::OsString;
use std::fmt;
use std::io::Read;
use std::path::PathBuf;
use std::process::{Child, Command, ExitStatus, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::de::DeserializeOwned;

use crate::contract::{Inbox, Message, MessageList, Repos, WriteAnswer};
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
    timeout: Duration,
}

impl Launcher {
    /// Runs `program` with the default time limit.
    pub fn new(program: impl Into<PathBuf>) -> Self {
        Self {
            program: program.into(),
            timeout: DEFAULT_TIMEOUT,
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

    pub fn program(&self) -> &PathBuf {
        &self.program
    }

    pub fn timeout(&self) -> Duration {
        self.timeout
    }

    /// The arguments of a call: the command, then `--json`, `--via gvsd-app` and `--repo` if it acts as one.
    pub fn arguments(command: &[&str], repo: Option<&str>) -> Vec<OsString> {
        let mut args: Vec<OsString> = command.iter().map(OsString::from).collect();
        args.extend(["--json", "--via", VIA].map(OsString::from));
        if let Some(repo) = repo {
            args.extend(["--repo", repo].map(OsString::from));
        }
        args
    }

    /// Runs one command and reads its document.
    pub fn call<T: DeserializeOwned>(
        &self,
        command: &[&str],
        repo: Option<&str>,
    ) -> Result<T, CallError> {
        let ran = self.run(&Self::arguments(command, repo))?;
        match ran.status.code() {
            Some(0) => serde_json::from_slice(&ran.stdout).map_err(|error| CallError::BadOutput {
                error: error.to_string(),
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
            .args(args)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(unix)]
        {
            // Its own process group, so a timeout also ends the git processes it started.
            use std::os::unix::process::CommandExt;
            command.process_group(0);
        }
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
        self.call(&["repo", "list"], None)
    }

    fn inbox(&self, repo: &str) -> Result<Inbox, CallError> {
        self.call(&["inbox"], Some(repo))
    }

    fn list(&self, filters: &ListFilters) -> Result<MessageList, CallError> {
        let mut command = vec!["list"];
        for (option, value) in [
            ("--channel", &filters.channel),
            ("--status", &filters.status),
            ("--from", &filters.from),
            ("--to", &filters.to),
        ] {
            if let Some(value) = value {
                command.extend([option, value.as_str()]);
            }
        }
        if filters.all {
            command.push("--all");
        }
        self.call(&command, None)
    }

    fn show(&self, id: &str) -> Result<Message, CallError> {
        self.call(&["show", id], None)
    }

    fn ack(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError> {
        self.call(&["ack", id], Some(repo))
    }

    fn accept(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError> {
        self.call(&["accept", id, "--person"], Some(repo))
    }

    fn reject(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        self.call(
            &with_reason(&["reject", id, "--person"], reason),
            Some(repo),
        )
    }

    fn close(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        self.call(&with_reason(&["close", id], reason), Some(repo))
    }

    fn withdraw(
        &self,
        repo: &str,
        id: &str,
        reason: Option<&str>,
    ) -> Result<WriteAnswer, CallError> {
        self.call(&with_reason(&["withdraw", id], reason), Some(repo))
    }

    fn reply(&self, repo: &str, id: &str, text: &str) -> Result<WriteAnswer, CallError> {
        self.call(&["reply", id, text], Some(repo))
    }
}

/// What a finished process left.
struct Ran {
    status: ExitStatus,
    stdout: Vec<u8>,
    stderr: String,
}

fn with_reason<'a>(command: &[&'a str], reason: Option<&'a str>) -> Vec<&'a str> {
    let mut command = command.to_vec();
    if let Some(reason) = reason {
        command.extend(["--reason", reason]);
    }
    command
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

/// Kills the child and, on Unix, its process group.
fn kill(child: &mut Child) {
    #[cfg(unix)]
    {
        // No libc: the `kill` of the system ends the whole group (`-pid`).
        let _ = Command::new("kill")
            .args(["-KILL", "--", &format!("-{}", child.id())])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
    let _ = child.kill();
    let _ = child.wait();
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
        let args = Launcher::arguments(&["ack", "P-000001"], Some("acme/gart"));
        let expected = [
            "ack",
            "P-000001",
            "--json",
            "--via",
            "gvsd-app",
            "--repo",
            "acme/gart",
        ];
        assert_eq!(args, expected.map(OsString::from));
        assert_eq!(
            Launcher::arguments(&["repo", "list"], None),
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
