//! The pure core of one round of the Vigía: from the Buzones of the round and what was already notified, what to
//! notify and what has been notified afterwards. It touches no disk, network or system, and it is given nothing to
//! write or acknowledge with: the Vigía never gives an Acuse (v0.3, decisions 1 and 4).
//!
//! First round (empty state): everything in the Buzones is news, so it is notified in one single Notificación
//! («y N más» past the third line) instead of staying silent about what the person has not seen.
//!
//! News is a message that enters the Buzón, or one whose action or last update changed because of the other side:
//! what the person did herself (her Acuse, accepting, her reply) is never notified back to her (see [`own_move`]).
use std::collections::BTreeMap;

use gvsd_client::contract::{Inbox, InboxItem, PendingAction, Role};
use serde::{Deserialize, Serialize};

use crate::strings;

/// How many messages the body of a Notificación names before «y N más».
pub const MAX_LINES: usize = 3;

/// What was notified of a message: the action it asked for and its last update.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Seen {
    pub action: String,
    pub updated: String,
}

/// What the Vigía already notified, by Repo and message id; saved as JSON in a local file (not in the data repo).
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Notified(pub BTreeMap<String, BTreeMap<String, Seen>>);

impl Notified {
    /// The state as the JSON of its file.
    pub fn to_json(&self) -> String {
        serde_json::to_string(self).unwrap_or_else(|_| "{}".to_string())
    }

    /// The state of a file's content; anything unreadable is an empty state.
    pub fn from_json(text: &str) -> Self {
        serde_json::from_str(text).unwrap_or_default()
    }
}

/// The text of a Notificación.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Notification {
    pub title: String,
    pub body: String,
}

/// The result of a round.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Round {
    /// One single Notificación for everything that changed, if anything did.
    pub notification: Option<Notification>,
    /// The state to keep for the next round.
    pub notified: Notified,
}

/// One round: `inboxes` are the Buzones by Repo in the order asked (an `Err` is a Repo with an error or without
/// network); `before` is what was notified. A Repo with an error brings nothing and keeps its state; a message that
/// left the Buzón is forgotten without notifying.
pub fn round<E>(inboxes: &[(String, Result<Inbox, E>)], before: &Notified) -> Round {
    let mut after = Notified::default();
    let mut news: Vec<&InboxItem> = Vec::new();
    for (repo, result) in inboxes {
        let Ok(inbox) = result else {
            if let Some(kept) = before.0.get(repo) {
                after.0.insert(repo.clone(), kept.clone());
            }
            continue;
        };
        let known = before.0.get(repo);
        let seen = after.0.entry(repo.clone()).or_default();
        for item in &inbox.items {
            let state = Seen {
                action: item.action.as_str().to_string(),
                updated: item.updated.clone(),
            };
            let new = match known.and_then(|known| known.get(&item.id)) {
                None => true,
                Some(old) => *old != state && !own_move(item, old),
            };
            if new {
                news.push(item);
            }
            seen.insert(item.id.clone(), state);
        }
        if seen.is_empty() {
            after.0.remove(repo);
        }
    }
    // The same message can be in the Buzón of two Repos: it is named once.
    let mut ids = std::collections::BTreeSet::new();
    news.retain(|item| ids.insert(item.id.as_str()));
    Round {
        notification: notification(&news),
        notified: after,
    }
}

/// Whether the change of `item` since `before` is a move of the Repo of the Buzón itself: its Acuse, accepting, its
/// reply. With `last_by` (the Repo of the last event), whether that Repo is this side of the message; from a CLI
/// without it, only the two moves of the Destination that change its action: `ack` to `decide` (its Acuse) and
/// `decide` to `deliver` (accepting); a reply of its own then still counts as news.
pub fn own_move(item: &InboxItem, before: &Seen) -> bool {
    let me = match item.role {
        Role::Destination => &item.to,
        Role::Origin => &item.from,
        Role::Other(_) => return false,
    };
    if let Some(by) = &item.last_by {
        return by == me;
    }
    item.role == Role::Destination
        && matches!(
            (before.action.as_str(), &item.action),
            ("ack", PendingAction::Decide) | ("decide", PendingAction::Deliver)
        )
}

fn notification(news: &[&InboxItem]) -> Option<Notification> {
    if news.is_empty() {
        return None;
    }
    let mut lines: Vec<String> = news
        .iter()
        .take(MAX_LINES)
        .map(|item| strings::notification_line(&item.channel, &item.from, &item.title))
        .collect();
    if news.len() > MAX_LINES {
        lines.push(strings::notification_more(news.len() - MAX_LINES));
    }
    Some(Notification {
        title: strings::notification_title(news.len()),
        body: lines.join("\n"),
    })
}

