use gvsd_client::{kill_group, no_window, own_group};
use std::ffi::OsString;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

use crate::home::Os;

pub const PROBE_CODE: &str = "import sys; print(sys.version_info[:2] >= (3, 10), '%d.%d' % sys.version_info[:2], sys.executable)";

/// A program to try, with the arguments before the probe code (`py` `-3`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Candidate {
    pub program: OsString,
    pub args: Vec<OsString>,
}

impl Candidate {
    pub fn new(program: impl Into<OsString>, args: &[&str]) -> Self {
        Self {
            program: program.into(),
            args: args.iter().map(OsString::from).collect(),
        }
    }
}

/// Linux: `python3`. Windows, in order: `py -3`, `python`, `python3`.
pub fn python_candidates(os: Os) -> Vec<Candidate> {
    match os {
        Os::Linux => vec![Candidate::new("python3", &[])],
        Os::Windows => vec![
            Candidate::new("py", &["-3"]),
            Candidate::new("python", &[]),
            Candidate::new("python3", &[]),
        ],
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum PythonCheck {
    /// Absolute `sys.executable` and `major.minor`.
    Found {
        executable: PathBuf,
        version: String,
    },
    /// Something answered, but older than 3.10 (the first one that did).
    TooOld {
        version: String,
    },
    NotFound,
}

/// Runs `command` with `timeout`, killing it and what it started past that (`py -3` leaves a `python.exe`, a shell
/// wrapper its child). `None` if it did not start, hung or failed.
pub fn run_probe(mut command: Command, timeout: Duration) -> Option<String> {
    own_group(&mut command);
    no_window(&mut command);
    command
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    let mut child = command.spawn().ok()?;
    let mut stdout = child.stdout.take()?;
    let (sender, receiver) = mpsc::channel();
    // Detached on a timeout: a grandchild holding the pipe must not hold us.
    thread::spawn(move || {
        let mut bytes = Vec::new();
        let _ = stdout.read_to_end(&mut bytes);
        let _ = sender.send(bytes);
    });
    let start = Instant::now();
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) if start.elapsed() < timeout => thread::sleep(Duration::from_millis(10)),
            _ => {
                kill_group(&mut child);
                return None;
            }
        }
    };
    let bytes = receiver.recv_timeout(Duration::from_secs(2)).ok()?;
    status
        .success()
        .then(|| String::from_utf8_lossy(&bytes).into_owned())
}

/// `True|False <major.minor> <absolute executable>`; anything else is garbage.
fn parse(text: &str) -> Option<(bool, String, PathBuf)> {
    let mut parts = text.trim().splitn(3, ' ');
    let ok = match parts.next()? {
        "True" => true,
        "False" => false,
        _ => return None,
    };
    let version = parts.next()?;
    let (major, minor) = version.split_once('.')?;
    major.parse::<u32>().ok()?;
    minor.parse::<u32>().ok()?;
    let executable = PathBuf::from(parts.next()?.trim());
    executable
        .is_absolute()
        .then(|| (ok, version.to_string(), executable))
}

/// The folder the Python probe runs from: the user's home; without one, the folder of the app (`exe`), else the
/// root. Never the temporary folder, where anyone can leave a file.
pub fn probe_dir(home: Option<PathBuf>, exe: Option<&Path>) -> PathBuf {
    home.filter(|dir| dir.is_absolute())
        .or_else(|| exe.and_then(Path::parent).map(Path::to_path_buf))
        .unwrap_or_else(|| PathBuf::from("/"))
}

/// Accepts the first candidate that answers True within `timeout`. Each one runs from `working_dir`, a folder of the
/// user (their home), never a shared one: `-c` puts the working folder first in `sys.path`. It prints in UTF-8
/// (`PYTHONIOENCODING`): on Windows, Python 3.10 and 3.11 write a pipe in the ANSI code page, and a path with `é`
/// would come back broken.
pub fn find_python(candidates: &[Candidate], timeout: Duration, working_dir: &Path) -> PythonCheck {
    let mut old = None;
    for candidate in candidates {
        let mut command = Command::new(&candidate.program);
        command
            .args(&candidate.args)
            .arg("-c")
            .arg(PROBE_CODE)
            .env("PYTHONIOENCODING", "utf-8")
            .current_dir(working_dir);
        let Some((ok, version, executable)) =
            run_probe(command, timeout).and_then(|text| parse(&text))
        else {
            continue;
        };
        if ok {
            return PythonCheck::Found {
                executable,
                version,
            };
        }
        old.get_or_insert(version);
    }
    old.map_or(PythonCheck::NotFound, |version| PythonCheck::TooOld {
        version,
    })
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum GitCheck {
    Found { version: String },
    NotFound,
}

/// `<program> --version` (the program is `git`; a parameter so tests use a fake).
pub fn find_git(program: impl Into<OsString>, timeout: Duration) -> GitCheck {
    let mut command = Command::new(program.into());
    command.arg("--version");
    match run_probe(command, timeout).map(|text| text.trim().to_string()) {
        Some(version) if !version.is_empty() => GitCheck::Found { version },
        _ => GitCheck::NotFound,
    }
}
