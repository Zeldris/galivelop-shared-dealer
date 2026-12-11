//! The `gvsd` of the PATH on Windows, where `Command` also searches the PATH of the app: it gets a whole path.
use std::path::{Path, PathBuf};

use gvsd_app::setup::from_path;

#[test]
fn windows_gets_the_whole_path_of_the_gvsd_it_found() {
    let dir = std::env::temp_dir().join(format!("gvsd-app-from-path-{}", std::process::id()));
    std::fs::create_dir_all(&dir).expect("dir");
    std::fs::write(dir.join("gvsd.exe"), "").expect("exe");
    let windows = Some(Some(".exe".as_ref()));
    let found = from_path(Path::new("gvsd"), dir.as_os_str(), windows);
    let missing = from_path(Path::new("other"), dir.as_os_str(), windows);
    let _ = std::fs::remove_dir_all(&dir);
    assert_eq!(found.program(), &dir.join("gvsd.exe"));
    assert_eq!(
        missing.program(),
        &PathBuf::from(r"C:\Windows\System32\gvsd-not-on-path").join("other")
    );
}
