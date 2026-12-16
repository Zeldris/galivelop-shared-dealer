//! Each fixture of `tests/fixtures/` (real CLI output, written by `tests/test_app_fixtures.py`) reads into its type.
use std::fs;
use std::path::PathBuf;

use gvsd_client::contract::{
    ActorKind, Channel, EventName, PendingAction, RequestType, Role, Status,
};
use gvsd_client::{ErrorAnswer, Inbox, MessageList, Repos, WriteAnswer};
use serde::de::DeserializeOwned;

fn folder() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures")
}

fn read<T: DeserializeOwned>(name: &str) -> T {
    let path = folder().join(name);
    let text = fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    serde_json::from_str(&text).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

#[test]
fn every_fixture_has_a_test_here() {
    let mut names: Vec<String> = fs::read_dir(folder())
        .expect("the fixtures folder")
        .map(|entry| {
            entry
                .expect("an entry")
                .file_name()
                .to_string_lossy()
                .into_owned()
        })
        .collect();
    names.sort();
    assert_eq!(
        names,
        [
            "error-not-allowed.json",
            "inbox.json",
            "init.json",
            "list.json",
            "repos.json",
            "show-files.json",
            "show.json",
            "write-ack.json",
            "write-reply.json",
            "write-send.json",
        ]
    );
}

#[test]
fn the_init_answer_reads_with_its_flags() {
    let init: gvsd_client::contract::Init = read("init.json");
    assert_eq!(init.branch, "main");
    assert_eq!(
        (init.created, init.stored, init.private),
        (false, true, None)
    );
}

#[test]
fn the_repos_read_with_their_subscriptions() {
    let repos: Repos = read("repos.json");
    assert_eq!(repos.kind, "gvsd.repos/1");
    assert!(!repos.stale);
    let shorts: Vec<&str> = repos.repos.iter().map(|r| r.short.as_str()).collect();
    assert_eq!(shorts, ["gart", "grun"]);
    assert_eq!(repos.repos[1].subscriptions, ["acme/gart"]);
}

#[test]
fn the_inbox_reads_a_request_to_decide_and_a_notice_to_ack() {
    let inbox: Inbox = read("inbox.json");
    assert_eq!((inbox.repo.as_str(), inbox.stale), ("acme/gart", false));
    assert_eq!(inbox.ack, None);
    let [request, notice] = inbox.items.as_slice() else {
        panic!("two items: {:?}", inbox.items);
    };
    assert_eq!(request.channel, Channel::Request);
    assert_eq!(request.request_type, Some(RequestType::Contrato));
    assert_eq!(
        (&request.status, &request.role, &request.action),
        (&Status::Seen, &Role::Destination, &PendingAction::Decide)
    );
    assert_eq!(request.replies, 1);
    // The request was last moved by its Destination (its reply), the notice by its Origin (its creation).
    assert_eq!(request.last_by.as_deref(), Some("acme/gart"));
    assert_eq!(notice.last_by.as_deref(), Some("acme/galivelop-grun"));
    assert_eq!(notice.channel, Channel::Notice);
    assert_eq!(notice.request_type, None);
    assert_eq!(notice.action, PendingAction::Ack);
}

#[test]
fn the_list_reads_the_three_channels() {
    let list: MessageList = read("list.json");
    assert_eq!(list.kind, "gvsd.list/1");
    assert!(!list.stale);
    let channels: Vec<&Channel> = list.items.iter().map(|m| &m.channel).collect();
    assert_eq!(
        channels,
        [&Channel::Request, &Channel::Notice, &Channel::Announcement]
    );
    let announcement = &list.items[2];
    assert_eq!(
        (announcement.version.as_deref(), announcement.to.as_deref()),
        (Some("0.4"), None)
    );
    assert_eq!(announcement.status, Status::Published);
}

#[test]
fn the_detail_reads_its_thread_and_events() {
    let message: gvsd_client::Message = read("show.json");
    assert_eq!(message.kind, "gvsd.message/1");
    assert_eq!(message.body.as_deref(), Some("The fields of the contract."));
    assert_eq!(
        (message.wait.as_ref(), message.delivery.as_ref()),
        (None, None)
    );
    assert_eq!(message.replies.len(), 1);
    assert_eq!(message.replies[0].actor, ActorKind::Agent);
    let events: Vec<Option<&EventName>> = message.events.iter().map(|e| e.event.as_ref()).collect();
    assert_eq!(
        events,
        [
            Some(&EventName::Created),
            Some(&EventName::Ack),
            Some(&EventName::Reply)
        ]
    );
    assert!(
        message
            .events
            .iter()
            .all(|e| e.applied && e.reason.is_none())
    );
    let actor = message.events[0].actor.as_ref().expect("an actor");
    assert_eq!(
        (&actor.kind, actor.via.as_str()),
        (&ActorKind::Agent, "gvsd-app")
    );
}

#[test]
fn the_write_answers_read_with_the_status_after_the_event() {
    for (name, event, status) in [
        ("write-send.json", EventName::Created, Status::Open),
        ("write-ack.json", EventName::Ack, Status::Seen),
        ("write-reply.json", EventName::Reply, Status::Seen),
    ] {
        let answer: WriteAnswer = read(name);
        assert_eq!((&answer.event, &answer.status), (&event, &status), "{name}");
        assert_eq!(answer.attempts, Some(1), "{name}");
        assert_eq!(answer.commit.as_deref().map(str::len), Some(40), "{name}");
    }
}

#[test]
fn the_refusal_reads_with_its_code_and_reason() {
    let answer: ErrorAnswer = read("error-not-allowed.json");
    assert_eq!(answer.error.code, "not_allowed");
    assert_eq!(answer.error.reason.as_deref(), Some("wrong_repo"));
    assert!(answer.error.message.contains("(wrong_repo)"));
}

#[test]
fn the_actor_email_is_optional() {
    use gvsd_client::contract::Actor;
    let with: Actor =
        serde_json::from_str(r#"{"kind":"human","via":"cli","email":"ana@example.org"}"#).unwrap();
    assert_eq!(with.email.as_deref(), Some("ana@example.org"));
    let without: Actor = serde_json::from_str(r#"{"kind":"agent","via":"gvsd-app"}"#).unwrap();
    assert_eq!(without.email, None);
}

#[test]
fn a_message_without_the_v0_5_fields_reads_with_empty_lists() {
    let message: gvsd_client::Message = read("show.json");
    assert!(message.pieces.is_empty() && message.files.is_empty() && message.returns.is_empty());
}

#[test]
fn a_delivered_request_reads_its_pieces_files_and_return() {
    let message: gvsd_client::Message = read("show-files.json");
    let keys: Vec<&str> = message.pieces.iter().map(|p| p.key.as_str()).collect();
    assert_eq!(keys, ["73", "74", "75"]);
    let logo = &message.pieces[0];
    assert_eq!(
        (logo.format.as_deref(), logo.width, logo.height),
        (Some("png"), Some(512), Some(512))
    );
    assert_eq!(logo.path.as_deref(), Some("assets/logo.png"));
    let hero = &message.pieces[1];
    assert_eq!(
        (hero.width, hero.height, &hero.format),
        (Some(1920), None, &None)
    );
    let files: Vec<(&str, u64, bool)> = message
        .files
        .iter()
        .map(|f| (f.path.as_str(), f.size, f.candidate))
        .collect();
    assert_eq!(
        files,
        [
            ("e/73.png", 6, false),
            ("e/74/a.txt", 9, true),
            ("e/74/b.txt", 2048, true),
            ("e/75.svg", 6, false)
        ]
    );
    assert_eq!(message.files[1].piece.as_deref(), Some("74"));
    let [giving_back] = message.returns.as_slice() else {
        panic!("one return: {:?}", message.returns);
    };
    assert_eq!(giving_back.reason, "The logo has the wrong colours");
    assert_eq!(giving_back.actor, ActorKind::Agent);
    let returns: Vec<_> = message
        .events
        .iter()
        .filter(|e| e.event == Some(EventName::Return))
        .collect();
    assert_eq!(returns.len(), 1);
    assert_eq!(returns[0].text, None);
}
