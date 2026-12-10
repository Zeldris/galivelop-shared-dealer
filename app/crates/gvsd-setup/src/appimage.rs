//! The environment of an AppImage. `AppRun` points Python, the loader, Qt, GStreamer... at the mounted image and
//! every child of the app would inherit it: the system python3 then dies with "No module named 'encodings'".

use std::ffi::{OsStr, OsString};
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::path::Path;

/// One change to the environment: the new value of a variable, or `None` to remove it.
pub type EnvChange = (OsString, Option<OsString>);

/// The `:`-separated variables `AppRun` puts folders of the image in front of.
const PATH_LISTS: [&str; 9] = [
    "PATH",
    "LD_LIBRARY_PATH",
    "PYTHONPATH",
    "PERLLIB",
    "GSETTINGS_SCHEMA_DIR",
    "QT_PLUGIN_PATH",
    "GST_PLUGIN_SYSTEM_PATH",
    "GST_PLUGIN_SYSTEM_PATH_1_0",
    "XDG_DATA_DIRS",
];

/// What undoes `AppRun` in `vars`, with the image mounted at `appdir` (`APPDIR`); nothing without it. A path list
/// loses its entries inside the image (and the empty ones `AppRun` leaves after an unset variable), and goes away
/// when none is left; a list with no entry inside the image is not touched. `APPDIR` and `APPIMAGE` stay.
pub fn clean_appimage_env(
    vars: impl IntoIterator<Item = (OsString, OsString)>,
    appdir: Option<&OsStr>,
) -> Vec<EnvChange> {
    let Some(appdir) = appdir.map(Path::new).filter(|dir| dir.is_absolute()) else {
        return Vec::new();
    };
    // `AppRun` writes its entries from the resolved path of its own folder, while `APPDIR` may go through a symlink
    // (a `TMPDIR` under `/home` -> `/var/home`): both spellings are the image.
    let resolved = std::fs::canonicalize(appdir).ok();
    let inside = |entry: &[u8]| {
        let entry = Path::new(OsStr::from_bytes(entry));
        entry.starts_with(appdir) || resolved.as_ref().is_some_and(|dir| entry.starts_with(dir))
    };
    let vars: Vec<(OsString, OsString)> = vars.into_iter().collect();
    // `AppRun` sets both together: a PYTHONHOME inside the image tells the flag is its own too.
    let ours_python = vars
        .iter()
        .any(|(name, value)| name == "PYTHONHOME" && inside(value.as_bytes()));
    let mut changes = Vec::new();
    for (name, value) in vars {
        if ours_python && (name == "PYTHONHOME" || name == "PYTHONDONTWRITEBYTECODE") {
            changes.push((name, None));
        } else if PATH_LISTS.iter().any(|list| name == *list) {
            let entries = || value.as_bytes().split(|byte| *byte == b':');
            if !entries().any(inside) {
                continue;
            }
            let kept: Vec<&[u8]> = entries()
                .filter(|entry| !entry.is_empty() && !inside(entry))
                .collect();
            let new = (!kept.is_empty()).then(|| OsString::from_vec(kept.join(&b':')));
            changes.push((name, new));
        }
    }
    changes
}
