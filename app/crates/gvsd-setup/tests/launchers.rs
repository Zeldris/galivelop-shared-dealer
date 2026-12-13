//! Edge cases covered:
//! - sh launcher with a python, a copy and arguments whose paths carry a space, `ñ` and a `'`, really run (fake
//!   python): arguments, `PYTHONPATH` and the caller's working folder reach Python as they are; mode 0755.
//! - the same launcher against this checkout's real CLI: `gvsd --version` (version of gvsd/__init__.py); without
//!   python3 it skips in local and fails in the CI.
//! - run from a folder with a planted `gvsd/` (and `json.py`): the planted package never runs, the copy does.
//! - a `gvsd` without the mark in the launcher folder: untouched, reported as foreign.
//! - ours of another version (or Python): rewritten (Written); up to date: nothing written (Ok).
//! - a foreign `gvsd` earlier on the PATH: reported with its path, ours still written.
//! - an older launcher of ours earlier on the PATH: Shadowed with its path, ours still written.
//! - launcher folder not on the PATH: NotOnPath with the Linux line to add; on Windows without a line.
//! - Windows lookup: PATHEXT order per folder, then the extensionless one; folders compared without case.
//! - launcher_dir per platform; .desktop: content with spaces, `"`, `$`, `\`, `%`; only with APPIMAGE; Icon only
//!   when given; written atomically.

use gvsd_setup::*;
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
#[cfg(unix)]
use std::process::Command;

fn temp(name: &str) -> PathBuf {
    // In the target folder, not the shared temporary one: another user could guess the name there.
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("gvsd-launchers-{}-{name}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    dir
}

fn env_of(pairs: &[(&str, &str)]) -> impl Fn(&str) -> Option<String> + use<> {
    let map: HashMap<String, String> = pairs
        .iter()
        .map(|(k, v)| (k.to_string(), v.to_string()))
        .collect();
    move |name| map.get(name).cloned()
}

/// A stand-in `gvsd` a shell would run: with the execute bit on Unix.
fn touch_exec(path: &Path, text: &str) {
    fs::write(path, text).unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(path, fs::Permissions::from_mode(0o755)).unwrap();
    }
}

fn path_env(dirs: &[&Path]) -> String {
    dirs.iter()
        .map(|d| d.to_string_lossy().into_owned())
        .collect::<Vec<_>>()
        .join(":")
}

#[cfg(unix)]
const AWKWARD: &str = "a b ñ 'q";

#[cfg(unix)]
fn write_script(path: &Path, text: &str) {
    use std::os::unix::fs::PermissionsExt;
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, text).unwrap();
    fs::set_permissions(path, fs::Permissions::from_mode(0o755)).unwrap();
}

#[cfg(unix)]
#[test]
fn sh_launcher_with_awkward_paths_really_runs() {
    use std::os::unix::fs::PermissionsExt;
    let root = temp("awkward").join(AWKWARD);
    let python = root.join("py dir").join("python ñ'");
    write_script(
        &python,
        "#!/bin/sh\nprintf 'PP=%s\\n' \"$PYTHONPATH\"\nprintf 'PWD=%s\\n' \"$(pwd)\"\nfor a in \"$@\"; do printf 'ARG=%s\\n' \"$a\"; done\n",
    );
    let cli = root.join("cli dir");
    let bin = root.join("bin");
    let caller = root.join("caller ñ");
    fs::create_dir_all(&caller).unwrap();
    let env = env_of(&[("PATH", &path_env(&[&bin]))]);
    let outcome = install_launchers(&python, &cli, &bin, Os::Linux, &env).unwrap();
    assert_eq!(outcome.state, LauncherState::Written);
    assert_eq!(outcome.written, [bin.join("gvsd")]);
    let mode = fs::metadata(bin.join("gvsd")).unwrap().permissions().mode();
    assert_eq!(mode & 0o777, 0o755);
    let out = Command::new(bin.join("gvsd"))
        .args(["x y", "it's", "ñ"])
        .current_dir(&caller)
        .output()
        .unwrap();
    let text = String::from_utf8(out.stdout).unwrap();
    let lines: Vec<&str> = text.lines().collect();
    assert_eq!(lines[0], format!("PP={}", cli.display()));
    assert_eq!(lines[1], format!("PWD={}", caller.display()));
    assert_eq!(lines[2], "ARG=-c");
    assert!(lines[3].starts_with("ARG=import sys;"), "{text}");
    assert_eq!(lines[4..], ["ARG=x y", "ARG=it's", "ARG=ñ"]);
}

