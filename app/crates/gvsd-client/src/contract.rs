//! The documents `gvsd … --json` prints on success: `gvsd.repos/1`, `gvsd.inbox/1`, `gvsd.list/1`,
//! `gvsd.message/1` (schemas in `gvsd/schemas/`) and the answer of a write (h3-cli.md §Salida y errores).
//!
//! Faithful to the schemas: optional fields are `Option` (or `false`/empty when the schema says the field only
//! appears when it is true or non-empty). They are read tolerantly on purpose, so that a newer CLI does not break
//! an older app:
//!
//! - unknown fields are ignored (no `deny_unknown_fields`): a field added to a contract is not an error;
//! - every enum of the schemas has an `Other(String)` variant that keeps the value as the CLI wrote it: a new
//!   status, channel or event is shown as is instead of failing the whole document, and the app has no rule of its
//!   own about it (no domain logic here: these are only names).
use serde::Deserialize;

/// Defines a string enum of a schema with an `Other` variant for values this app does not know yet.
macro_rules! wire_enum {
    ($(#[$meta:meta])* $name:ident { $($variant:ident => $text:literal),+ $(,)? }) => {
        $(#[$meta])*
        #[derive(Debug, Clone, PartialEq, Eq, Hash)]
        pub enum $name {
            $($variant,)+
            /// A value of a newer CLI, kept as it came.
            Other(String),
        }

        impl $name {
            /// The value as the CLI writes it.
            pub fn as_str(&self) -> &str {
                match self {
                    $(Self::$variant => $text,)+
                    Self::Other(text) => text,
                }
            }
        }

        impl From<String> for $name {
            fn from(text: String) -> Self {
                match text.as_str() {
                    $($text => Self::$variant,)+
                    _ => Self::Other(text),
                }
            }
        }

        impl<'de> Deserialize<'de> for $name {
            fn deserialize<D: serde::Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
                String::deserialize(deserializer).map(Self::from)
            }
        }

        impl std::fmt::Display for $name {
            fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
                f.write_str(self.as_str())
            }
        }
    };
}

wire_enum!(
    /// The Canal of a message.
    Channel { Request => "request", Notice => "notice", Announcement => "announcement" }
);

wire_enum!(
    /// The Tipo de petición of a request.
    RequestType {
        Contrato => "contrato",
        Version => "version",
        Integracion => "integracion",
        Activo => "activo",
        Alta => "alta",
        Otro => "otro",
    }
);

wire_enum!(
    /// The effective status of a message.
    Status {
        Open => "open",
        Waiting => "waiting",
        Seen => "seen",
        Accepted => "accepted",
        Delivered => "delivered",
        Closed => "closed",
        Rejected => "rejected",
        Withdrawn => "withdrawn",
        Published => "published",
    }
);

wire_enum!(
    /// The part the acting repo plays in an item of its inbox.
    Role { Destination => "destination", Origin => "origin" }
);

wire_enum!(
    /// What an item of the inbox waits for from the acting repo.
    PendingAction { Ack => "ack", Decide => "decide", Deliver => "deliver", Close => "close" }
);

wire_enum!(
    /// Who wrote an event or a reply.
    ActorKind { Agent => "agent", Person => "person" }
);

wire_enum!(
    /// The name of an event.
    EventName {
        Created => "created",
        Ack => "ack",
        Accept => "accept",
        Reject => "reject",
        Deliver => "deliver",
        Close => "close",
        Withdraw => "withdraw",
        Reply => "reply",
        Wait => "wait",
    }
);

wire_enum!(
    /// What `inbox --ack` did.
    AckOutcome { Acked => "acked", Unchanged => "unchanged" }
);

/// `gvsd.repos/1`: what `repo list --json` gives.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Repos {
    pub kind: String,
    pub repos: Vec<Repo>,
    /// The refresh failed and the local clone was read.
    #[serde(default)]
    pub stale: bool,
    /// When `stale`, the last instant the clone was up to date.
    #[serde(default)]
    pub synced: Option<String>,
}

/// `gvsd.repo/1`: a registered repo.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Repo {
    pub kind: String,
    /// `owner/name`.
    pub repo: String,
    pub short: String,
    pub added: String,
    /// The repos whose announcements it receives.
    pub subscriptions: Vec<String>,
}

/// `gvsd.inbox/1`: what `inbox --json --repo R` gives.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Inbox {
    pub kind: String,
    pub repo: String,
    pub at: String,
    pub items: Vec<InboxItem>,
    #[serde(default)]
    pub stale: bool,
    #[serde(default)]
    pub synced: Option<String>,
    /// Only with `--ack`.
    #[serde(default)]
    pub ack: Option<InboxAck>,
}

/// A message that still asks something of the acting repo.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct InboxItem {
    pub id: String,
    pub short: String,
    pub channel: Channel,
    /// Only for requests.
    #[serde(default)]
    pub request_type: Option<RequestType>,
    pub status: Status,
    pub role: Role,
    pub action: PendingAction,
    pub from: String,
    pub to: String,
    pub title: String,
    pub created: String,
    pub updated: String,
    /// How many replies its thread has.
    pub replies: u64,
    /// The Repo of the last event of the message (its creation, a reply or a move); `None` from a CLI older than
    /// the field.
    #[serde(default)]
    pub last_by: Option<String>,
}

/// What `inbox --ack` wrote.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct InboxAck {
    pub action: AckOutcome,
    pub messages: Vec<AckedMessage>,
    /// `None` when nothing was written.
    pub commit: Option<String>,
    pub attempts: Option<u32>,
}

