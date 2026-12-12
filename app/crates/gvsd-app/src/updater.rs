//! VER-1, step 2b: installing a new version from the app, according to the package it came in.
//!
//! After an update the next start already leaves everything current, with no code of its own here:
//! - the copy of the CLI by version: `setup.rs` (`facts`) calls `gvsd_setup::install_cli(.., CARGO_PKG_VERSION)` in
//!   Preparación, so the first start of the new version copies its `cli/<version>/` and removes the old one;
//! - the launchers: `setup.rs` (`launchers`) rewrites them over that copy in the same check;
//! - the registration of the Vigía: `main.rs` calls `autostart::sync_from_settings` at every start, which writes the
//!   login entry again with the path of the running executable (the same `$APPIMAGE` after a replacement: the
//!   download is renamed over it in its own folder, so the path does not change).
use std::path::{Path, PathBuf};
use std::process::Command;

use crate::update::{
    Platform, UpdateError, Version, download, fetch_text, pick_package, release_url, verify_sha256,
};

/// What installing does once the package is checked, by [`Platform`].
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Plan {
    /// Replace the AppImage in place and start the new one.
    ReplaceAndRestart,
    /// Run the NSIS installer and close the app so it can replace the files.
    RunInstallerAndExit,
    /// Hand the `.deb` to the system installer; the app stays open.
    OpenPackage,
}

pub fn plan(platform: Platform) -> Plan {
    match platform {
        Platform::LinuxAppImage => Plan::ReplaceAndRestart,
        Platform::Windows => Plan::RunInstallerAndExit,
        Platform::LinuxDeb => Plan::OpenPackage,
    }
}

/// How an install ended, for the message.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Installed {
    /// The app is restarting (or closing) to finish.
    Restarting,
    /// The system installer was opened; the app stays.
    Opened,
}

/// Installs a version (blocks: it downloads). The real one is [`Real`]; tests inject another.
pub trait Installer: Send + Sync {
    fn install(&self, version: Version) -> Result<Installed, String>;
}

/// The network and the launching, apart so that the flow runs without them.
pub trait Net {
    fn text(&self, url: &str) -> Result<String, UpdateError>;
    fn get(&self, url: &str, dest: &Path) -> Result<(), UpdateError>;
}

struct Web;

impl Net for Web {
    fn text(&self, url: &str) -> Result<String, UpdateError> {
        fetch_text(url)
    }
    fn get(&self, url: &str, dest: &Path) -> Result<(), UpdateError> {
        download(url, dest)
    }
}

/// Downloads and checks the package of `version` for `platform`. For an AppImage the download goes next to
/// `target` (its real file, when `target` is a symlink) and, once checked, is renamed over it: the result is
/// `target`, and a bad hash touches nothing. Otherwise the package goes to `work` (a private folder, see
/// [`private_work_dir`]) and the checked file is returned.
pub fn fetch_package(
    net: &dyn Net,
    version: Version,
    platform: Platform,
    work: &Path,
    target: Option<&Path>,
) -> Result<PathBuf, UpdateError> {
    let tag = version.tag();
    let sums = net.text(&release_url(&tag, "SHA256SUMS"))?;
    let (name, hash) = pick_package(&sums, platform)
        .ok_or_else(|| UpdateError::Network(format!("no package for this system in {tag}")))?;
    let url = release_url(&tag, &name);
    if let (Plan::ReplaceAndRestart, Some(target)) = (plan(platform), target) {
        let real = std::fs::canonicalize(target).unwrap_or_else(|_| target.to_path_buf());
        let mut file = real.as_os_str().to_os_string();
        file.push(".download");
        let dest = PathBuf::from(file);
        // A leftover of an earlier failed try (never followed: `remove_file` removes a link, not its target).
        let _ = std::fs::remove_file(&dest);
        let result = net
            .get(&url, &dest)
            .and_then(|()| verify_sha256(&dest, &hash))
            .and_then(|()| make_executable(&dest).map_err(UpdateError::from))
            .and_then(|()| std::fs::rename(&dest, &real).map_err(UpdateError::from));
        return match result {
            Ok(()) => Ok(target.to_path_buf()),
            Err(e) => {
                let _ = std::fs::remove_file(&dest);
                Err(e)
            }
        };
    }
    let dest = work.join(&name);
    match net
        .get(&url, &dest)
        .and_then(|()| verify_sha256(&dest, &hash))
    {
        Ok(()) => Ok(dest),
        Err(e) => {
            let _ = std::fs::remove_file(&dest);
            Err(e)
        }
    }
}

