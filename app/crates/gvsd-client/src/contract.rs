//! The documents `gvsd … --json` prints on success: `gvsd.repos/1`, `gvsd.inbox/1`,
//! `gvsd.inboxes/1`, `gvsd.list/1`, `gvsd.message/1` (schemas in `gvsd/schemas/`) and the answer of a write (h3-cli.md §Salida y errores).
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
            /// Every value this version of the contract knows, as the CLI writes it.
            pub const VALUES: &'static [&'static str] = &[$($text),+];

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
    Channel {
        Request => "request",
        Notice => "notice",
        Announcement => "announcement",
        Change => "change",
        Proposal => "proposal",
    }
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
        Consulta => "consulta",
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
        Deferred => "deferred",
        Applied => "applied",
    }
);

wire_enum!(
    /// The part the acting repo plays in an item of its inbox.
    Role { Destination => "destination", Origin => "origin" }
);

wire_enum!(
    /// What an item of the inbox waits for from the acting repo.
    PendingAction {
        Ack => "ack",
        Decide => "decide",
        Deliver => "deliver",
        Close => "close",
        Adapt => "adapt",
        Answer => "answer",
        Publish => "publish",
        Apply => "apply",
    }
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
        Return => "return",
        Agree => "agree",
        Object => "object",
        Publish => "publish",
        Adapt => "adapt",
        Defer => "defer",
        Apply => "apply",
        Deadline => "deadline",
    }
);

wire_enum!(
    /// What a Consumer of a change of contract has answered so far.
    ConsumerResponse {
        Pending => "pending",
        Seen => "seen",
        Agreed => "agreed",
        Objected => "objected",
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

/// `gvsd.inboxes/1`: what `inbox --all --json` gives.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Inboxes {
    pub kind: String,
    pub at: String,
    /// One per Repo of `repo list`, in its order.
    pub inboxes: Vec<Inbox>,
    /// The refresh failed and the local clone was read.
    #[serde(default)]
    pub stale: bool,
    /// When `stale`, the last instant the clone was up to date.
    #[serde(default)]
    pub synced: Option<String>,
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
    /// The effective status (`waiting` while its wait is neither met nor fallen).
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
    /// While `status` is `waiting`, the status it goes back to (v0.8); `None` otherwise.
    #[serde(default)]
    pub back_to: Option<Status>,
    #[serde(default)]
    pub delivery: Option<Delivery>,
    pub replies: Vec<Reply>,
    /// The Piezas asked for (v0.5); empty when the document does not carry the field.
    #[serde(default)]
    pub pieces: Vec<Piece>,
    /// The files of the current Entrega (v0.5); empty when there are none.
    #[serde(default)]
    pub files: Vec<DeliveredFile>,
    /// The Devoluciones of the message (v0.5), oldest first.
    #[serde(default)]
    pub returns: Vec<Return>,
    /// The contract a change of contract (v0.6) touches.
    #[serde(default)]
    pub contract: Option<ContractChange>,
    /// The draft of the new contract (v0.6).
    #[serde(default)]
    pub draft: Option<Draft>,
    /// What the Dueño published (v0.6); `None` while it is not.
    #[serde(default)]
    pub published: Option<Published>,
    /// How the change was closed by hand (v0.6); `None` if not, or if the last adaptation closed it.
    #[serde(default)]
    pub closed: Option<Closed>,
    /// The Consumers of a change of contract and what each answered (v0.6); empty in the other channels.
    #[serde(default)]
    pub consumers: Vec<ConsumerState>,
    /// The paths a Consulta asks about (v0.7); empty otherwise.
    #[serde(default)]
    pub paths: Vec<String>,
    /// The commit a Consulta or a Propuesta points at (v0.7).
    #[serde(default)]
    pub commit: Option<String>,
    /// The deadline of a request (v0.7 for a Consulta; any type since RET-1).
    #[serde(default)]
    pub deadline: Option<String>,
    /// The repos a Propuesta touches (v0.7).
    #[serde(default)]
    pub repos: Vec<String>,
    /// Why the Propuesta was rejected or deferred (v0.7).
    #[serde(default)]
    pub reason: Option<String>,
    /// The version in which a Propuesta was applied (v0.7).
    #[serde(default)]
    pub applied_version: Option<String>,
    /// Every event of the message by `at`, applied or ignored.
    pub events: Vec<EventEntry>,
    /// Only in `show`.
    #[serde(default)]
    pub stale: bool,
    #[serde(default)]
    pub synced: Option<String>,
}

/// `wait` of a request: a version wait (`repo` and `version`) or, since v0.8, a message wait (`message`, with
/// `short` and `status` when the reader can see that message). The schema allows one of the two shapes.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Wait {
    #[serde(default)]
    pub repo: Option<String>,
    #[serde(default)]
    pub version: Option<String>,
    /// The id of the message waited for.
    #[serde(default)]
    pub message: Option<String>,
    #[serde(default)]
    pub short: Option<String>,
    /// The status of the message waited for.
    #[serde(default)]
    pub status: Option<Status>,
    pub met: bool,
    /// The message waited for was rejected or withdrawn; only present when true.
    #[serde(default)]
    pub fell: bool,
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
    /// The text answer of a Consulta (v0.7).
    #[serde(default)]
    pub answer: Option<String>,
}

