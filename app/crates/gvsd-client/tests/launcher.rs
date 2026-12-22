//! The launcher against a fake `gvsd`: a shell script in a folder of the test that writes its arguments to a file
//! and answers what the test asks. Unix only: Windows is H6.
#![cfg(unix)]

use std::fs;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::{Duration, Instant};

use gvsd_client::contract::Status;
use gvsd_client::{CallError, Gvsd, Launcher, ListFilters};

const WRITE: &str = r#"{"message":"01J0000000000000000000000A","short":"P-00000a","event":"accept","event_id":"01J0000000000000000000000B","status":"accepted","commit":"abc","attempts":1}"#;

/// The one executable script, written once before any test starts a process: a script written while another
/// thread forks keeps a write descriptor open in the child and cannot be run (`ETXTBSY`). Each fake is a symbolic
/// link to it in its own folder; the script writes its arguments there, one per line, and sources the `body` file
/// next to it (sourced, not run, so writing it races nothing).
fn script() -> &'static Path {
    static SCRIPT: OnceLock<PathBuf> = OnceLock::new();
    SCRIPT.get_or_init(|| {
        let folder = std::env::temp_dir().join(format!("gvsd-fake-{}", std::process::id()));
        let _ = fs::remove_dir_all(&folder);
        fs::create_dir_all(&folder).expect("the folder of the fakes");
        let script = folder.join("fake-gvsd");
        let text = "#!/bin/sh\nFOLDER=$(dirname \"$0\")\nprintf '%s\\n' \"$@\" > \"$FOLDER/args\"\npwd -P > \"$FOLDER/cwd\"\n. \"$FOLDER/body\"\n";
        fs::write(&script, text).expect("the script");
        fs::set_permissions(&script, fs::Permissions::from_mode(0o755)).expect("executable");
        script
    })
}

/// A fake `gvsd` in its own folder.
struct Fake {
    folder: PathBuf,
}

impl Fake {
    /// `body` is the rest of a POSIX shell script, run after the arguments are written.
    fn new(name: &str, body: &str) -> Self {
        let script = script();
        let folder = script.with_file_name(name);
        fs::create_dir_all(&folder).expect("the folder of the fake");
        fs::write(folder.join("body"), body).expect("the body");
        std::os::unix::fs::symlink(script, folder.join("gvsd")).expect("the link");
        Self { folder }
    }

    /// A fake that prints `stdout` and ends with `code`.
    fn answering(name: &str, stdout: &str, code: i32) -> Self {
        Self::new(name, &format!("cat <<'END'\n{stdout}\nEND\nexit {code}"))
    }

    fn launcher(&self) -> Launcher {
        Launcher::new(self.folder.join("gvsd")).with_timeout(Duration::from_secs(10))
    }

    fn cwd(&self) -> PathBuf {
        let text = fs::read_to_string(self.folder.join("cwd")).expect("the fake ran");
        PathBuf::from(text.trim_end())
    }

    fn args(&self) -> Vec<String> {
        let text = fs::read_to_string(self.folder.join("args")).expect("the fake ran");
        text.lines().map(String::from).collect()
    }
}

impl Drop for Fake {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.folder);
    }
}

fn fixture(name: &str) -> String {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests/fixtures")
        .join(name);
    fs::read_to_string(path).expect("a fixture")
}

/// A fake `python`: the same script, which also writes the `PYTHONPATH` it got.
fn python_fake(name: &str, stdout: &str) -> Fake {
    Fake::new(
        name,
        &format!(
            "printf '%s' \"$PYTHONPATH\" > \"$FOLDER/pythonpath\"\ncat <<'END'\n{stdout}\nEND"
        ),
    )
}