fn make_executable(path: &Path) -> std::io::Result<()> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o755))?;
    }
    #[cfg(not(unix))]
    let _ = path;
    Ok(())
}

/// A new folder of its own for one download, inside `base` (created 0700 on Unix, like the folder itself):
/// never the shared temporary folder, where another user could plant or swap the file between check and launch.
pub fn private_work_dir(base: &Path) -> std::io::Result<PathBuf> {
    let mut builder = std::fs::DirBuilder::new();
    builder.recursive(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::DirBuilderExt;
        builder.mode(0o700);
    }
    builder.create(base)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(base, std::fs::Permissions::from_mode(0o700))?;
    }
    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = base.join(format!("{}-{stamp}", std::process::id()));
    builder.recursive(false);
    builder.create(&dir)?;
    Ok(dir)
}

/// The real installer: downloads, checks, installs and, where the plan says so, starts the new one and exits.
pub struct Real;

impl Installer for Real {
    fn install(&self, version: Version) -> Result<Installed, String> {
        let appimage = std::env::var_os("APPIMAGE").map(PathBuf::from);
        let platform = Platform::current(appimage.is_some());
        let base = dirs::cache_dir()
            .ok_or_else(|| "no cache folder for the download".to_string())?
            .join("gvsd-app")
            .join("updates");
        let work = private_work_dir(&base).map_err(|e| format!("{}: {e}", base.display()))?;
        // `path` is inside `work` (or the AppImage itself): the same file checked is the one launched.
        let path = fetch_package(&Web, version, platform, &work, appimage.as_deref())
            .map_err(|e| e.to_string())?;
        match plan(platform) {
            Plan::ReplaceAndRestart => {
                Command::new(&path).spawn().map_err(|e| {
                    format!(
                        "La versión nueva ya está instalada en {}, pero no se pudo arrancar ({e}): ciérrala y ábrela a mano.",
                        path.display()
                    )
                })?;
                std::process::exit(0)
            }
            Plan::RunInstallerAndExit => {
                Command::new(&path)
                    .spawn()
                    .map_err(|e| format!("{}: {e}", path.display()))?;
                std::process::exit(0)
            }
            Plan::OpenPackage => {
                Command::new("xdg-open")
                    .arg(&path)
                    .spawn()
                    .map_err(|e| format!("xdg-open: {e}"))?;
                Ok(Installed::Opened)
            }
        }
    }
}

