//! Edge cases covered:
//! - GVSD_HOME: relative -> absolute (against cwd), `~` expanded, empty ignored; Linux default; Windows with and
//!   without LOCALAPPDATA.
//! - resources_dir: Windows next to the exe; Linux with APPDIR; Linux without; `python` missing or without
//!   gvsd/__init__.py -> None (bare binary).
//! - find_python: 3.12 ok; 3.9 too old; garbage; non-zero exit; hang past the timeout (killed); relative
//!   executable; missing program; first good one wins after bad ones; too old then good one.
//! - find_git: version text; not found; non-zero.
//! - find_python: runs from the given folder with PYTHONIOENCODING=utf-8 (a path with `é`); a hang kills the
//!   child of a wrapper too.
//! - probe_dir: the home; without one, the folder of the app, else the root; never the temporary folder.
//! - install_cli: fresh copy; already there (nothing copied); other versions removed; leftover temp folder
//!   removed; source missing -> error naming the path; nested files copied; eight instances at once end with one
//!   complete copy and no temp folder; a cleanup that fails is a warning, not an error.
//! - installed_cli: the complete copy of its version, never another version or a half one; it copies nothing.
//! - python_launcher: runs `python3 -m gvsd --version` against this checkout through the Launcher, from the copy
//!   (tests/planted.rs: never from the temporary folder); without python3 it skips in local and fails in the CI.

use gvsd_setup::*;
use std::collections::HashMap;
use std::ffi::OsStr;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

