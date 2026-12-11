//! Edge cases of the report of the start:
//! - a copy whose cleanup left something behind: the CLI row warns and names it; clean: ✓.
//! - GVSD_BIN as a bare name: looked up in the PATH of the facts, not in the one of the process.
//! - Linux: a launcher of ours that no longer answers is not offered; one that answers is, and so is a foreign `gvsd`.
//! - Windows: our launchers are never run, only their targets looked for; no `.cmd` is asked its version.
//! - `gvsd` of the PATH: its child gets no relative or empty PATH entry.

use std::fs;
use std::path::PathBuf;

use gvsd_app::setup::{
    Choice, CliFact, Facts, Mark, PathFact, absolute_entries, client, initial_client, report,
};
use gvsd_setup::{GitCheck, Os, PythonCheck};

fn temp(name: &str) -> PathBuf {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("setup-report-{}-{name}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    dir
}

fn facts() -> Facts {
    Facts {
        os: Os::Linux,
        bin: None,
        python: PythonCheck::Found {
            executable: PathBuf::from("/usr/bin/python3"),
            version: "3.12".into(),
        },
        git: GitCheck::Found {
            version: "git version 2.45".into(),
        },
        cli: CliFact::Copied {
            dir: PathBuf::from("/h/cli/1"),
            warnings: Vec::new(),
        },
        path: PathFact::NoCopy,
        path_var: None,
        pathext: None,
        on_path: None,
        appimage: false,
    }
}

#[test]
fn what_the_cleanup_left_is_shown() {
    let mut facts = facts();
    assert_eq!(report(&facts).rows[2].mark, Mark::Ok);
    facts.cli = CliFact::Copied {
        dir: PathBuf::from("/h/cli/1"),
        warnings: vec!["/h/cli/0: busy".into(), "/h/cli/x: denied".into()],
    };
    let row = &report(&facts).rows[2];
    assert_eq!(row.mark, Mark::Warn);
    assert_eq!(
        row.how.as_deref(),
        Some("no se pudieron borrar restos de otras versiones:\n/h/cli/0: busy\n/h/cli/x: denied")
    );
    assert!(!report(&facts).missing());
}

#[test]
fn a_bare_gvsd_bin_is_looked_up_in_the_path_of_the_facts() {
    let dir = temp("bin");
    fs::write(dir.join("gvsd-from-facts"), "").unwrap();
    let mut facts = facts();
    facts.bin = Some(PathBuf::from("gvsd-from-facts"));
    assert_eq!(report(&facts).rows[2].mark, Mark::Fail);
    facts.path_var = Some(dir.into_os_string());
    assert_eq!(report(&facts).rows[2].mark, Mark::Ok);
    // The client does not search relative entries: `src/lib.rs` of this crate is not a `gvsd` found.
    facts.bin = Some(PathBuf::from("lib.rs"));
    facts.path_var = Some("src".into());
    assert_eq!(report(&facts).rows[2].mark, Mark::Fail);
}

#[cfg(unix)]
#[test]
fn a_broken_launcher_of_ours_is_not_offered() {
    use gvsd_app::setup::usable;
    use gvsd_setup::LAUNCHER_MARK;
    use std::os::unix::fs::PermissionsExt;

    let dir = temp("usable");
    let script = |name: &str, body: String| {
        let path = dir.join(name);
        fs::write(&path, format!("#!/bin/sh\n{body}\n")).unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o755)).unwrap();
        path
    };
    let broken = script("broken", format!("# {LAUNCHER_MARK}\nexit 127"));
    let working = script("working", format!("# {LAUNCHER_MARK}\necho 'gvsd 1.0'"));
    let foreign = script("foreign", "exit 1".into());
    assert_eq!(usable(Some(broken), Os::Linux), None);
    assert_eq!(usable(Some(working.clone()), Os::Linux), Some(working));
    assert_eq!(usable(Some(foreign.clone()), Os::Linux), Some(foreign));
}

#[cfg(unix)]
#[test]
fn windows_looks_for_the_targets_of_our_launchers_without_running_them() {
    use gvsd_app::setup::{usable, version_of};
    use gvsd_setup::{cmd_launcher, sh_launcher};
    use std::os::unix::fs::PermissionsExt;

    let dir = temp("targets").join("a 'b");
    let cli = dir.join("cli");
    fs::create_dir_all(cli.join("gvsd")).unwrap();
    fs::write(cli.join("gvsd/__init__.py"), "").unwrap();
    let python = dir.join("python.exe");
    fs::write(&python, "").unwrap();
    let none = |_: &str| None;
    let write = |name: &str, text: String| {
        let path = dir.join(name);
        fs::write(&path, text).unwrap();
        path
    };
    for (name, text) in [
        ("gvsd.cmd", cmd_launcher(&python, &cli, &none)),
        ("gvsd", sh_launcher(&python, &cli, Os::Windows)),
    ] {
        let path = write(name, text);
        assert_eq!(
            usable(Some(path.clone()), Os::Windows),
            Some(path),
            "{name}"
        );
    }
    let gone = dir.join("gone");
    for (python, cli) in [(&gone, &cli), (&python, &gone)] {
        let cmd = write("gvsd.cmd", cmd_launcher(python, cli, &none));
        assert_eq!(usable(Some(cmd), Os::Windows), None);
        let sh = write("gvsd", sh_launcher(python, cli, Os::Windows));
        assert_eq!(usable(Some(sh), Os::Windows), None);
    }
    // It would answer if it were run.
    let batch = write("other.cmd", "#!/bin/sh\necho 'gvsd 1.0'\n".into());
    fs::set_permissions(&batch, fs::Permissions::from_mode(0o755)).unwrap();
    assert_eq!(version_of(&batch, Os::Windows), None);
}

#[test]
fn the_gvsd_of_the_path_gets_no_relative_entry() {
    let absolute = std::env::current_dir().unwrap();
    let mixed = std::env::join_paths([
        PathBuf::from("."),
        absolute.clone(),
        PathBuf::new(),
        PathBuf::from("bin"),
    ])
    .unwrap();
    assert_eq!(absolute_entries(&mixed), absolute.into_os_string());
    assert!(!absolute_entries(".".as_ref()).is_empty());
    let launcher = client(&Choice::Path);
    let (_, path) = launcher
        .env()
        .iter()
        .find(|(name, _)| name == "PATH")
        .expect("PATH for the child");
    assert!(std::env::split_paths(path).all(|entry| entry.is_absolute()));
}

#[test]
fn the_client_before_the_start_gets_no_relative_entry_either() {
    for bin in [None, Some("".as_ref())] {
        let launcher = initial_client(bin);
        assert_eq!(launcher.program().file_stem(), Some("gvsd".as_ref()));
        let (_, path) = launcher
            .env()
            .iter()
            .find(|(name, _)| name == "PATH")
            .expect("PATH for the child");
        assert!(std::env::split_paths(path).all(|entry| entry.is_absolute()));
    }
    let given = initial_client(Some("/opt/gvsd".as_ref()));
    assert_eq!(given.program(), &PathBuf::from("/opt/gvsd"));
}

#[test]
fn a_bare_gvsd_bin_gets_no_relative_entry_either() {
    let launcher = initial_client(Some("mygvsd".as_ref()));
    let (_, path) = launcher
        .env()
        .iter()
        .find(|(name, _)| name == "PATH")
        .expect("PATH for the child");
    assert!(std::env::split_paths(path).all(|entry| entry.is_absolute()));
}
