//! «Añadir al menú» (Linux, AppImage only): `~/.local/share/applications/gvsd-app.desktop` pointing at the AppImage.

use std::path::{Path, PathBuf};

use crate::cli::SetupError;
use crate::launcher::write_atomic;

/// The product name of `docs/marca.md`.
pub const PRODUCT_NAME: &str = "GVSDealer";

/// The `.desktop` file, when running as an AppImage (`APPIMAGE` set): `~/.local/share/applications/gvsd-app.desktop`.
pub fn desktop_file(env: &dyn Fn(&str) -> Option<String>) -> Option<PathBuf> {
    env("APPIMAGE").filter(|value| !value.is_empty())?;
    let home = env("HOME").filter(|value| !value.is_empty())?;
    Some(
        PathBuf::from(home)
            .join(".local")
            .join("share")
            .join("applications")
            .join("gvsd-app.desktop"),
    )
}

/// The stable copy of the monogram the `.desktop` file names (the resources of an AppImage only exist while it runs):
/// `~/.local/share/icons/hicolor/256x256/apps/gvsd-app.png`, under the same conditions as [`desktop_file`].
pub fn icon_file(env: &dyn Fn(&str) -> Option<String>) -> Option<PathBuf> {
    let share = desktop_file(env)?.parent()?.parent()?.to_path_buf();
    Some(share.join("icons/hicolor/256x256/apps/gvsd-app.png"))
}

/// `path` as one argument of `Exec`, by the Desktop Entry spec: between `"`, with `"`, `` ` ``, `$` and `\` escaped by
/// `\`, then `\` doubled again (the value is a string) and `%` as `%%` (field codes). `None` for a control character
/// (a line break would end the entry).
pub fn exec_argument(path: &str) -> Option<String> {
    if path.chars().any(char::is_control) {
        return None;
    }
    let mut quoted = String::from("\"");
    for c in path.chars() {
        if matches!(c, '"' | '`' | '$' | '\\') {
            quoted.push('\\');
        }
        quoted.push(c);
    }
    quoted.push('"');
    Some(quoted.replace('\\', "\\\\").replace('%', "%%"))
}

/// The content of the `.desktop` file; `Icon` only with an icon path.
pub fn desktop_entry(appimage: &str, icon: Option<&str>) -> Option<String> {
    let mut text = format!(
        "[Desktop Entry]\n\
         Type=Application\n\
         Name={PRODUCT_NAME}\n\
         Comment=Galivelop Shared Dealer\n\
         Exec={}\n\
         Terminal=false\n\
         Categories=Development;\n",
        exec_argument(appimage)?
    );
    if let Some(icon) = icon {
        if icon.chars().any(char::is_control) {
            return None;
        }
        text.push_str(&format!("Icon={}\n", icon.replace('\\', "\\\\")));
    }
    Some(text)
}

/// Writes the `.desktop` file for the AppImage of `env` (`APPIMAGE`), or `Ok(None)` when it is not an AppImage.
pub fn write_desktop_entry(
    env: &dyn Fn(&str) -> Option<String>,
    icon: Option<&Path>,
) -> Result<Option<PathBuf>, SetupError> {
    let (Some(file), Some(appimage)) = (desktop_file(env), env("APPIMAGE")) else {
        return Ok(None);
    };
    let icon = icon.map(|path| path.to_string_lossy().into_owned());
    let content = desktop_entry(&appimage, icon.as_deref()).ok_or_else(|| SetupError {
        path: PathBuf::from(&appimage),
        cause: "a control character in the path".into(),
    })?;
    write_atomic(&file, content.as_bytes(), false)?;
    Ok(Some(file))
}
