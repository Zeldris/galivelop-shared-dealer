//! The seam between the app and the `gvsd` CLI: the types of its `--json` contracts and the launcher, no UI.
pub mod contract;
pub mod error;
pub mod launcher;

pub use contract::{Inbox, Inboxes, Message, MessageList, Repos, WriteAnswer};
pub use error::{CliError, ErrorAnswer};
pub use launcher::{CallError, Gvsd, Launcher, ListFilters, kill_group, no_window, own_group};
