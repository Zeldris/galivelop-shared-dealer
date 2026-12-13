//! VER-1: new-version check and download. Pure logic and plain I/O: no UI and no Vigía here.
//!
//! The flow: `git ls-remote --tags` output -> [`newest_after`]; the Release's `SHA256SUMS` -> [`pick_package`];
//! [`download`] the package; [`verify_sha256`]; then install ([`replace_appimage`] for an AppImage).
use std::fmt;
use std::fs;
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::time::Duration;

use sha2::{Digest, Sha256};

/// Public repository the Releases come from.
/// The public repo (tags and Releases).
pub const REPO_URL: &str = "https://github.com/Zeldris/galivelop-shared-dealer";

/// Why an update step failed. The message is shown to the person.
#[derive(Debug)]
pub enum UpdateError {
    /// The downloaded file does not match `SHA256SUMS`.
    HashMismatch { expected: String, actual: String },
    /// A network or HTTP failure, with its reason.
    Network(String),
    /// A local file failure.
    Io(io::Error),
}

impl fmt::Display for UpdateError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::HashMismatch { expected, actual } => {
                write!(f, "SHA-256 mismatch: expected {expected}, got {actual}")
            }
            Self::Network(m) => write!(f, "network error: {m}"),
            Self::Io(e) => write!(f, "file error: {e}"),
        }
    }
}

impl std::error::Error for UpdateError {}

impl From<io::Error> for UpdateError {
    fn from(e: io::Error) -> Self {
        Self::Io(e)
    }
}

/// A stable `X.Y.Z` version; the derived order is the version order.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Version(pub u32, pub u32, pub u32);

impl Version {
    /// Parses `X.Y.Z` (no `v`, no suffix); anything else is `None`.
    pub fn parse(text: &str) -> Option<Self> {
        let mut parts = text.split('.');
        let mut next = || {
            let p = parts.next()?;
            if p.is_empty() || !p.bytes().all(|b| b.is_ascii_digit()) {
                return None;
            }
            p.parse::<u32>().ok()
        };
        let v = Self(next()?, next()?, next()?);
        parts.next().is_none().then_some(v)
    }

    /// The tag name, `vX.Y.Z`.
    pub fn tag(&self) -> String {
        format!("v{}.{}.{}", self.0, self.1, self.2)
    }
}

impl fmt::Display for Version {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}.{}.{}", self.0, self.1, self.2)
    }
}

/// The stable `vX.Y.Z` tags of `git ls-remote --tags` output (`<sha>\trefs/tags/<tag>`, plus `^{}` peeled lines).
/// Pre-releases (`a`, `b`, `rc`, any suffix) are dropped; the result is sorted and without duplicates.
pub fn parse_stable_tags(ls_remote_output: &str) -> Vec<Version> {
    let mut out: Vec<Version> = ls_remote_output
        .lines()
        .filter_map(|line| {
            let name = line.split_whitespace().nth(1)?.strip_prefix("refs/tags/")?;
            Version::parse(name.strip_prefix('v')?)
        })
        .collect();
    out.sort();
    out.dedup();
    out
}

/// The highest tag strictly greater than `installed` (e.g. `env!("CARGO_PKG_VERSION")`); `None` if there is none
/// or `installed` is not `X.Y.Z`.
pub fn newest_after(installed: &str, tags: &[Version]) -> Option<Version> {
    let installed = Version::parse(installed)?;
    tags.iter().copied().filter(|v| *v > installed).max()
}

/// The package kind this install updates with.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Platform {
    LinuxAppImage,
    LinuxDeb,
    Windows,
}

impl Platform {
    /// Windows, or on Linux the AppImage when running from one (`is_appimage`), else the `.deb`.
    pub fn current(is_appimage: bool) -> Self {
        if cfg!(windows) {
            Self::Windows
        } else if is_appimage {
            Self::LinuxAppImage
        } else {
            Self::LinuxDeb
        }
    }

    fn suffix(self) -> &'static str {
        match self {
            Self::LinuxAppImage => ".AppImage",
            Self::LinuxDeb => ".deb",
            Self::Windows => "-setup.exe",
        }
    }
}

