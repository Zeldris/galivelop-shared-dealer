//! VER-1, step 2b: installing a new version from the app, according to the package it came in.
//!
//! After an update the next start already leaves everything current, with no code of its own here:
//! - the copy of the CLI by version: `setup.rs` (`facts`) calls `gvsd_setup::install_cli(.., CARGO_PKG_VERSION)` in
//!   Preparación, so the first start of the new version copies its `cli/<version>/` and removes the old one;
//! - the launchers: `setup.rs` (`launchers`) rewrites them over that copy in the same check;
//! - the registration of the Vigía: `main.rs` calls `autostart::sync_from_settings` at every start, which writes the
//!   login entry again with the path of the running executable (the same `$APPIMAGE` after a replacement).
use std::path::{Path, PathBuf};
use std::process::Command;

use crate::update::{
    Platform, UpdateError, Version, download, fetch_text, pick_package, release_url,
    verify_and_replace_appimage, verify_sha256,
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

/// Downloads and checks the package of `version` for `platform`. For an AppImage it is also put in place of
/// `target` (and nothing is touched if the hash does not match); otherwise the checked file is returned.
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
    let dest = match (plan(platform), target) {
        (Plan::ReplaceAndRestart, Some(target)) => {
            let mut file = target.as_os_str().to_os_string();
            file.push(".download");
            PathBuf::from(file)
        }
        _ => work.join(&name),
    };
    let result =
        net.get(&release_url(&tag, &name), &dest)
            .and_then(|()| match (plan(platform), target) {
                (Plan::ReplaceAndRestart, Some(target)) => {
                    verify_and_replace_appimage(&dest, &hash, target)
                }
                _ => verify_sha256(&dest, &hash),
            });
    match result {
        Ok(()) => Ok(dest),
        Err(e) => {
            let _ = std::fs::remove_file(&dest);
            Err(e)
        }
    }
}

/// The real installer: downloads, checks, installs and, where the plan says so, starts the new one and exits.
pub struct Real;

impl Installer for Real {
    fn install(&self, version: Version) -> Result<Installed, String> {
        let appimage = std::env::var_os("APPIMAGE").map(PathBuf::from);
        let platform = Platform::current(appimage.is_some());
        let work = std::env::temp_dir();
        let path = fetch_package(&Web, version, platform, &work, appimage.as_deref())
            .map_err(|e| e.to_string())?;
        match plan(platform) {
            Plan::ReplaceAndRestart => {
                Command::new(&path)
                    .spawn()
                    .map_err(|e| format!("{}: {e}", path.display()))?;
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
            std::fs::write(dest, self.body)?;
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
        assert!(got.is_ok(), "{got:?}");
        assert_eq!(std::fs::read(&target).unwrap(), b"new");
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