#[cfg(test)]
mod tests {
    use gvsd_client::contract::{Channel, Status};

    use super::*;

    /// A message to `yo` from `origen-<id>`, last moved by its Origin.
    fn item(id: &str, action: PendingAction, updated: &str) -> InboxItem {
        InboxItem {
            id: id.to_string(),
            short: id.to_string(),
            channel: Channel::Request,
            request_type: None,
            status: Status::Open,
            role: Role::Destination,
            action,
            from: format!("origen-{id}"),
            to: "yo".to_string(),
            title: format!("titulo {id}"),
            created: "2026-01-01".to_string(),
            updated: updated.to_string(),
            replies: 0,
            last_by: Some(format!("origen-{id}")),
        }
    }

    /// `item` last moved by `by`.
    fn by(mut item: InboxItem, by: Option<&str>) -> InboxItem {
        item.last_by = by.map(str::to_string);
        item
    }

    /// What `next` notifies after a round that saw `first`.
    fn after(first: InboxItem, next: InboxItem) -> Vec<String> {
        let before = round(&[inbox("a", vec![first])], &Notified::default()).notified;
        lines(&round(&[inbox("a", vec![next])], &before))
    }

    fn inbox(repo: &str, items: Vec<InboxItem>) -> (String, Result<Inbox, String>) {
        let inbox = Inbox {
            kind: "gvsd.inbox/1".to_string(),
            repo: repo.to_string(),
            at: "2026-01-01".to_string(),
            items,
            stale: false,
            synced: None,
            ack: None,
        };
        (repo.to_string(), Ok(inbox))
    }

    fn lines(round: &Round) -> Vec<String> {
        round
            .notification
            .as_ref()
            .map(|n| n.body.lines().map(str::to_string).collect())
            .unwrap_or_default()
    }

    #[test]
    fn a_new_entry_is_notified_and_remembered() {
        let first = round(
            &[inbox("a", vec![item("M1", PendingAction::Decide, "t1")])],
            &Notified::default(),
        );
        let note = first.notification.expect("notification");
        assert_eq!(note.title, "Novedad en el Buzón");
        assert_eq!(note.body, "Petición de origen-M1: titulo M1");
        assert_eq!(first.notified.0["a"]["M1"].action, "decide");
    }

    #[test]
    fn the_notification_names_the_canal() {
        for (channel, name) in [
            (Channel::Request, "Petición"),
            (Channel::Notice, "Aviso"),
            (Channel::Announcement, "Anuncio"),
            (Channel::Change, "Cambio de contrato"),
            (Channel::Proposal, "Propuesta"),
        ] {
            let mut change = item("M1", PendingAction::Ack, "t1");
            change.channel = channel;
            let first = round(&[inbox("a", vec![change])], &Notified::default());
            let body = first.notification.expect("notification").body;
            assert_eq!(body, format!("{name} de origen-M1: titulo M1"));
        }
    }

    #[test]
    fn a_change_from_the_other_side_is_notified() {
        let line = ["Petición de origen-M1: titulo M1"];
        // The Origin replies in the thread of a Petición to this Repo.
        assert_eq!(
            after(
                item("M1", PendingAction::Decide, "t1"),
                item("M1", PendingAction::Decide, "t2")
            ),
            line
        );
        // The Destination replies in the thread of a delivered Petición of this Repo.
        let mut delivered = item("M1", PendingAction::Close, "t2");
        delivered.role = Role::Origin;
        delivered.from = "yo".to_string();
        delivered.to = "destino".to_string();
        let mut replied = by(delivered.clone(), Some("destino"));
        replied.updated = "t3".to_string();
        assert_eq!(after(delivered, replied), ["Petición de yo: titulo M1"]);
        // A CLI without `last_by`: a change that is not one of the moves of the Destination is news.
        assert_eq!(
            after(
                by(item("M1", PendingAction::Decide, "t1"), None),
                by(item("M1", PendingAction::Decide, "t2"), None)
            ),
            line
        );
    }

    #[test]
    fn her_own_reply_is_not_notified() {
        assert!(
            after(
                item("M1", PendingAction::Decide, "t1"),
                by(item("M1", PendingAction::Decide, "t2"), Some("yo"))
            )
            .is_empty()
        );
    }