/// A reply in the thread.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Reply {
    pub repo: String,
    pub actor: ActorKind,
    pub at: String,
    pub text: String,
    /// The Consumer whose Objeción this reply of the Dueño answers (v0.6).
    #[serde(default)]
    pub objection: Option<String>,
}

/// `contract` of a change of contract.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ContractChange {
    pub current: String,
    pub next: String,
    pub breaking: bool,
}

/// `draft` of a change of contract: the commit that holds the new schema and its path in it.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Draft {
    pub commit: String,
    pub schema: String,
}

/// `published` of a change of contract: the schema allows `commit` or `version`, one of them.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Published {
    #[serde(default)]
    pub commit: Option<String>,
    #[serde(default)]
    pub version: Option<String>,
    pub at: String,
    /// The Consumers that had not answered when it was published.
    #[serde(default)]
    pub without: Vec<String>,
    /// The Consumers that objected when it was published.
    #[serde(default)]
    pub despite: Vec<String>,
    #[serde(default)]
    pub reason: Option<String>,
}

/// `closed` of a change of contract.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Closed {
    pub at: String,
    pub reason: String,
}

/// A Consumer of a change of contract.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ConsumerState {
    pub repo: String,
    pub response: ConsumerResponse,
    /// The reason of its Conformidad or Objeción.
    #[serde(default)]
    pub reason: Option<String>,
    /// Only for an Objeción: whether the Dueño already answered it.
    #[serde(default)]
    pub answered: Option<bool>,
    #[serde(default)]
    pub adapted: Option<Adapted>,
}

/// How a Consumer adapted: one of `commit`, `version` or `dropped`.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Adapted {
    #[serde(default)]
    pub commit: Option<String>,
    #[serde(default)]
    pub version: Option<String>,
    /// The schema only writes it when true.
    #[serde(default)]
    pub dropped: bool,
    pub at: String,
}

