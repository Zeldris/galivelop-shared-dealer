//! The pure core of one round of the Vigía: from the Buzones of the round and what was already notified, what to
//! notify and what has been notified afterwards. It touches no disk, network or system, and it is given nothing to
//! write or acknowledge with: the Vigía never gives an Acuse (v0.3, decisions 1 and 4).
//!
//! First round (empty state): everything in the Buzones is news, so it is notified in one single Notificación
//! («y N más» past the third line) instead of staying silent about what the person has not seen.
use std::collections::BTreeMap;

use gvsd_client::contract::{Inbox, InboxItem};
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
            if known.and_then(|known| known.get(&item.id)) != Some(&state) {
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

fn notification(news: &[&InboxItem]) -> Option<Notification> {
    if news.is_empty() {
        return None;
    }
    let mut lines: Vec<String> = news
        .iter()
        .take(MAX_LINES)
        .map(|item| strings::notification_line(&item.from, &item.title))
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
    use gvsd_client::contract::{Channel, PendingAction, Role, Status};

    use super::*;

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
        }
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
        assert_eq!(note.body, "origen-M1: titulo M1");
        assert_eq!(first.notified.0["a"]["M1"].action, "decide");
    }

    #[test]
    fn a_change_of_action_or_update_is_notified() {
        let before = round(
            &[inbox("a", vec![item("M1", PendingAction::Decide, "t1")])],
            &Notified::default(),
        )
        .notified;
        let action = round(
            &[inbox("a", vec![item("M1", PendingAction::Deliver, "t1")])],
            &before,
        );
        assert_eq!(lines(&action), ["origen-M1: titulo M1"]);
        let updated = round(
            &[inbox("a", vec![item("M1", PendingAction::Decide, "t2")])],
            &before,
        );
        assert_eq!(lines(&updated), ["origen-M1: titulo M1"]);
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
                "origen-M1: titulo M1",
                "origen-M2: titulo M2",
                "origen-M3: titulo M3",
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
            ["origen-M9: titulo M9", "origen-M1: titulo M1"]
        );
        assert_eq!(
            Notified::from_json(&first.notified.to_json()),
            first.notified
        );
        assert_eq!(Notified::from_json("not json"), Notified::default());
        assert_eq!(round(&inboxes, &first.notified).notification, None);
    }
}