fn temp(name: &str) -> PathBuf {
    // In the target folder, not the shared temporary one: another user could guess the name there.
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("gvsd-setup-{}-{name}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    dir
}

fn env_of(pairs: &[(&str, &str)]) -> impl Fn(&str) -> Option<String> {
    let map: HashMap<String, String> = pairs
        .iter()
        .map(|(k, v)| (k.to_string(), v.to_string()))
        .collect();
    move |name| map.get(name).cloned()
}

// ---- GVSD_HOME

#[test]
fn home_variable_relative_becomes_absolute() {
    let env = env_of(&[("GVSD_HOME", "datos/x"), ("HOME", "/users/u")]);
    assert_eq!(
        gvsd_home(&env, Os::Linux, Path::new("/work")),
        PathBuf::from("/work/datos/x")
    );
}

#[test]
fn home_variable_absolute_and_tilde() {
    let env = env_of(&[("GVSD_HOME", "/srv/g"), ("HOME", "/users/u")]);
    assert_eq!(
        gvsd_home(&env, Os::Linux, Path::new("/work")),
        PathBuf::from("/srv/g")
    );
    let env = env_of(&[("GVSD_HOME", "~/g"), ("HOME", "/users/u")]);
    assert_eq!(
        gvsd_home(&env, Os::Linux, Path::new("/work")),
        PathBuf::from("/users/u/g")
    );
}

#[test]
fn home_empty_variable_is_ignored() {
    let env = env_of(&[("GVSD_HOME", ""), ("HOME", "/users/u")]);
    assert_eq!(
        gvsd_home(&env, Os::Linux, Path::new("/w")),
        PathBuf::from("/users/u/.local/share/gvsd")
    );
}

#[test]
fn home_linux_default_ignores_xdg() {
    let env = env_of(&[("HOME", "/users/u"), ("XDG_DATA_HOME", "/elsewhere")]);
    assert_eq!(
        gvsd_home(&env, Os::Linux, Path::new("/w")),
        PathBuf::from("/users/u/.local/share/gvsd")
    );
}

#[test]
fn home_windows_default() {
    let env = env_of(&[("LOCALAPPDATA", "C:\\Users\\u\\AppData\\Local")]);
    assert_eq!(
        gvsd_home(&env, Os::Windows, Path::new("/w")),
        PathBuf::from("C:\\Users\\u\\AppData\\Local").join("gvsd")
    );
    let env = env_of(&[("USERPROFILE", "C:\\Users\\u")]);
    assert_eq!(
        gvsd_home(&env, Os::Windows, Path::new("/w")),
        PathBuf::from("C:\\Users\\u")
            .join("AppData")
            .join("Local")
            .join("gvsd")
    );
}

// ---- resources_dir

fn bundle(base: &Path) {
    fs::create_dir_all(base.join("python/gvsd")).unwrap();
    fs::write(base.join("python/gvsd/__init__.py"), "").unwrap();
}

#[test]
fn resources_windows_next_to_exe() {
    let dir = temp("res-win");
    bundle(&dir);
    assert_eq!(
        resources_dir(Os::Windows, &dir.join("gvsd-app.exe"), None),
        Some(dir.join("python"))
    );
}

#[test]
fn resources_linux_with_appdir() {
    let dir = temp("res-appdir");
    bundle(&dir.join("usr/lib/gvsd-app"));
    let got = resources_dir(
        Os::Linux,
        Path::new("/tmp/x/gvsd-app"),
        Some(dir.as_os_str()),
    );
    assert_eq!(got, Some(dir.join("usr/lib/gvsd-app/python")));
}

#[test]
fn resources_linux_without_appdir_uses_usr_lib() {
    // `/usr/lib/<name>` of the real system: an unlikely name has no bundle.
    assert_eq!(
        resources_dir(Os::Linux, Path::new("/x/no-such-app-gvsd"), None),
        None
    );
    assert_eq!(
        resources_dir(
            Os::Linux,
            Path::new("/x/no-such-app-gvsd"),
            Some(OsStr::new(""))
        ),
        None
    );
}

#[test]
fn resources_none_without_package() {
    let dir = temp("res-none");
    assert_eq!(resources_dir(Os::Windows, &dir.join("a.exe"), None), None);
    fs::create_dir_all(dir.join("python")).unwrap();
    assert_eq!(
        resources_dir(Os::Windows, &dir.join("a.exe"), None),
        None,
        "python/ without gvsd/__init__.py"
    );
}

// ---- find_python / find_git (fake programs; Linux sh)

#[cfg(unix)]
mod fakes {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    use std::time::Duration;

    pub fn script(dir: &Path, name: &str, body: &str) -> PathBuf {
        let path = dir.join(name);
        fs::write(&path, format!("#!/bin/sh\n{body}\n")).unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o755)).unwrap();
        path
    }

    pub fn cand(path: &Path) -> Candidate {
        Candidate::new(path.as_os_str(), &[])
    }

    /// Writing a script and running it from parallel tests can hit ETXTBSY (a fork holds the write fd):
    /// the fake-program tests run one at a time.
    fn serial() -> std::sync::MutexGuard<'static, ()> {
        static LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());
        LOCK.lock().unwrap_or_else(|e| e.into_inner())
    }

    const SHORT: Duration = Duration::from_millis(400);

    #[test]
    fn python_ok() {
        let _serial = serial();
        let dir = temp("py-ok");
        let p = script(&dir, "p", "echo 'True 3.12 /usr/bin/python3.12'");
        assert_eq!(
            find_python(&[cand(&p)], SHORT, &dir),
            PythonCheck::Found {
                executable: "/usr/bin/python3.12".into(),
                version: "3.12".into()
            }
        );
    }

    #[test]
    fn python_executable_with_spaces() {
        let _serial = serial();
        let dir = temp("py-space");
        let p = script(&dir, "p", "echo 'True 3.11 /opt/my py/python'");
        assert_eq!(
            find_python(&[cand(&p)], SHORT, &dir),
            PythonCheck::Found {
                executable: "/opt/my py/python".into(),
                version: "3.11".into()
            }
        );
    }

    #[test]
    fn python_too_old() {
        let _serial = serial();
        let dir = temp("py-old");
        let p = script(&dir, "p", "echo 'False 3.9 /usr/bin/python3'");
        assert_eq!(
            find_python(&[cand(&p)], SHORT, &dir),
            PythonCheck::TooOld {
                version: "3.9".into()
            }
        );
    }

    #[test]
    fn python_garbage_nonzero_missing_relative_are_skipped() {
        let _serial = serial();
        let dir = temp("py-bad");
        let garbage = script(&dir, "g", "echo 'hola mundo'");
        let nonzero = script(&dir, "n", "echo 'True 3.12 /usr/bin/python3'; exit 3");
        let relative = script(&dir, "r", "echo 'True 3.12 python3'");
        let missing = dir.join("no-such");
        for c in [&garbage, &nonzero, &relative, &missing] {
            assert_eq!(
                find_python(&[cand(c)], SHORT, &dir),
                PythonCheck::NotFound,
                "{c:?}"
            );
        }
    }

    #[test]
    fn python_hang_is_killed_at_the_timeout() {
        let _serial = serial();
        let dir = temp("py-hang");
        let p = script(&dir, "p", "exec sleep 30");
        let start = std::time::Instant::now();
        assert_eq!(
            find_python(&[cand(&p)], Duration::from_millis(300), &dir),
            PythonCheck::NotFound
        );
        assert!(start.elapsed() < Duration::from_secs(5));
    }

    #[test]
    fn python_first_good_wins_after_bad_and_old() {
        let _serial = serial();
        let dir = temp("py-order");
        let bad = script(&dir, "a", "echo nope");
        let old = script(&dir, "b", "echo 'False 3.8 /usr/bin/py38'");
        let good = script(&dir, "c", "echo 'True 3.13 /usr/bin/py313'");
        let other = script(&dir, "d", "echo 'True 3.10 /usr/bin/py310'");
        assert_eq!(
            find_python(
                &[cand(&bad), cand(&old), cand(&good), cand(&other)],
                SHORT,
                &dir
            ),
            PythonCheck::Found {
                executable: "/usr/bin/py313".into(),
                version: "3.13".into()
            }
        );
    }

    #[test]
    fn python_receives_candidate_args_and_probe_code() {
        let _serial = serial();
        let dir = temp("py-args");
        let p = script(
            &dir,
            "p",
            "[ \"$1\" = -3 ] && [ \"$2\" = -c ] && echo 'True 3.12 /x/py'",
        );
        let c = Candidate::new(p.as_os_str(), &["-3"]);
        assert!(matches!(
            find_python(&[c], SHORT, &dir),
            PythonCheck::Found { .. }
        ));
    }

    #[test]
    fn python_runs_from_the_given_folder_and_prints_utf8() {
        let _serial = serial();
        let dir = temp("py-cwd");
        fs::write(dir.join("here"), "").unwrap();
        let p = script(
            &dir,
            "p",
            "[ \"$PYTHONIOENCODING\" = utf-8 ] && [ -f ./here ] && echo 'True 3.12 /home/José/py'",
        );
        assert_eq!(
            find_python(&[cand(&p)], SHORT, &dir),
            PythonCheck::Found {
                executable: "/home/José/py".into(),
                version: "3.12".into()
            }
        );
        let elsewhere = temp("py-cwd-other");
        assert_eq!(
            find_python(&[cand(&p)], SHORT, &elsewhere),
            PythonCheck::NotFound
        );
    }

    #[test]
    fn python_hang_kills_what_the_candidate_started() {
        let _serial = serial();
        let dir = temp("py-hang-tree");
        // A wrapper (like `py -3`) whose hung child would outlive it.
        let p = script(&dir, "p", "sleep 30 & echo $! > \"$0.pid\"; wait");
        assert_eq!(
            find_python(&[cand(&p)], Duration::from_millis(300), &dir),
            PythonCheck::NotFound
        );
        let pid = fs::read_to_string(dir.join("p.pid")).unwrap();
        let alive = || {
            Command::new("kill")
                .args(["-0", pid.trim()])
                .stderr(std::process::Stdio::null())
                .status()
                .unwrap()
                .success()
        };
        let start = std::time::Instant::now();
        while alive() && start.elapsed() < Duration::from_secs(3) {
            std::thread::sleep(Duration::from_millis(20));
        }
        assert!(!alive(), "the child of the candidate is still running");
    }

    #[test]
    fn install_cleanup_that_fails_is_a_warning_not_an_error() {
        let dir = temp("inst-locked");
        let (src, home) = (source(&dir), dir.join("home"));
        let locked = home.join("cli/0.0.9/gvsd");
        fs::create_dir_all(&locked).unwrap();
        fs::write(locked.join("__init__.py"), "").unwrap();
        fs::set_permissions(&locked, fs::Permissions::from_mode(0o500)).unwrap();
        let out = install_cli(&src, &home, "2");
        fs::set_permissions(&locked, fs::Permissions::from_mode(0o700)).unwrap();
        let out = out.unwrap();
        assert!(out.copied);
        assert!(home.join("cli/2/gvsd/__init__.py").is_file());
        assert_eq!(out.warnings.len(), 1, "{:?}", out.warnings);
        assert!(out.warnings[0].contains("0.0.9"), "{:?}", out.warnings);
    }

    #[test]
    fn git_found_missing_and_failing() {
        let _serial = serial();
        let dir = temp("git");
        let ok = script(&dir, "g", "echo 'git version 2.45.0'");
        assert_eq!(
            find_git(ok.as_os_str(), SHORT),
            GitCheck::Found {
                version: "git version 2.45.0".into()
            }
        );
        assert_eq!(
            find_git(dir.join("no-such").as_os_str(), SHORT),
            GitCheck::NotFound
        );
        let bad = script(&dir, "b", "echo 'git version 1'; exit 1");
        assert_eq!(find_git(bad.as_os_str(), SHORT), GitCheck::NotFound);
    }
}

