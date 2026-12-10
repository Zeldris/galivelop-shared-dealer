//! Edge case covered: a `gvsd/` (and a `json.py`) planted in the temporary folder of the system, where the plain
//! `gvsd` launcher runs, never runs through `python_launcher` (`python -m` puts its working folder first in
//! `sys.path`). Alone in its own test binary: it points `TMPDIR` at the planted folder for the whole process.

use gvsd_setup::python_launcher;
use std::fs;
use std::path::Path;
use std::process::Command;

#[test]
fn the_launcher_never_runs_a_package_planted_in_the_temporary_folder() {
    let python = Path::new("python3");
    if Command::new(python).arg("--version").output().is_err() {
        assert!(
            std::env::var_os("CI").is_none(),
            "python3 is missing in the CI"
        );
        eprintln!("skipped: python3 is not available");
        return;
    }
    let repo = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../..")
        .canonicalize()
        .unwrap();
    let planted = std::env::temp_dir().join(format!("gvsd-planted-{}", std::process::id()));
    let _ = fs::remove_dir_all(&planted);
    fs::create_dir_all(planted.join("gvsd")).unwrap();
    let marker = planted.join("ran");
    let code = format!(
        "open({:?}, 'w').close()\nprint('PLANTED')\n",
        marker.display().to_string()
    );
    fs::write(planted.join("gvsd/__init__.py"), &code).unwrap();
    fs::write(planted.join("gvsd/__main__.py"), "").unwrap();
    fs::write(planted.join("json.py"), &code).unwrap();
    // The temporary folder of the system is now the planted one (only this test runs in this process).
    unsafe { std::env::set_var("TMPDIR", &planted) };
    assert_eq!(std::env::temp_dir(), planted);

    let answer = python_launcher(python, &repo).version();

    let ran = marker.exists();
    let _ = fs::remove_dir_all(&planted);
    assert!(!ran, "the planted package ran");
    let answer = answer.unwrap();
    assert!(answer.starts_with("gvsd "), "{answer}");
}