/// The package of `platform` in a `sha256sum`-format `SHA256SUMS` (`<64 hex>  <name>` or `<hex> *<name>`):
/// its file name and lowercase hash. `None` when no line matches.
pub fn pick_package(sums: &str, platform: Platform) -> Option<(String, String)> {
    sums.lines().find_map(|line| {
        let line = line.trim();
        let (hash, rest) = line.split_once(char::is_whitespace)?;
        if hash.len() != 64 || !hash.bytes().all(|b| b.is_ascii_hexdigit()) {
            return None;
        }
        let name = rest.trim_start().trim_start_matches('*');
        // Only a plain file name: it becomes a path in the download folder.
        if name.is_empty() || name.contains(['/', '\\', ':']) || name.contains("..") {
            return None;
        }
        name.ends_with(platform.suffix())
            .then(|| (name.to_string(), hash.to_ascii_lowercase()))
    })
}

/// Checks the SHA-256 of the file at `path` against `expected_hex` (case-insensitive). Reads only: on a mismatch
/// the error says both hashes and nothing has been written.
pub fn verify_sha256(path: &Path, expected_hex: &str) -> Result<(), UpdateError> {
    let mut file = fs::File::open(path)?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 64 * 1024];
    loop {
        let n = file.read(&mut buf)?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    let actual: String = hasher
        .finalize()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect();
    let expected = expected_hex.trim().to_ascii_lowercase();
    if actual == expected {
        Ok(())
    } else {
        Err(UpdateError::HashMismatch { expected, actual })
    }
}

/// Verifies `downloaded` and only then replaces `target` with it: a bad hash leaves `target` untouched.
pub fn verify_and_replace_appimage(
    downloaded: &Path,
    expected_hex: &str,
    target: &Path,
) -> Result<(), UpdateError> {
    verify_sha256(downloaded, expected_hex)?;
    replace_appimage(downloaded, target)?;
    Ok(())
}

/// Atomically replaces `target` with `downloaded`: copied to a sibling `.new` file in the same folder (so the
/// rename stays on one filesystem), made executable (0o755 on Unix), then renamed over `target`. On any failure
/// `target` is left as it was and the `.new` file is removed.
pub fn replace_appimage(downloaded: &Path, target: &Path) -> io::Result<()> {
    let mut name = target
        .file_name()
        .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidInput, "target has no file name"))?
        .to_os_string();
    name.push(".new");
    let staged: PathBuf = target.with_file_name(name);
    let result = (|| {
        fs::copy(downloaded, &staged)?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&staged, fs::Permissions::from_mode(0o755))?;
        }
        fs::rename(&staged, target)
    })();
    if result.is_err() {
        let _ = fs::remove_file(&staged);
    }
    result
}

/// URL of an asset of the Release `tag` (`vX.Y.Z`).
pub fn release_url(tag: &str, name: &str) -> String {
    format!("{REPO_URL}/releases/download/{tag}/{name}")
}

fn agent(https_only: bool) -> ureq::Agent {
    ureq::Agent::config_builder()
        .https_only(https_only)
        .timeout_global(Some(Duration::from_secs(600)))
        .build()
        .into()
}

fn get(url: &str, https_only: bool) -> Result<ureq::http::Response<ureq::Body>, UpdateError> {
    // ureq turns a 4xx/5xx into `Error::StatusCode(code)`.
    agent(https_only)
        .get(url)
        .call()
        .map_err(|e| UpdateError::Network(format!("{url}: {e}")))
}

fn fetch_text_with(url: &str, https_only: bool) -> Result<String, UpdateError> {
    get(url, https_only)?
        .body_mut()
        .read_to_string()
        .map_err(|e| UpdateError::Network(format!("{url}: {e}")))
}

fn download_with(url: &str, dest: &Path, https_only: bool) -> Result<(), UpdateError> {
    let mut response = get(url, https_only)?;
    let mut reader = response.body_mut().as_reader();
    let mut file = create_private(dest)?;
    let copied = io::copy(&mut reader, &mut file)
        .map_err(|e| UpdateError::Network(format!("{url}: {e}")))
        .and_then(|_| file.flush().map_err(UpdateError::from));
    if copied.is_err() {
        drop(file);
        let _ = fs::remove_file(dest);
    }
    copied
}