#[test]
fn candidates_by_platform() {
    assert_eq!(
        python_candidates(Os::Linux),
        vec![Candidate::new("python3", &[])]
    );
    assert_eq!(
        python_candidates(Os::Windows),
        vec![
            Candidate::new("py", &["-3"]),
            Candidate::new("python", &[]),
            Candidate::new("python3", &[])
        ]
    );
}

// ---- probe_dir

#[test]
fn the_probe_never_runs_in_the_temporary_folder() {
    let home = std::env::current_dir().unwrap();
    let exe = home.join("app").join("gvsd-app");
    assert_eq!(probe_dir(Some(home.clone()), Some(&exe)), home);
    assert_eq!(probe_dir(None, Some(&exe)), home.join("app"));
    assert_eq!(probe_dir(Some(PathBuf::new()), None), PathBuf::from("/"));
}

// ---- install_cli

fn source(dir: &Path) -> PathBuf {
    let src = dir.join("src-python");
    fs::create_dir_all(src.join("gvsd/_vendor/gart")).unwrap();
    fs::write(src.join("gvsd/__init__.py"), "x = 1").unwrap();
    fs::write(src.join("gvsd/_vendor/gart/a.py"), "a").unwrap();
    src
}

#[test]
fn install_fresh_copy() {
    let dir = temp("inst-fresh");
    let (src, home) = (source(&dir), dir.join("home"));
    let out = install_cli(&src, &home, "0.1.0a2").unwrap();
    assert_eq!(
        out,
        InstallOutcome {
            copied: true,
            path: home.join("cli/0.1.0a2"),
            warnings: Vec::new()
        }
    );
    assert_eq!(
        fs::read_to_string(home.join("cli/0.1.0a2/gvsd/_vendor/gart/a.py")).unwrap(),
        "a"
    );
    let names: Vec<_> = fs::read_dir(home.join("cli"))
        .unwrap()
        .map(|e| e.unwrap().file_name())
        .collect();
    assert_eq!(names, vec![OsStr::new("0.1.0a2")], "no temp folder left");
}