#[test]
fn a_program_with_leading_arguments_and_environment_runs_them_first() {
    let fake = python_fake("python", &fixture("repos.json"));
    let launcher = Launcher::with_program(
        fake.folder.join("gvsd"),
        vec!["-m".into(), "gvsd".into()],
        vec![("PYTHONPATH".into(), "/opt/gvsd/cli".into())],
    )
    .with_timeout(Duration::from_secs(10));
    launcher.repo_list().expect("the repos");
    assert_eq!(
        fake.args(),
        ["-m", "gvsd", "repo", "list", "--json", "--via", "gvsd-app"]
    );
    let seen = fs::read_to_string(fake.folder.join("pythonpath")).expect("it ran");
    assert_eq!(seen, "/opt/gvsd/cli");
}

#[test]
fn init_reads_its_fixture_and_takes_no_via() {
    let fake = Fake::answering("init-plain", &fixture("init.json"), 0);
    let init = fake
        .launcher()
        .init("/remote/data.git", false)
        .expect("init");
    assert_eq!(init.branch, "main");
    assert!(!init.created && init.stored);
    assert_eq!(init.private, None);
    assert_eq!(fake.args(), ["init", "--json", "--data=/remote/data.git"]);
}

#[test]
fn init_passes_create_only_when_asked() {
    let fake = Fake::answering("init-create", &fixture("init.json"), 0);
    fake.launcher().init("acme/data", true).expect("init");
    assert_eq!(
        fake.args(),
        ["init", "--json", "--data=acme/data", "--create"]
    );
}

#[test]
fn exit_zero_gives_the_document() {
    let fake = Fake::answering("zero", &fixture("repos.json"), 0);
    let repos = fake.launcher().repo_list().expect("the repos");
    assert_eq!(repos.repos.len(), 2);
    assert_eq!(fake.args(), ["repo", "list", "--json", "--via", "gvsd-app"]);
}

#[test]
fn exit_one_gives_the_cli_error_with_its_code_and_reason() {
    let fake = Fake::answering("refused", &fixture("error-not-allowed.json"), 1);
    let failed = fake
        .launcher()
        .accept("acme/galivelop-grun", "P-000001")
        .expect_err("refused");
    let CallError::Cli(error) = &failed else {
        panic!("a CLI error: {failed:?}");
    };
    assert_eq!(error.code, "not_allowed");
    assert_eq!(error.reason.as_deref(), Some("wrong_repo"));
    assert_eq!(failed.code(), "not_allowed");
}

#[test]
fn broken_json_is_an_error_of_the_app_with_the_tail_of_stderr() {
    let fake = Fake::new(
        "broken",
        "echo 'Traceback: boom' >&2\necho '{\"kind\":'\nexit 0",
    );
    let failed = fake.launcher().show("P-000001").expect_err("broken");
    assert!(
        matches!(&failed, CallError::BadOutput { error, stderr }
            if error.starts_with("invalid JSON") && stderr.contains("Traceback: boom")),
        "{failed:?}"
    );
    assert_eq!(failed.code(), "bad_output");
}

#[test]
fn a_document_of_another_kind_is_an_error_of_the_app() {
    let newer = fixture("list.json").replacen("gvsd.list/1", "gvsd.list/2", 1);
    let fake = Fake::answering("kind", &newer, 0);
    let failed = fake
        .launcher()
        .list(&ListFilters::default())
        .expect_err("another kind");
    assert!(
        matches!(&failed, CallError::BadOutput { error, .. }
            if error == "expected kind gvsd.list/1, got \"gvsd.list/2\""),
        "{failed:?}"
    );
}

#[test]
fn the_child_runs_outside_the_folder_of_the_app() {
    let fake = Fake::answering("cwd", &fixture("repos.json"), 0);
    fake.launcher().repo_list().expect("the repos");
    let ours = std::env::current_dir()
        .and_then(|dir| dir.canonicalize())
        .expect("the folder of the test");
    let temporary = std::env::temp_dir()
        .canonicalize()
        .expect("the temporary folder");
    assert_ne!(fake.cwd(), ours);
    assert_eq!(fake.cwd(), temporary);
}