#[cfg(unix)]
fn python3() -> Option<PathBuf> {
    if Command::new("python3").arg("--version").output().is_ok() {
        return Some(PathBuf::from("python3"));
    }
    assert!(
        std::env::var_os("CI").is_none(),
        "python3 is missing in the CI"
    );
    eprintln!("skipped: python3 is not available");
    None
}

#[cfg(unix)]
fn copy_package(from: &Path, to: &Path) {
    fs::create_dir_all(to).unwrap();
    for entry in fs::read_dir(from).unwrap() {
        let entry = entry.unwrap();
        let name = entry.file_name();
        if name == "__pycache__" {
            continue;
        }
        if entry.path().is_dir() {
            copy_package(&entry.path(), &to.join(&name));
        } else {
            fs::copy(entry.path(), to.join(&name)).unwrap();
        }
    }
}

/// A copy of this checkout's `gvsd/` and `gart/` in `cli`, and its version.
#[cfg(unix)]
fn real_cli(cli: &Path) -> String {
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    for package in ["gvsd", "gart"] {
        copy_package(&repo.join(package), &cli.join(package));
    }
    let init = fs::read_to_string(repo.join("gvsd/__init__.py")).unwrap();
    init.lines()
        .find_map(|line| line.strip_prefix("__version__ = "))
        .expect("__version__ in gvsd/__init__.py")
        .trim_matches('"')
        .to_string()
}

#[cfg(unix)]
#[test]
fn launcher_runs_the_real_cli_and_never_a_planted_package() {
    let Some(python) = python3() else { return };
    let root = temp("real").join(AWKWARD);
    let cli = root.join("cli ñ'");
    let version = real_cli(&cli);
    let bin = root.join("bin");
    let env = env_of(&[("PATH", &path_env(&[&bin]))]);
    install_launchers(&python, &cli, &bin, Os::Linux, &env).unwrap();

    let caller = root.join("caller");
    let marker = caller.join("ran");
    let code = format!(
        "open({:?}, 'w').close()\nprint('PLANTED')\n",
        marker.display().to_string()
    );
    fs::create_dir_all(caller.join("gvsd")).unwrap();
    fs::write(caller.join("gvsd/__init__.py"), &code).unwrap();
    fs::write(caller.join("gvsd/__main__.py"), &code).unwrap();
    fs::write(caller.join("json.py"), &code).unwrap();
    fs::write(caller.join("runpy.py"), &code).unwrap();

    let out = Command::new(bin.join("gvsd"))
        .arg("--version")
        .current_dir(&caller)
        .env_remove("PYTHONSAFEPATH")
        .output()
        .unwrap();
    let stdout = String::from_utf8_lossy(&out.stdout);
    assert_eq!(stdout.trim(), format!("gvsd {version}"), "{out:?}");
    assert!(!marker.exists(), "the planted package ran");
}

#[cfg(unix)]
#[test]
fn foreign_gvsd_is_left_alone_and_reported() {
    let root = temp("foreign");
    let bin = root.join("bin");
    write_script(&bin.join("gvsd"), "#!/bin/sh\necho mine\n");
    let env = env_of(&[("PATH", &path_env(&[&bin]))]);
    let outcome = install_launchers(
        Path::new("/p/python3"),
        Path::new("/c/1"),
        &bin,
        Os::Linux,
        &env,
    )
    .unwrap();
    assert_eq!(outcome.state, LauncherState::Foreign(bin.join("gvsd")));
    assert!(outcome.written.is_empty());
    assert_eq!(
        fs::read_to_string(bin.join("gvsd")).unwrap(),
        "#!/bin/sh\necho mine\n"
    );
}

#[cfg(unix)]
#[test]
fn foreign_gvsd_earlier_on_the_path_is_reported() {
    let root = temp("earlier");
    let (other, bin) = (root.join("other"), root.join("bin"));
    write_script(&other.join("gvsd"), "#!/bin/sh\n");
    let env = env_of(&[("PATH", &path_env(&[&other, &bin]))]);
    let outcome = install_launchers(
        Path::new("/p/python3"),
        Path::new("/c/1"),
        &bin,
        Os::Linux,
        &env,
    )
    .unwrap();
    assert_eq!(outcome.state, LauncherState::Foreign(other.join("gvsd")));
    assert_eq!(outcome.written, [bin.join("gvsd")]);
}

