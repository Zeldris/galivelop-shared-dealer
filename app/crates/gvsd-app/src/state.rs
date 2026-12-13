//! What the app remembers between runs: the last Repo chosen (`dirs::config_dir()/gvsd-app/state.json`).
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

use crate::tokens::ThemeChoice;

/// The remembered state.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct AppState {
    /// The last Repo chosen, `owner/name`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub repo: Option<String>,
    /// The theme chosen in Ajustes; `System` follows the system.
    #[serde(default, skip_serializing_if = "is_system")]
    pub theme: ThemeChoice,
}

fn is_system(theme: &ThemeChoice) -> bool {
    *theme == ThemeChoice::System
}

/// The file of the state; the tests give one of their own.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StateFile {
    path: PathBuf,
}

impl StateFile {
    /// The state file at `path`.
    pub fn new(path: impl Into<PathBuf>) -> Self {
        Self { path: path.into() }
    }

    /// The file of the person's configuration folder, if the system has one.
    pub fn default_location() -> Option<Self> {
        dirs::config_dir().map(|dir| Self::new(dir.join("gvsd-app").join("state.json")))
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    /// The state saved; a missing or unreadable file is the empty state (it only remembers a choice).
    pub fn load(&self) -> AppState {
        fs::read_to_string(&self.path)
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default()
    }

    /// Saves `state`, creating its folder.
    pub fn save(&self, state: &AppState) -> io::Result<()> {
        if let Some(dir) = self.path.parent() {
            fs::create_dir_all(dir)?;
        }
        let text = serde_json::to_string_pretty(state).map_err(io::Error::other)?;
        fs::write(&self.path, text + "\n")
    }
}