#[test]
fn install_already_there_copies_nothing() {
    let dir = temp("inst-there");
    let (src, home) = (source(&dir), dir.join("home"));
    install_cli(&src, &home, "1").unwrap();
    fs::write(home.join("cli/1/marker"), "keep").unwrap();
    fs::remove_dir_all(&src).unwrap(); // not even needed the second time
    let out = install_cli(&src, &home, "1").unwrap();
    assert!(!out.copied);
    assert_eq!(
        fs::read_to_string(home.join("cli/1/marker")).unwrap(),
        "keep"
    );
}

#[test]
fn install_removes_other_versions_and_leftover_temp() {
    let dir = temp("inst-others");
    let (src, home) = (source(&dir), dir.join("home"));
    fs::create_dir_all(home.join("cli/0.0.9/gvsd")).unwrap();
    fs::write(home.join("cli/0.0.9/gvsd/__init__.py"), "").unwrap();
    fs::create_dir_all(home.join("cli/.2.tmp/half")).unwrap(); // a cut copy of this very version
    fs::write(home.join("cli/.2.tmp/half/f"), "").unwrap();
    install_cli(&src, &home, "2").unwrap();
    let mut names: Vec<_> = fs::read_dir(home.join("cli"))
        .unwrap()
        .map(|e| e.unwrap().file_name())
        .collect();
    names.sort();
    assert_eq!(names, vec![OsStr::new("2")]);
    assert!(home.join("cli/2/gvsd/__init__.py").is_file());
    assert!(!home.join("cli/2/half").exists());
}