#[test]
fn texts_that_start_with_a_dash_stay_texts() {
    let fake = Fake::answering("dash", WRITE, 0);
    let launcher = fake.launcher();
    launcher
        .reply("acme/gart", "P-00000a", "--help")
        .expect("replied");
    assert_eq!(
        fake.args(),
        [
            "reply",
            "--json",
            "--via",
            "gvsd-app",
            "--repo",
            "acme/gart",
            "--",
            "P-00000a",
            "--help"
        ]
    );
    launcher
        .withdraw("acme/gart", "-x", Some("-nope"))
        .expect("withdrawn");
    assert_eq!(
        fake.args(),
        [
            "withdraw",
            "--json",
            "--via",
            "gvsd-app",
            "--repo",
            "acme/gart",
            "--reason=-nope",
            "--",
            "-x"
        ]
    );
}

#[test]
fn exit_one_without_an_error_document_is_an_error_of_the_app() {
    let fake = Fake::new("one", "echo 'not json'\nexit 1");
    let failed = fake
        .launcher()
        .repo_list()
        .expect_err("not an error document");
    assert_eq!(failed.code(), "bad_output", "{failed:?}");
}

#[test]
fn a_missing_binary_does_not_start() {
    script(); // nothing forks while the script is being written
    let launcher = Launcher::new("/nonexistent/gvsd-for-the-test");
    let failed = launcher.repo_list().expect_err("no binary");
    assert!(
        matches!(&failed, CallError::NotStarted { program, error }
            if program == "/nonexistent/gvsd-for-the-test" && error.contains("No such file or directory")),
        "{failed:?}"
    );
    assert_eq!(failed.code(), "not_started");
}

#[test]
fn another_exit_code_is_an_error_of_the_app_with_the_tail_of_stderr() {
    let fake = Fake::new("other", "echo 'gvsd: crashed' >&2\nexit 3");
    let failed = fake.launcher().inbox("acme/gart").expect_err("code 3");
    assert_eq!(
        failed,
        CallError::ExitCode {
            code: Some(3),
            stderr: "gvsd: crashed\n".into()
        }
    );
}

#[test]
fn a_call_past_its_limit_is_interrupted_so_it_ends_its_children() {
    // Like `gvsd/git.py`: the child runs in a session of its own, out of reach of a signal to the group, and the
    // fake kills it on SIGINT (gvsd's `KeyboardInterrupt`). A plain SIGKILL to the group would leave it running.
    let fake = Fake::new(
        "slow",
        "setsid sleep 30 &\nCHILD=$!\necho $CHILD > \"$FOLDER/child\"\n\
         trap 'kill $CHILD; exit 130' INT\necho 'refreshing' >&2\nwait\necho '{}'",
    );
    let started = Instant::now();
    let failed = fake
        .launcher()
        .with_timeout(Duration::from_millis(2000))
        .list(&ListFilters::default())
        .expect_err("too slow");
    assert!(
        started.elapsed() < Duration::from_secs(10),
        "{:?}",
        started.elapsed()
    );
    assert!(
        matches!(&failed, CallError::Timeout { limit, stderr }
            if *limit == Duration::from_millis(2000) && stderr == "refreshing\n"),
        "{failed:?}"
    );
    assert_eq!(failed.code(), "timeout");
    let child = fs::read_to_string(fake.folder.join("child")).expect("the child started");
    let child = child.trim();
    let deadline = Instant::now() + Duration::from_secs(5);
    while alive(child) {
        assert!(
            Instant::now() < deadline,
            "the child {child} of the fake still runs"
        );
        std::thread::sleep(Duration::from_millis(20));
    }
}

/// Whether a process runs: it exists and is not a zombie waiting to be reaped (Linux `/proc`).
fn alive(pid: &str) -> bool {
    match fs::read_to_string(format!("/proc/{pid}/stat")) {
        Ok(stat) => !stat
            .rsplit_once(") ")
            .is_some_and(|(_, rest)| rest.starts_with('Z')),
        Err(_) => false,
    }
}