#[cfg(unix)]
#[test]
fn ours_earlier_on_the_path_is_reported_as_hidden() {
    let root = temp("hidden");
    let (old, bin) = (root.join("old"), root.join("bin"));
    let python = Path::new("/p/python3");
    let env_old = env_of(&[("PATH", &path_env(&[&old]))]);
    install_launchers(python, Path::new("/c/1"), &old, Os::Linux, &env_old).unwrap();
    let env = env_of(&[("PATH", &path_env(&[&old, &bin]))]);
    let outcome = install_launchers(python, Path::new("/c/2"), &bin, Os::Linux, &env).unwrap();
    assert_eq!(outcome.state, LauncherState::Shadowed(old.join("gvsd")));
    assert_eq!(outcome.written, [bin.join("gvsd")]);
}

#[test]
fn ours_of_another_version_is_rewritten_and_an_up_to_date_one_kept() {
    let root = temp("rewrite");
    let bin = root.join("bin");
    let env = env_of(&[("PATH", &path_env(&[&bin]))]);
    let python = Path::new("/p/python3");
    install_launchers(python, Path::new("/h/cli/1"), &bin, Os::Linux, &env).unwrap();
    let again = install_launchers(python, Path::new("/h/cli/1"), &bin, Os::Linux, &env).unwrap();
    assert_eq!(again.state, LauncherState::Ok);
    assert!(again.written.is_empty());
    let newer = install_launchers(python, Path::new("/h/cli/2"), &bin, Os::Linux, &env).unwrap();
    assert_eq!(newer.state, LauncherState::Written);
    assert!(
        fs::read_to_string(bin.join("gvsd"))
            .unwrap()
            .contains("PYTHONPATH='/h/cli/2'")
    );
    let other_python = install_launchers(
        Path::new("/q/python3"),
        Path::new("/h/cli/2"),
        &bin,
        Os::Linux,
        &env,
    )
    .unwrap();
    assert_eq!(other_python.written, [bin.join("gvsd")]);
}

#[test]
fn launcher_dir_not_on_the_path_is_reported() {
    let root = temp("notonpath");
    let bin = root.join("bin");
    let env = env_of(&[("PATH", "/usr/bin:/bin")]);
    let outcome = install_launchers(
        Path::new("/p/python3"),
        Path::new("/c/1"),
        &bin,
        Os::Linux,
        &env,
    )
    .unwrap();
    assert_eq!(
        outcome.state,
        LauncherState::NotOnPath {
            dir: bin.clone(),
            hint: Some("export PATH=\"$HOME/.local/bin:$PATH\"".into())
        }
    );
    let win = install_launchers(
        Path::new("/p/python3"),
        Path::new("/c/1"),
        &bin,
        Os::Windows,
        &env,
    )
    .unwrap();
    assert_eq!(
        win.state,
        LauncherState::NotOnPath {
            dir: bin.clone(),
            hint: None
        }
    );
    assert!(bin.join("gvsd.cmd").is_file() && bin.join("gvsd").is_file());
}

#[test]
fn windows_lookup_follows_pathext_then_extensionless() {
    let root = temp("pathext");
    let (a, b) = (root.join("a"), root.join("b"));
    fs::create_dir_all(&a).unwrap();
    fs::create_dir_all(&b).unwrap();
    touch_exec(&a.join("gvsd"), "");
    touch_exec(&a.join("gvsd.bat"), "");
    touch_exec(&b.join("gvsd.exe"), "");
    let path = format!("{};{}", a.display(), b.display());
    assert_eq!(
        find_on_path(&path, Os::Windows, Some(".EXE;.BAT")),
        Some(a.join("gvsd.bat"))
    );
    // Separate searches: cmd takes the PATHEXT one, Git Bash the extensionless one.
    assert_eq!(
        find_on_path(&path, Os::Windows, Some(".EXE")),
        Some(b.join("gvsd.exe"))
    );
    let both = lookup_on_path(&path, Os::Windows, Some(".EXE"));
    assert_eq!(both.with_ext, Some(b.join("gvsd.exe")));
    assert_eq!(both.bare, Some(a.join("gvsd")));
    assert_eq!(
        find_on_path(&b.display().to_string(), Os::Windows, None),
        Some(b.join("gvsd.exe"))
    );
    assert_eq!(find_on_path(&path, Os::Linux, None), None);
}