/// Creates `path` as a new file only for this user (0600 on Unix). `create_new` fails on anything already there,
/// a symlink included, so it never writes through a planted link.
pub fn create_private(path: &Path) -> io::Result<fs::File> {
    let mut options = fs::OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    options.open(path)
}

/// Downloads `url` (https only) to `dest`, a new file (see [`create_private`]); a partial file is removed on failure.
pub fn download(url: &str, dest: &Path) -> Result<(), UpdateError> {
    download_with(url, dest, true)
}

/// Fetches `url` (https only) as text, e.g. `SHA256SUMS`.
pub fn fetch_text(url: &str) -> Result<String, UpdateError> {
    fetch_text_with(url, true)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{BufRead, BufReader};
    use std::net::TcpListener;

    const EMPTY_SHA: &str = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
    const ABC_SHA: &str = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";

    fn scratch(tag: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("gvsd-update-{tag}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn tags_keep_only_stable_and_ignore_peeled() {
        let out = "aaa\trefs/tags/v0.2.0\n\
                   bbb\trefs/tags/v0.2.0^{}\n\
                   ccc\trefs/tags/v0.10.1\n\
                   ddd\trefs/tags/v0.3.0a1\n\
                   eee\trefs/tags/v0.3.0rc2\n\
                   fff\trefs/tags/v0.3.0-beta\n\
                   ggg\trefs/tags/v1.0\n\
                   hhh\trefs/tags/0.4.0\n\
                   iii\trefs/heads/v0.9.9\n";
        assert_eq!(
            parse_stable_tags(out),
            vec![Version(0, 2, 0), Version(0, 10, 1)]
        );
    }

    #[test]
    fn newest_after_is_strictly_greater_and_numeric() {
        let tags =
            parse_stable_tags("a\trefs/tags/v0.3.0\nb\trefs/tags/v0.10.0\nc\trefs/tags/v0.9.0\n");
        assert_eq!(newest_after("0.3.0", &tags), Some(Version(0, 10, 0)));
        assert_eq!(newest_after("0.10.0", &tags), None);
        assert_eq!(newest_after("0.11.0", &tags), None);
        assert_eq!(newest_after("0.3.0", &[]), None);
        assert_eq!(newest_after("nonsense", &tags), None);
        assert_eq!(Version(0, 10, 0).tag(), "v0.10.0");
    }

    #[test]
    fn pick_package_by_platform() {
        let sums = format!(
            "{a}  GVSDealer_0.4.0_amd64.AppImage\n{b} *GVSDealer_0.4.0_amd64.deb\n{c}  GVSDealer_0.4.0_x64-setup.exe\n",
            a = "A".repeat(64),
            b = "b".repeat(64),
            c = "c".repeat(64),
        );
        assert_eq!(
            pick_package(&sums, Platform::LinuxAppImage),
            Some(("GVSDealer_0.4.0_amd64.AppImage".into(), "a".repeat(64)))
        );
        assert_eq!(
            pick_package(&sums, Platform::LinuxDeb),
            Some(("GVSDealer_0.4.0_amd64.deb".into(), "b".repeat(64)))
        );
        assert_eq!(
            pick_package(&sums, Platform::Windows),
            Some(("GVSDealer_0.4.0_x64-setup.exe".into(), "c".repeat(64)))
        );
        assert_eq!(pick_package("", Platform::Windows), None);
        assert_eq!(
            pick_package(
                &format!("{}  notes.txt\n", "d".repeat(64)),
                Platform::LinuxDeb
            ),
            None
        );
        assert_eq!(pick_package("short  x.deb\n", Platform::LinuxDeb), None);
        for bad in [
            "../x.deb",
            "/tmp/x.deb",
            "a/b.deb",
            "a\\b.deb",
            "C:\\x.deb",
            "x..deb",
        ] {
            assert_eq!(
                pick_package(&format!("{}  {bad}\n", "e".repeat(64)), Platform::LinuxDeb),
                None,
                "{bad}"
            );
        }
    }

    #[test]
    fn platform_current_linux_follows_appimage_flag() {
        if cfg!(windows) {
            assert_eq!(Platform::current(true), Platform::Windows);
        } else {
            assert_eq!(Platform::current(true), Platform::LinuxAppImage);
            assert_eq!(Platform::current(false), Platform::LinuxDeb);
        }
    }

    #[test]
    fn verify_accepts_right_hash_in_any_case() {
        let dir = scratch("verify-ok");
        let f = dir.join("p");
        fs::write(&f, b"abc").unwrap();
        verify_sha256(&f, ABC_SHA).unwrap();
        verify_sha256(&f, &ABC_SHA.to_ascii_uppercase()).unwrap();
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn verify_mismatch_names_both_hashes_and_touches_nothing() {
        let dir = scratch("verify-bad");
        let f = dir.join("p");
        let target = dir.join("app.AppImage");
        fs::write(&f, b"abc").unwrap();
        fs::write(&target, b"old").unwrap();
        let err = verify_and_replace_appimage(&f, EMPTY_SHA, &target).unwrap_err();
        let msg = err.to_string();
        assert!(msg.contains(EMPTY_SHA) && msg.contains(ABC_SHA), "{msg}");
        assert_eq!(fs::read(&target).unwrap(), b"old");
        assert!(!dir.join("app.AppImage.new").exists());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn replace_swaps_target_and_makes_it_executable() {
        let dir = scratch("replace");
        let new = dir.join("dl");
        let target = dir.join("app.AppImage");
        fs::write(&new, b"new").unwrap();
        fs::write(&target, b"old").unwrap();
        replace_appimage(&new, &target).unwrap();
        assert_eq!(fs::read(&target).unwrap(), b"new");
        assert!(!dir.join("app.AppImage.new").exists());
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(
                fs::metadata(&target).unwrap().permissions().mode() & 0o777,
                0o755
            );
        }
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn replace_with_missing_source_leaves_target() {
        let dir = scratch("replace-missing");
        let target = dir.join("app.AppImage");
        fs::write(&target, b"old").unwrap();
        assert!(replace_appimage(&dir.join("nope"), &target).is_err());
        assert_eq!(fs::read(&target).unwrap(), b"old");
        assert!(!dir.join("app.AppImage.new").exists());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn release_url_shape() {
        assert_eq!(
            release_url("v0.4.0", "SHA256SUMS"),
            "https://github.com/Zeldris/galivelop-shared-dealer/releases/download/v0.4.0/SHA256SUMS"
        );
    }

    /// One-shot fake HTTP server: answers the first request with `status` and `body`; returns its base URL.
    fn serve_once(status: &'static str, body: &'static [u8]) -> String {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        std::thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            let mut reader = BufReader::new(stream.try_clone().unwrap());
            let mut line = String::new();
            while reader.read_line(&mut line).unwrap() > 2
                || line.trim().is_empty() && line.len() < 2
            {
                if line == "\r\n" {
                    break;
                }
                line.clear();
            }
            let head = format!(
                "HTTP/1.1 {status}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                body.len()
            );
            stream.write_all(head.as_bytes()).unwrap();
            stream.write_all(body).unwrap();
        });
        format!("http://127.0.0.1:{port}")
    }

    #[test]
    fn download_and_fetch_text_read_the_body() {
        let dir = scratch("download");
        let url = format!("{}/pkg", serve_once("200 OK", b"payload"));
        let dest = dir.join("pkg");
        download_with(&url, &dest, false).unwrap();
        assert_eq!(fs::read(&dest).unwrap(), b"payload");
        let url = format!("{}/SHA256SUMS", serve_once("200 OK", b"text body"));
        assert_eq!(fetch_text_with(&url, false).unwrap(), "text body");
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn download_404_reports_the_reason_and_writes_nothing() {
        let dir = scratch("download-404");
        let url = format!("{}/missing", serve_once("404 Not Found", b"nope"));
        let dest = dir.join("missing");
        let err = download_with(&url, &dest, false).unwrap_err();
        assert!(matches!(err, UpdateError::Network(_)));
        assert!(err.to_string().contains("404"), "{err}");
        assert!(!dest.exists());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn production_functions_refuse_plain_http() {
        let dir = scratch("https-only");
        let url = format!("{}/x", serve_once("200 OK", b"x"));
        assert!(fetch_text(&url).is_err());
        assert!(download(&url, &dir.join("x")).is_err());
        assert!(!dir.join("x").exists());
        fs::remove_dir_all(dir).unwrap();
    }
}