#[test]
fn the_writes_pass_the_repo_and_the_person() {
    let fake = Fake::answering("writes", WRITE, 0);
    let launcher = fake.launcher();
    let answer = launcher.accept("acme/gart", "P-00000a").expect("accepted");
    assert_eq!(answer.status, Status::Accepted);
    // The command, the common options, its own options, then `--` and the positionals.
    let expect = |command: &str, options: &[&str], positionals: &[&str]| -> Vec<String> {
        [
            command,
            "--json",
            "--via",
            "gvsd-app",
            "--repo",
            "acme/gart",
        ]
        .iter()
        .chain(options)
        .chain(&["--"])
        .chain(positionals)
        .map(|s| s.to_string())
        .collect()
    };
    assert_eq!(fake.args(), expect("accept", &["--person"], &["P-00000a"]));
    launcher
        .reject("acme/gart", "P-00000a", Some("Not now"))
        .expect("rejected");
    assert_eq!(
        fake.args(),
        expect("reject", &["--person", "--reason=Not now"], &["P-00000a"])
    );
    launcher
        .reject("acme/gart", "P-00000a", None)
        .expect("rejected");
    assert_eq!(fake.args(), expect("reject", &["--person"], &["P-00000a"]));
    launcher.ack("acme/gart", "P-00000a").expect("acked");
    assert_eq!(fake.args(), expect("ack", &[], &["P-00000a"]));
    launcher
        .close("acme/gart", "P-00000a", None)
        .expect("closed");
    assert_eq!(fake.args(), expect("close", &[], &["P-00000a"]));
    launcher
        .withdraw("acme/gart", "P-00000a", Some("Wrong repo"))
        .expect("withdrawn");
    assert_eq!(
        fake.args(),
        expect("withdraw", &["--reason=Wrong repo"], &["P-00000a"])
    );
    launcher
        .agree("acme/gart", "C-00000a", Some("Fine"))
        .expect("agreed");
    assert_eq!(
        fake.args(),
        expect("agree", &["--person", "--reason=Fine"], &["C-00000a"])
    );
    launcher
        .agree("acme/gart", "C-00000a", None)
        .expect("agreed");
    assert_eq!(fake.args(), expect("agree", &["--person"], &["C-00000a"]));
    launcher
        .object("acme/gart", "C-00000a", "Reads pid")
        .expect("objected");
    assert_eq!(
        fake.args(),
        expect("object", &["--person", "--reason=Reads pid"], &["C-00000a"])
    );
    launcher
        .reply("acme/gart", "P-00000a", "A reply with spaces")
        .expect("replied");
    assert_eq!(
        fake.args(),
        expect("reply", &[], &["P-00000a", "A reply with spaces"])
    );
}

#[test]
fn the_reads_pass_their_filters_and_no_repo_when_they_do_not_act() {
    let fake = Fake::answering("reads", &fixture("list.json"), 0);
    let filters = ListFilters {
        channel: Some("request".into()),
        status: Some("seen".into()),
        from: Some("grun".into()),
        to: Some("gart".into()),
        all: true,
    };
    fake.launcher().list(&filters).expect("the list");
    assert_eq!(
        fake.args(),
        [
            "list",
            "--json",
            "--via",
            "gvsd-app",
            "--channel=request",
            "--status=seen",
            "--from=grun",
            "--to=gart",
            "--all"
        ]
    );
    let fake = Fake::answering("show", &fixture("show.json"), 0);
    fake.launcher().show("P-000001").expect("the message");
    assert_eq!(
        fake.args(),
        ["show", "--json", "--via", "gvsd-app", "--", "P-000001"]
    );
    let fake = Fake::answering("inbox", &fixture("inbox.json"), 0);
    fake.launcher().inbox("acme/gart").expect("the inbox");
    assert_eq!(
        fake.args(),
        [
            "inbox",
            "--json",
            "--via",
            "gvsd-app",
            "--repo",
            "acme/gart"
        ]
    );
}