/// A whole number of the schemas (`"type": "integer"`), which also accepts `1.0` and `1e3`: serde_json reads those
/// as floats, so a plain `u64` would refuse them. Negatives, fractions and anything that is not a number fail.
fn integer<'de, D: serde::Deserializer<'de>>(deserializer: D) -> Result<u64, D::Error> {
    use serde::de::{Error, Unexpected, Visitor};

    /// The largest integer the schemas allow (`2^53 - 1`): the one a float holds exactly.
    const MAX: f64 = 9_007_199_254_740_991.0;

    struct Whole;
    impl Visitor<'_> for Whole {
        type Value = u64;

        fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("a whole number that is not negative")
        }

        fn visit_u64<E: Error>(self, value: u64) -> Result<u64, E> {
            Ok(value)
        }

        fn visit_i64<E: Error>(self, value: i64) -> Result<u64, E> {
            u64::try_from(value).map_err(|_| E::invalid_value(Unexpected::Signed(value), &self))
        }

        fn visit_f64<E: Error>(self, value: f64) -> Result<u64, E> {
            if value.fract() == 0.0 && (0.0..=MAX).contains(&value) {
                Ok(value as u64)
            } else {
                Err(E::invalid_value(Unexpected::Float(value), &self))
            }
        }
    }
    deserializer.deserialize_any(Whole)
}

/// Like [`integer`], for an optional field (absent or `null` is `None`).
fn optional_integer<'de, D: serde::Deserializer<'de>>(
    deserializer: D,
) -> Result<Option<u64>, D::Error> {
    #[derive(Deserialize)]
    struct Wrapped(#[serde(deserialize_with = "integer")] u64);
    Option::<Wrapped>::deserialize(deserializer).map(|value| value.map(|Wrapped(n)| n))
}

/// A Pieza asked for by a request `activo`.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Piece {
    pub key: String,
    pub description: String,
    #[serde(default)]
    pub format: Option<String>,
    #[serde(default, deserialize_with = "optional_integer")]
    pub width: Option<u64>,
    #[serde(default, deserialize_with = "optional_integer")]
    pub height: Option<u64>,
    /// Where it will end up in the Origen; only informative.
    #[serde(default)]
    pub path: Option<String>,
}

/// A file of the current Entrega.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct DeliveredFile {
    /// Relative to the root of the Destino.
    pub path: String,
    /// In bytes.
    #[serde(deserialize_with = "integer")]
    pub size: u64,
    pub sha256: String,
    /// The `key` of the Pieza it belongs to.
    #[serde(default)]
    pub piece: Option<String>,
    /// A Candidata of its Pieza (the schema only writes it when true).
    #[serde(default)]
    pub candidate: bool,
}

/// A Devolución: the Origen sent a delivered request back.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Return {
    pub repo: String,
    pub actor: ActorKind,
    pub at: String,
    pub reason: String,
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