/// The version of this build, to compare with what the Vigía found.
pub fn current() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;

    struct Fake {
        sums: String,
        body: &'static [u8],
        asked: RefCell<Vec<String>>,
    }

    impl Net for Fake {
        fn text(&self, url: &str) -> Result<String, UpdateError> {
            self.asked.borrow_mut().push(url.to_owned());
            Ok(self.sums.clone())
        }
        fn get(&self, url: &str, dest: &Path) -> Result<(), UpdateError> {
            self.asked.borrow_mut().push(url.to_owned());
            use std::io::Write;
            crate::update::create_private(dest)?.write_all(self.body)?;
            Ok(())
        }
    }

    fn hex(bytes: &[u8]) -> String {
        use sha2::{Digest, Sha256};
        Sha256::digest(bytes)
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect()
    }

    fn dir(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("gvsd-updater-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn the_plan_follows_the_platform() {
        assert_eq!(plan(Platform::LinuxAppImage), Plan::ReplaceAndRestart);
        assert_eq!(plan(Platform::Windows), Plan::RunInstallerAndExit);
        assert_eq!(plan(Platform::LinuxDeb), Plan::OpenPackage);
    }

    #[test]
    fn an_appimage_with_the_right_hash_replaces_the_target() {
        let d = dir("ok");
        let target = d.join("app.AppImage");
        std::fs::write(&target, b"old").unwrap();
        let fake = Fake {
            sums: format!("{}  GVSDealer-0.4.0.AppImage\n", hex(b"new")),
            body: b"new",
            asked: RefCell::default(),
        };
        let got = fetch_package(
            &fake,
            Version(0, 4, 0),
            Platform::LinuxAppImage,
            &d,
            Some(&target),
        );
        assert_eq!(got.unwrap(), target);
        assert_eq!(std::fs::read(&target).unwrap(), b"new");
        assert!(!d.join("app.AppImage.download").exists());
        assert!(!d.join("app.AppImage.new").exists());
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(&target).unwrap().permissions().mode();
            assert_eq!(mode & 0o777, 0o755);
        }
        assert!(fake.asked.borrow()[0].ends_with("/v0.4.0/SHA256SUMS"));
    }

    #[test]
    fn a_wrong_hash_touches_nothing_and_says_so() {
        let d = dir("bad");
        let target = d.join("app.AppImage");
        std::fs::write(&target, b"old").unwrap();
        let fake = Fake {
            sums: format!("{}  GVSDealer-0.4.0.AppImage\n", hex(b"other")),
            body: b"new",
            asked: RefCell::default(),
        };
        let err = fetch_package(
            &fake,
            Version(0, 4, 0),
            Platform::LinuxAppImage,
            &d,
            Some(&target),
        )
        .unwrap_err();
        assert!(matches!(err, UpdateError::HashMismatch { .. }), "{err}");
        assert_eq!(std::fs::read(&target).unwrap(), b"old");
        assert!(!d.join("app.AppImage.download").exists());
        assert!(!d.join("app.AppImage.new").exists());
    }

    #[test]
    fn a_deb_is_downloaded_and_checked_in_the_work_folder() {
        let d = dir("deb");
        let fake = Fake {
            sums: format!("{}  gvsd-app_0.4.0_amd64.deb\n", hex(b"pkg")),
            body: b"pkg",
            asked: RefCell::default(),
        };
        let got = fetch_package(&fake, Version(0, 4, 0), Platform::LinuxDeb, &d, None).unwrap();
        assert_eq!(got, d.join("gvsd-app_0.4.0_amd64.deb"));
    }

    #[cfg(unix)]
    #[test]
    fn a_symlinked_appimage_replaces_the_real_file() {
        let d = dir("link");
        let real = d.join("real.AppImage");
        let link = d.join("app.AppImage");
        std::fs::write(&real, b"old").unwrap();
        std::os::unix::fs::symlink(&real, &link).unwrap();
        let fake = Fake {
            sums: format!("{}  GVSDealer-0.4.0.AppImage\n", hex(b"new")),
            body: b"new",
            asked: RefCell::default(),
        };
        let got = fetch_package(
            &fake,
            Version(0, 4, 0),
            Platform::LinuxAppImage,
            &d,
            Some(&link),
        );
        assert_eq!(got.unwrap(), link);
        assert!(
            std::fs::symlink_metadata(&link)
                .unwrap()
                .file_type()
                .is_symlink()
        );
        assert_eq!(std::fs::read(&real).unwrap(), b"new");
    }

    #[test]
    fn a_package_name_with_a_path_is_refused() {
        let d = dir("path");
        for bad in ["../x.deb", "/tmp/gvsd-evil.deb"] {
            let fake = Fake {
                sums: format!("{}  {bad}\n", hex(b"pkg")),
                body: b"pkg",
                asked: RefCell::default(),
            };
            let err =
                fetch_package(&fake, Version(0, 4, 0), Platform::LinuxDeb, &d, None).unwrap_err();
            assert!(err.to_string().contains("no package"), "{err}");
            assert_eq!(fake.asked.borrow().len(), 1, "{bad}");
        }
    }

    #[test]
    fn the_work_folder_is_new_and_private() {
        let d = dir("work");
        let base = d.join("updates");
        let a = private_work_dir(&base).unwrap();
        let b = private_work_dir(&base).unwrap();
        assert_ne!(a, b);
        assert!(a.starts_with(&base));
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            for p in [&base, &a] {
                let mode = std::fs::metadata(p).unwrap().permissions().mode();
                assert_eq!(mode & 0o777, 0o700, "{}", p.display());
            }
        }
        // The download never follows a planted link.
        #[cfg(unix)]
        {
            let planted = a.join("x.deb");
            std::os::unix::fs::symlink(d.join("victim"), &planted).unwrap();
            assert!(crate::update::create_private(&planted).is_err());
            assert!(!d.join("victim").exists());
        }
    }

    #[test]
    fn no_package_for_the_system_is_an_error() {
        let d = dir("none");
        let fake = Fake {
            sums: String::new(),
            body: b"",
            asked: RefCell::default(),
        };
        assert!(fetch_package(&fake, Version(0, 4, 0), Platform::Windows, &d, None).is_err());
    }
}