    #[test]
    fn her_own_acuse_is_not_notified() {
        let acked = item("M1", PendingAction::Decide, "t2");
        assert!(
            after(
                item("M1", PendingAction::Ack, "t1"),
                by(acked.clone(), Some("yo"))
            )
            .is_empty()
        );
        // Also from a CLI without `last_by`.
        assert!(
            after(
                by(item("M1", PendingAction::Ack, "t1"), None),
                by(acked, None)
            )
            .is_empty()
        );
    }

    #[test]
    fn accepting_is_not_notified() {
        let accepted = item("M1", PendingAction::Deliver, "t2");
        assert!(
            after(
                item("M1", PendingAction::Decide, "t1"),
                by(accepted.clone(), Some("yo"))
            )
            .is_empty()
        );
        assert!(
            after(
                by(item("M1", PendingAction::Decide, "t1"), None),
                by(accepted, None)
            )
            .is_empty()
        );
    }

    #[test]
    fn a_move_of_her_own_is_remembered_so_the_next_change_compares_with_it() {
        let before = round(
            &[inbox("a", vec![item("M1", PendingAction::Ack, "t1")])],
            &Notified::default(),
        )
        .notified;
        let acked = round(
            &[inbox(
                "a",
                vec![by(item("M1", PendingAction::Decide, "t2"), Some("yo"))],
            )],
            &before,
        );
        assert_eq!(acked.notification, None);
        assert_eq!(acked.notified.0["a"]["M1"].action, "decide");
        let replied = round(
            &[inbox("a", vec![item("M1", PendingAction::Decide, "t3")])],
            &acked.notified,
        );
        assert_eq!(lines(&replied), ["Petición de origen-M1: titulo M1"]);
    }

    #[test]
    fn nothing_new_is_silent_and_keeps_the_state() {
        let inboxes = [inbox("a", vec![item("M1", PendingAction::Ack, "t1")])];
        let before = round(&inboxes, &Notified::default()).notified;
        let again = round(&inboxes, &before);
        assert_eq!(again.notification, None);
        assert_eq!(again.notified, before);
    }

    #[test]
    fn more_than_three_say_how_many_more() {
        let items = (1..=5)
            .map(|n| item(&format!("M{n}"), PendingAction::Ack, "t1"))
            .collect();
        let first = round(&[inbox("a", items)], &Notified::default());
        let note = first.notification.clone().expect("notification");
        assert_eq!(note.title, "5 novedades en el Buzón");
        assert_eq!(
            lines(&first),
            [
                "Petición de origen-M1: titulo M1",
                "Petición de origen-M2: titulo M2",
                "Petición de origen-M3: titulo M3",
                "y 2 más"
            ]
        );
    }

    #[test]
    fn a_repo_with_an_error_brings_nothing_and_keeps_its_state() {
        let before = round(
            &[
                inbox("a", vec![item("M1", PendingAction::Ack, "t1")]),
                inbox("b", vec![item("M2", PendingAction::Ack, "t1")]),
            ],
            &Notified::default(),
        )
        .notified;
        let down: (String, Result<Inbox, String>) = ("a".to_string(), Err("sin red".to_string()));
        let next = round(
            &[down, inbox("b", vec![item("M2", PendingAction::Ack, "t1")])],
            &before,
        );
        assert_eq!(next.notification, None);
        assert_eq!(next.notified, before);
    }

    #[test]
    fn a_message_that_leaves_the_buzon_is_forgotten_without_notifying() {
        let before = round(
            &[inbox("a", vec![item("M1", PendingAction::Ack, "t1")])],
            &Notified::default(),
        )
        .notified;
        let next = round(&[inbox("a", vec![])], &before);
        assert_eq!(next.notification, None);
        assert_eq!(next.notified, Notified::default());
        // If it comes back, it is news again.
        let back = round(
            &[inbox("a", vec![item("M1", PendingAction::Ack, "t1")])],
            &next.notified,
        );
        assert!(back.notification.is_some());
    }

    #[test]
    fn the_order_is_the_one_of_the_inputs_and_the_state_survives_json() {
        let inboxes = [
            inbox("b", vec![item("M9", PendingAction::Ack, "t1")]),
            inbox("a", vec![item("M1", PendingAction::Ack, "t1")]),
        ];
        let first = round(&inboxes, &Notified::default());
        assert_eq!(
            lines(&first),
            [
                "Petición de origen-M9: titulo M9",
                "Petición de origen-M1: titulo M1"
            ]
        );
        assert_eq!(
            Notified::from_json(&first.notified.to_json()),
            first.notified
        );
        assert_eq!(Notified::from_json("not json"), Notified::default());
        assert_eq!(round(&inboxes, &first.notified).notification, None);
    }
}