#[test]
fn install_removes_other_versions_even_when_current_exists() {
    let dir = temp("inst-others2");
    let (src, home) = (source(&dir), dir.join("home"));
    install_cli(&src, &home, "1").unwrap();
    fs::create_dir_all(home.join("cli/0.5")).unwrap();
    assert!(!install_cli(&src, &home, "1").unwrap().copied);
    assert!(!home.join("cli/0.5").exists());
}

#[test]
fn installed_cli_finds_only_the_complete_copy_of_its_version() {
    let dir = temp("inst-found");
    let (src, home) = (source(&dir), dir.join("home"));
    assert_eq!(installed_cli(&home, "1"), None);
    install_cli(&src, &home, "1").unwrap();
    assert_eq!(installed_cli(&home, "1"), Some(home.join("cli/1")));
    assert_eq!(installed_cli(&home, "2"), None);
    fs::create_dir_all(home.join("cli/3")).unwrap(); // without its package
    assert_eq!(installed_cli(&home, "3"), None);
    assert!(!home.join("cli/2").exists(), "it copies nothing");
}

#[test]
fn install_by_several_instances_at_once_ends_with_one_complete_copy() {
    let dir = temp("inst-race");
    let (src, home) = (source(&dir), dir.join("home"));
    fs::create_dir_all(home.join("cli/.3.tmp")).unwrap(); // a cut copy of an earlier version of the code
    let outcomes: Vec<_> = std::thread::scope(|scope| {
        let runs: Vec<_> = (0..8)
            .map(|_| scope.spawn(|| install_cli(&src, &home, "3")))
            .collect();
        runs.into_iter().map(|run| run.join().unwrap()).collect()
    });
    for outcome in &outcomes {
        assert!(outcome.is_ok(), "{outcome:?}");
    }
    assert!(outcomes.iter().any(|o| o.as_ref().unwrap().copied));
    assert_eq!(
        fs::read_to_string(home.join("cli/3/gvsd/_vendor/gart/a.py")).unwrap(),
        "a"
    );
    let names: Vec<_> = fs::read_dir(home.join("cli"))
        .unwrap()
        .map(|e| e.unwrap().file_name())
        .collect();
    assert_eq!(names, vec![OsStr::new("3")], "no temporary folder left");
}

#[test]
fn install_source_missing_names_the_path() {
    let dir = temp("inst-missing");
    let src = dir.join("nope");
    let error = install_cli(&src, &dir.join("home"), "1").unwrap_err();
    assert_eq!(error.path, src);
    assert!(
        error.to_string().contains(&src.display().to_string()),
        "{error}"
    );
    assert!(error.to_string().contains("missing"), "{error}");
    assert!(!dir.join("home/cli/1").exists());
}

// ---- python_launcher

/// `python3`, or `None` to skip in local; in the CI (`CI` set) a missing `python3` fails.
fn python3() -> Option<&'static Path> {
    let python = Path::new("python3");
    if Command::new(python).arg("--version").output().is_ok() {
        return Some(python);
    }
    assert!(
        std::env::var_os("CI").is_none(),
        "python3 is missing in the CI"
    );
    eprintln!("skipped: python3 is not available");
    None
}