/// A message `inbox --ack` acknowledged.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct AckedMessage {
    pub message: String,
    pub short: String,
}

/// `gvsd.list/1`: what `list --json` gives.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct MessageList {
    pub kind: String,
    pub at: String,
    /// Always present here, unlike in the other documents.
    pub stale: bool,
    #[serde(default)]
    pub synced: Option<String>,
    pub items: Vec<Message>,
}

/// `gvsd.message/1`: what `show --json` gives and each item of a list.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Message {
    pub kind: String,
    pub id: String,
    pub short: String,
    pub channel: Channel,
    #[serde(default)]
    pub request_type: Option<RequestType>,
    /// The effective status (`waiting` while its wait is not met).
    pub status: Status,
    pub from: String,
    /// Every channel but announcements.
    #[serde(default)]
    pub to: Option<String>,
    pub title: String,
    #[serde(default)]
    pub body: Option<String>,
    /// Only announcements.
    #[serde(default)]
    pub version: Option<String>,
    pub created: String,
    pub updated: String,
    #[serde(default)]
    pub wait: Option<Wait>,
    #[serde(default)]
    pub delivery: Option<Delivery>,
    pub replies: Vec<Reply>,
    /// Every event of the message by `at`, applied or ignored.
    pub events: Vec<EventEntry>,
    /// Only in `show`.
    #[serde(default)]
    pub stale: bool,
    #[serde(default)]
    pub synced: Option<String>,
}

/// A version wait of a request.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Wait {
    pub repo: String,
    pub version: String,
    pub met: bool,
}

/// The delivery of a request: the schema allows exactly one of the three.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Delivery {
    #[serde(default)]
    pub commit: Option<String>,
    #[serde(default)]
    pub version: Option<String>,
    #[serde(default)]
    pub file: Option<String>,
}

/// A reply in the thread.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Reply {
    pub repo: String,
    pub actor: ActorKind,
    pub at: String,
    pub text: String,
}

/// An event of the message. An invalid event only has `id`, `applied` and `reason`.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct EventEntry {
    /// `None` when the event file had no readable id.
    pub id: Option<String>,
    #[serde(default)]
    pub event: Option<EventName>,
    #[serde(default)]
    pub at: Option<String>,
    #[serde(default)]
    pub repo: Option<String>,
    #[serde(default)]
    pub actor: Option<Actor>,
    #[serde(default)]
    pub text: Option<String>,
    pub applied: bool,
    /// Why it was ignored: the code of the core.
    #[serde(default)]
    pub reason: Option<String>,
}

/// Who wrote an event and through what.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Actor {
    pub kind: ActorKind,
    pub via: String,
    /// The git `user.email` of whoever wrote the event (v0.4); absent in older events.
    #[serde(default)]
    pub email: Option<String>,
}

/// What `init --json` prints (no `kind` and no schema: it is the document of `gvsd/cli.py` `init`).
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Init {
    /// The remote of the data repo.
    pub data: String,
    /// The local clone.
    pub clone: String,
    pub branch: String,
    /// The mark was written by this call.
    pub created: bool,
    /// `null` when the privacy was not checked.
    #[serde(default)]
    pub private: Option<bool>,
    /// Whether the remote was saved in `config.json`.
    pub stored: bool,
}

/// What a write (`ack`, `accept`, `reject`, `close`, `withdraw`, `reply`, `send`…) answers.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct WriteAnswer {
    /// The message id.
    pub message: String,
    pub short: String,
    pub event: EventName,
    pub event_id: String,
    /// The status after the event.
    pub status: Status,
    /// Optional so that a write that changes nothing (`null`, as in `repo add`) is not a broken answer.
    #[serde(default)]
    pub commit: Option<String>,
    #[serde(default)]
    pub attempts: Option<u32>,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_known_value_becomes_its_variant() {
        let status: Status = serde_json::from_str(r#""accepted""#).expect("a status");
        assert_eq!(status, Status::Accepted);
        assert_eq!(status.as_str(), "accepted");
    }

    #[test]
    fn a_value_of_a_newer_cli_is_kept_as_it_came() {
        let channel: Channel = serde_json::from_str(r#""broadcast""#).expect("any string");
        assert_eq!(channel, Channel::Other("broadcast".into()));
        assert_eq!(channel.to_string(), "broadcast");
    }

    #[test]
    fn an_enum_that_is_not_a_string_is_refused() {
        let failed = serde_json::from_str::<Status>("3").expect_err("not a string");
        assert!(failed.to_string().contains("expected a string"), "{failed}");
    }

    #[test]
    fn an_unknown_field_is_ignored() {
        let answer: WriteAnswer = serde_json::from_str(
            r#"{"message":"m","short":"P-000001","event":"ack","event_id":"e","status":"seen",
                "commit":null,"attempts":null,"new_field":1}"#,
        )
        .expect("a write answer");
        assert_eq!((answer.commit, answer.attempts), (None, None));
    }

    #[test]
    fn an_inbox_item_of_a_cli_without_last_by_reads() {
        let item: InboxItem = serde_json::from_str(
            r#"{"id":"m","short":"P-000001","channel":"request","request_type":"contrato","status":"open",
                "role":"destination","action":"ack","from":"acme/a","to":"acme/b","title":"t",
                "created":"c","updated":"u","replies":0}"#,
        )
        .expect("an inbox item");
        assert_eq!(item.last_by, None);
    }
}