#[test]
fn launcher_dir_per_platform() {
    let env = env_of(&[
        ("HOME", "/hm/u"),
        ("LOCALAPPDATA", r"C:\L"),
        ("USERPROFILE", r"C:\U"),
    ]);
    assert_eq!(
        launcher_dir(&env, Os::Linux).unwrap(),
        PathBuf::from("/hm/u/.local/bin")
    );
    assert_eq!(
        launcher_dir(&env, Os::Windows).unwrap(),
        PathBuf::from(r"C:\L").join("gvsd").join("bin")
    );
    let env = env_of(&[("USERPROFILE", r"C:\U")]);
    assert_eq!(
        launcher_dir(&env, Os::Windows).unwrap(),
        PathBuf::from(r"C:\U")
            .join("AppData")
            .join("Local")
            .join("gvsd")
            .join("bin")
    );
}

#[test]
fn desktop_entry_quotes_the_appimage_path() {
    let text = desktop_entry("/hm/u/My Apps/GVS $x \"q\" \\ 100%.AppImage", None).unwrap();
    assert!(
        text.contains("Exec=\"/hm/u/My Apps/GVS \\\\$x \\\\\"q\\\\\" \\\\\\\\ 100%%.AppImage\"\n"),
        "{text}"
    );
    for line in [
        "Name=GVSDealer",
        "Terminal=false",
        "Type=Application",
        "Categories=Development;",
    ] {
        assert!(text.lines().any(|l| l == line), "{line} in {text}");
    }
    assert!(!text.contains("Icon="));
    let with_icon = desktop_entry("/a b/x.AppImage", Some("/i/gvsd.png")).unwrap();
    assert!(
        with_icon.contains("Exec=\"/a b/x.AppImage\"\nTerminal")
            && with_icon.contains("Icon=/i/gvsd.png\n")
    );
    assert_eq!(desktop_entry("/a\nb", None), None);
}

#[test]
fn desktop_file_only_for_an_appimage() {
    let root = temp("desktop");
    let home = root.join("home ñ");
    let home_text = home.display().to_string();
    let env = env_of(&[("HOME", &home_text)]);
    assert_eq!(write_desktop_entry(&env, None).unwrap(), None);
    let env = env_of(&[
        ("HOME", &home_text),
        ("APPIMAGE", "/opt/My Apps/gvsd.AppImage"),
    ]);
    let file = write_desktop_entry(&env, None).unwrap().unwrap();
    assert_eq!(
        file,
        home.join(".local/share/applications/gvsd-app.desktop")
    );
    assert!(
        fs::read_to_string(&file)
            .unwrap()
            .contains("Exec=\"/opt/My Apps/gvsd.AppImage\"\n")
    );
    let names: Vec<_> = fs::read_dir(file.parent().unwrap())
        .unwrap()
        .map(|e| e.unwrap().file_name())
        .collect();
    assert_eq!(names, ["gvsd-app.desktop"]);
}

#[cfg(unix)]
#[test]
fn relative_path_entries_are_skipped() {
    let dir = temp("relative");
    touch_exec(&dir.join("gvsd"), "");
    // The same folder, named from the working folder of the tests.
    let up = "../".repeat(std::env::current_dir().unwrap().components().count());
    let dotted = PathBuf::from(format!("{up}{}", dir.strip_prefix("/").unwrap().display()));
    assert!(dotted.join("gvsd").is_file(), "{dotted:?}");
    assert_eq!(find_on_path(&path_env(&[&dotted]), Os::Linux, None), None);
    assert_eq!(
        find_on_path(&path_env(&[&dotted, &dir]), Os::Linux, None),
        Some(dir.join("gvsd"))
    );
}

#[test]
fn launcher_dir_refuses_without_the_home_variables() {
    let none = env_of(&[]);
    let empty = env_of(&[("HOME", ""), ("LOCALAPPDATA", ""), ("USERPROFILE", "")]);
    for env in [&none as &dyn Fn(&str) -> Option<String>, &empty] {
        let linux = launcher_dir(env, Os::Linux).unwrap_err();
        assert!(linux.cause.contains("HOME is not set"), "{linux}");
        let win = launcher_dir(env, Os::Windows).unwrap_err();
        assert!(
            win.cause
                .contains("LOCALAPPDATA and USERPROFILE is not set"),
            "{win}"
        );
    }
}