/// This checkout and the `__version__` of its `gvsd/__init__.py`.
fn checkout() -> (PathBuf, String) {
    let repo = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../..")
        .canonicalize()
        .unwrap();
    let init = fs::read_to_string(repo.join("gvsd/__init__.py")).unwrap();
    let version = init
        .lines()
        .find_map(|line| line.strip_prefix("__version__ = "))
        .expect("__version__ in gvsd/__init__.py")
        .trim_matches('"')
        .to_string();
    (repo, version)
}

#[test]
fn launcher_runs_the_real_cli() {
    let Some(python) = python3() else { return };
    let (repo, version) = checkout();
    let launcher = python_launcher(python, &repo);
    assert_eq!(launcher.version().unwrap(), format!("gvsd {version}"));
}

#[test]
fn launcher_has_leading_and_env() {
    let launcher = python_launcher(Path::new("/p/python"), Path::new("/h/cli/1"));
    assert_eq!(launcher.program(), Path::new("/p/python"));
    assert_eq!(launcher.leading(), [OsStr::new("-m"), OsStr::new("gvsd")]);
    assert_eq!(launcher.env(), [("PYTHONPATH".into(), "/h/cli/1".into())]);
    assert_eq!(launcher.working_dir(), Some(&PathBuf::from("/h/cli/1")));
}

#[test]
fn home_without_user_variable_is_absolute() {
    let env = env_of(&[]);
    let home = gvsd_home(&env, Os::Linux, Path::new("/w"));
    assert!(home.is_absolute(), "not absolute: {home:?}");
    assert!(home.ends_with(".local/share/gvsd"), "{home:?}");
    let env = env_of(&[("HOME", "")]);
    assert!(gvsd_home(&env, Os::Linux, Path::new("/w")).is_absolute());
    let env = env_of(&[("GVSD_HOME", "~")]);
    assert!(gvsd_home(&env, Os::Linux, Path::new("/w")).is_absolute());
}

#[test]
fn home_tilde_backslash_only_on_windows() {
    let env = env_of(&[("GVSD_HOME", "~\\g"), ("HOME", "/users/u")]);
    assert_eq!(
        gvsd_home(&env, Os::Linux, Path::new("/work")),
        PathBuf::from("/work/~\\g")
    );
    let env = env_of(&[("GVSD_HOME", "~\\g"), ("USERPROFILE", "C:\\Users\\u")]);
    assert_eq!(
        gvsd_home(&env, Os::Windows, Path::new("/work")),
        PathBuf::from("C:\\Users\\u\\g")
    );
}

/// The expected values are what `os.path.abspath` (posixpath and ntpath) gives for each text.
#[test]
fn home_variable_is_normalized_like_abspath() {
    for (os, cwd, raw, expected) in [
        (Os::Linux, "/w", "/a/link/../g", "/a/g"),
        (Os::Linux, "/w", "/a/./b//c/", "/a/b/c"),
        (Os::Linux, "/w", "/../../g", "/g"),
        (Os::Linux, "/w/x", "../g", "/w/g"),
        (Os::Windows, "C:\\w", "C:/a/link/../g/", "C:\\a\\g"),
        (Os::Windows, "C:\\w", "D:\\..\\g", "D:\\g"),
        (Os::Windows, "C:\\w", "\\a\\.\\g", "C:\\a\\g"),
        (Os::Windows, "C:\\w\\x", "C:g", "C:\\w\\x\\g"),
        (Os::Windows, "C:\\w\\x", "c:..\\g", "c:\\w\\g"),
        (Os::Windows, "C:\\w\\x", "C:", "C:\\w\\x"),
        (Os::Windows, "C:\\w\\x", "D:g", "D:\\g"),
        (
            Os::Windows,
            "C:\\w",
            "\\\\srv\\share\\..\\g",
            "\\\\srv\\share\\g",
        ),
    ] {
        let pairs = [("GVSD_HOME", raw)];
        let env = env_of(&pairs);
        let home = gvsd_home(&env, os, Path::new(cwd));
        assert_eq!(home.as_os_str(), expected, "{raw}");
    }
}