/// A `gvsd.inboxes/1` made by hand, with one `gvsd.inbox/1` per element of `inboxes` and `extra` members.
fn inboxes(inboxes: &[String], extra: &str) -> String {
    format!(
        r#"{{"kind":"gvsd.inboxes/1","at":"2000-01-01T00:00:00.000Z","inboxes":[{}]{extra}}}"#,
        inboxes.join(",")
    )
}

#[test]
fn all_the_inboxes_come_in_one_call_without_a_repo() {
    let first = fixture("inbox.json");
    let second = r#"{"kind":"gvsd.inbox/1","repo":"acme/galivelop-grun","at":"2000-01-01T00:00:00.000Z","items":[]}"#;
    let fake = Fake::answering("all", &inboxes(&[first, second.into()], ""), 0);
    let all = fake.launcher().inboxes().expect("the inboxes");
    assert_eq!(
        fake.args(),
        ["inbox", "--json", "--via", "gvsd-app", "--all"]
    );
    let repos: Vec<(&str, usize)> = all
        .inboxes
        .iter()
        .map(|inbox| (inbox.repo.as_str(), inbox.items.len()))
        .collect();
    assert_eq!(repos, [("acme/gart", 2), ("acme/galivelop-grun", 0)]);
    assert_eq!((all.stale, all.synced), (false, None));
}

#[test]
fn no_repos_give_no_inboxes() {
    let fake = Fake::answering("all-empty", &inboxes(&[], ""), 0);
    let all = fake.launcher().inboxes().expect("the inboxes");
    assert_eq!(all.inboxes, []);
}

#[test]
fn stale_inboxes_say_when_they_were_up_to_date() {
    let stale = r#","stale":true,"synced":"1999-12-31T00:00:00.000Z""#;
    let inbox =
        format!(r#"{{"kind":"gvsd.inbox/1","repo":"acme/gart","at":"t","items":[]{stale}}}"#);
    // A member of a newer CLI is ignored.
    let document = inboxes(&[inbox], &format!(r#"{stale},"newer":1"#));
    let fake = Fake::answering("all-stale", &document, 0);
    let all = fake.launcher().inboxes().expect("the inboxes");
    assert!(all.stale && all.inboxes[0].stale);
    assert_eq!(all.synced.as_deref(), Some("1999-12-31T00:00:00.000Z"));
    assert_eq!(all.inboxes[0].synced, all.synced);
}

#[test]
fn inboxes_of_another_kind_are_an_error_of_the_app() {
    let newer = inboxes(&[], "").replacen("gvsd.inboxes/1", "gvsd.inboxes/2", 1);
    let fake = Fake::answering("all-kind", &newer, 0);
    let failed = fake.launcher().inboxes().expect_err("another kind");
    assert!(
        matches!(&failed, CallError::BadOutput { error, .. }
            if error == "expected kind gvsd.inboxes/1, got \"gvsd.inboxes/2\""),
        "{failed:?}"
    );
}

#[test]
fn a_gvsd_without_all_refuses_it_with_its_usage() {
    // What a `gvsd` older than `inbox --all` prints.
    let old = r#"{"error": {"code": "usage", "message": "unrecognized arguments: --all (usage: gvsd [-h] [--version] command ...)"}}"#;
    let fake = Fake::answering("all-old", old, 1);
    let failed = fake.launcher().inboxes().expect_err("unknown option");
    assert_eq!(failed.code(), "usage");
    assert!(
        failed
            .to_string()
            .starts_with("usage: unrecognized arguments: --all"),
        "{failed}"
    );
}

#[test]
fn the_binary_comes_from_gvsd_bin_or_the_path() {
    let given = Launcher::from_variable(Some("/opt/gvsd/bin/gvsd".into()));
    assert_eq!(given.program(), Path::new("/opt/gvsd/bin/gvsd"));
    assert_eq!(given.timeout(), Duration::from_secs(90));
    for unset in [None, Some("".into())] {
        assert_eq!(Launcher::from_variable(unset).program(), Path::new("gvsd"));
    }
}