#[cfg(unix)]
#[test]
fn launcher_without_exec_bit_gets_the_mode_back() {
    use std::os::unix::fs::PermissionsExt;
    let root = temp("nomode");
    let bin = root.join("bin");
    let env = env_of(&[("PATH", &bin.display().to_string())]);
    let run = || {
        install_launchers(
            Path::new("/p/python3"),
            Path::new("/c/1"),
            &bin,
            Os::Linux,
            &env,
        )
        .unwrap()
    };
    run();
    let file = bin.join("gvsd");
    fs::set_permissions(&file, fs::Permissions::from_mode(0o644)).unwrap();
    let outcome = run();
    assert_eq!(
        outcome.written,
        std::slice::from_ref(&file),
        "good content but 0644 is rewritten"
    );
    assert_eq!(outcome.state, LauncherState::Written);
    assert_eq!(
        fs::metadata(&file).unwrap().permissions().mode() & 0o777,
        0o755
    );
}

#[cfg(unix)]
#[test]
fn find_on_path_skips_a_file_without_exec_bit() {
    use std::os::unix::fs::PermissionsExt;
    let root = temp("noexec");
    let (a, b) = (root.join("a"), root.join("b"));
    write_script(&a.join("gvsd"), "x");
    fs::set_permissions(a.join("gvsd"), fs::Permissions::from_mode(0o644)).unwrap();
    write_script(&b.join("gvsd"), "x");
    assert_eq!(
        find_on_path(&path_env(&[&a, &b]), Os::Linux, None),
        Some(b.join("gvsd"))
    );
    assert_eq!(find_on_path(&path_env(&[&a]), Os::Linux, None), None);
}

#[test]
fn windows_lookup_reports_each_family_apart() {
    use std::collections::HashSet;
    let files: HashSet<PathBuf> = [r"/a/gvsd", r"/b/gvsd.cmd", r"/b/gvsd"]
        .iter()
        .map(PathBuf::from)
        .collect();
    let runnable = |p: &Path| files.contains(p);
    let found = lookup_on_path_with("/a;/b", Os::Windows, Some(".CMD"), &runnable);
    assert_eq!(found.with_ext, Some(PathBuf::from("/b/gvsd.cmd")));
    assert_eq!(found.bare, Some(PathBuf::from("/a/gvsd")));
    let found = lookup_on_path_with("/a;/b", Os::Windows, Some(".EXE"), &runnable);
    assert_eq!(found.with_ext, None);
    assert_eq!(found.bare, Some(PathBuf::from("/a/gvsd")));
    let found = lookup_on_path_with("/a:/b", Os::Linux, Some(".CMD"), &runnable);
    assert_eq!(
        found,
        PathLookup {
            with_ext: None,
            bare: Some(PathBuf::from("/a/gvsd"))
        }
    );
}

#[test]
fn windows_conflict_of_each_family_is_reported() {
    // Ours in bin, but a foreign gvsd.cmd of another folder comes first for cmd only.
    let root = temp("conflict");
    let (bin, other) = (root.join("bin"), root.join("other"));
    fs::create_dir_all(&other).unwrap();
    touch_exec(&other.join("gvsd.cmd"), "foreign");
    let env = env_of(&[
        ("PATH", &format!("{};{}", other.display(), bin.display())),
        ("PATHEXT", ".CMD"),
    ]);
    let outcome = install_launchers(
        Path::new("/p/python3"),
        Path::new("/c/1"),
        &bin,
        Os::Windows,
        &env,
    )
    .unwrap();
    assert_eq!(
        outcome.state,
        LauncherState::Foreign(other.join("gvsd.cmd"))
    );
}

#[test]
fn write_atomic_from_many_threads_never_shares_a_temporary() {
    let root = temp("threads");
    let target = root.join("out");
    let handles: Vec<_> = (0..16)
        .map(|n| {
            let target = target.clone();
            std::thread::spawn(move || {
                for round in 0..20 {
                    let body = format!("thread {n} round {round}\n").repeat(500);
                    write_atomic(&target, body.as_bytes(), true).unwrap();
                }
            })
        })
        .collect();
    for handle in handles {
        handle.join().unwrap();
    }
    let text = fs::read_to_string(&target).unwrap();
    let first = text.lines().next().unwrap();
    assert!(
        text.lines().all(|line| line == first),
        "whole write of one thread"
    );
    let names: Vec<_> = fs::read_dir(&root)
        .unwrap()
        .map(|e| e.unwrap().file_name())
        .collect();
    assert_eq!(names, ["out"], "no temporary left");
}