/// What a write (`ack`, `accept`, `reject`, `close`, `withdraw`, `reply`, `send`, `agree`, `object`…) answers.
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
    #[test]
    fn the_values_list_every_variant_and_only_them() {
        use super::{Channel, Status};
        assert_eq!(Channel::VALUES.len(), 5);
        assert_eq!(Status::VALUES.len(), 11);
        for text in Channel::VALUES {
            assert!(!matches!(
                Channel::from((*text).to_owned()),
                Channel::Other(_)
            ));
        }
        for text in Status::VALUES {
            assert!(!matches!(
                Status::from((*text).to_owned()),
                Status::Other(_)
            ));
        }
    }

    use super::*;

    #[test]
    fn the_values_of_v0_7_become_their_variants() {
        for (text, ok) in [
            (
                r#""proposal""#,
                Channel::from("proposal".to_owned()) == Channel::Proposal,
            ),
            (
                r#""consulta""#,
                RequestType::from("consulta".to_owned()) == RequestType::Consulta,
            ),
            (
                r#""deferred""#,
                Status::from("deferred".to_owned()) == Status::Deferred,
            ),
            (
                r#""applied""#,
                Status::from("applied".to_owned()) == Status::Applied,
            ),
            (
                r#""apply""#,
                PendingAction::from("apply".to_owned()) == PendingAction::Apply,
            ),
            (
                r#""defer""#,
                EventName::from("defer".to_owned()) == EventName::Defer,
            ),
            (
                r#""apply""#,
                EventName::from("apply".to_owned()) == EventName::Apply,
            ),
        ] {
            assert!(ok, "{text}");
        }
    }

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

    fn message(extra: &str) -> String {
        format!(
            r#"{{"kind":"gvsd.message/1","id":"m","short":"P-000001","channel":"request","status":"open",
                "from":"acme/a","to":"acme/b","title":"t","created":"c","updated":"u","replies":[],
                "events":[]{extra}}}"#
        )
    }

    fn file_size(size: &str) -> Result<u64, serde_json::Error> {
        let text = format!(r#"{{"path":"a","size":{size},"sha256":"s"}}"#);
        serde_json::from_str::<DeliveredFile>(&text).map(|file| file.size)
    }

    #[test]
    fn a_message_of_the_0_4_reads_with_empty_lists() {
        let parsed: Message = serde_json::from_str(&message("")).expect("a 0.4 message");
        assert_eq!(
            (parsed.pieces, parsed.files, parsed.returns),
            (vec![], vec![], vec![])
        );
    }

    #[test]
    fn the_pieces_files_and_returns_of_the_0_5_read() {
        let extra = r#","pieces":[{"key":"73","description":"d","format":"png","width":512,"height":1.0,"path":"p"},
                                   {"key":"74","description":"e"}],
            "files":[{"path":"a","size":6,"sha256":"s","piece":"73"},
                     {"path":"b","size":0,"sha256":"s","piece":"74","candidate":true}],
            "returns":[{"repo":"acme/a","actor":"person","at":"t","reason":"why"}]"#;
        let parsed: Message = serde_json::from_str(&message(extra)).expect("a 0.5 message");
        let [first, second] = parsed.pieces.as_slice() else {
            panic!("two pieces")
        };
        assert_eq!(
            (first.format.as_deref(), first.width, first.height),
            (Some("png"), Some(512), Some(1))
        );
        assert_eq!(
            (second.width, second.height, &second.path),
            (None, None, &None)
        );
        assert_eq!(
            parsed.files.iter().map(|f| f.candidate).collect::<Vec<_>>(),
            [false, true]
        );
        assert_eq!(parsed.returns[0].reason, "why");
        assert_eq!(parsed.returns[0].actor, ActorKind::Person);
    }

    #[test]
    fn the_return_event_is_known() {
        let name: EventName = serde_json::from_str(r#""return""#).expect("an event");
        assert_eq!(name, EventName::Return);
    }

    #[test]
    fn a_whole_float_reads_as_the_integer_the_schema_accepts() {
        assert_eq!(file_size("1").expect("1"), 1);
        assert_eq!(file_size("1.0").expect("1.0"), 1);
        assert_eq!(file_size("2048.0").expect("2048.0"), 2048);
        assert_eq!(file_size("1e3").expect("1e3"), 1000);
        assert_eq!(file_size("0").expect("0"), 0);
        assert_eq!(
            file_size("9007199254740991").expect("max"),
            9_007_199_254_740_991
        );
    }

    #[test]
    fn a_fraction_a_negative_or_text_is_refused_with_its_reason() {
        for (size, reason) in [
            ("1.5", "invalid value: floating point `1.5`"),
            ("-1", "invalid value: integer `-1`"),
            ("-1.0", "invalid value: floating point `-1.0`"),
            ("1e300", "invalid value: floating point"),
            ("\"12\"", "invalid type: string \"12\""),
            ("null", "invalid type: null"),
        ] {
            let failed = file_size(size).expect_err(size);
            assert!(failed.to_string().contains(reason), "{size}: {failed}");
        }
    }

    #[test]
    fn a_piece_measure_follows_the_same_rule() {
        let piece = |width: &str| {
            serde_json::from_str::<Piece>(&format!(
                r#"{{"key":"k","description":"d","width":{width}}}"#
            ))
        };
        assert_eq!(piece("3.0").expect("3.0").width, Some(3));
        assert_eq!(piece("null").expect("null").width, None);
        let failed = piece("0.5").expect_err("a fraction");
        assert!(failed.to_string().contains("whole number"), "{failed}");
    }
}
