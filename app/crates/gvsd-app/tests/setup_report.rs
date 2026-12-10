//! Edge cases of the report of the start:
//! - a copy whose cleanup left something behind: the CLI row warns and names it; clean: ✓.
//! - GVSD_BIN as a bare name: looked up in the PATH of the facts, not in the one of the process.
//! - a launcher of ours that no longer answers is not offered; one that answers is, and so is a foreign `gvsd`.

use std::fs;
use std::path::PathBuf;

use gvsd_app::setup::{CliFact, Facts, Mark, PathFact, report};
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
    assert_eq!(row.how.as_deref(), Some("/h/cli/0: busy\n/h/cli/x: denied"));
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
    assert_eq!(usable(Some(broken)), None);
    assert_eq!(usable(Some(working.clone())), Some(working));
    assert_eq!(usable(Some(foreign.clone())), Some(foreign));
}
