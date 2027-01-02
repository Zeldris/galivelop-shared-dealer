//! Each fixture of `tests/fixtures/` (real CLI output, written by `tests/test_app_fixtures.py`) reads into its type.
use std::fs;
use std::path::PathBuf;

use gvsd_client::contract::{
    ActorKind, Channel, ConsumerResponse, EventName, PendingAction, RequestType, Role, Status, Wait,
};
use gvsd_client::{ErrorAnswer, Inbox, Inboxes, MessageList, Repos, WriteAnswer};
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
            "change-error-agree.json",
            "change-inbox-consumer-ack.json",
            "change-inbox-consumer-adapt.json",
            "change-inbox-consumer-decide.json",
            "change-inbox-owner-answer.json",
            "change-inbox-owner-publish.json",
            "change-show-adapted-commit-dropped.json",
            "change-show-adapted.json",
            "change-show-closed.json",
            "change-show-published.json",
            "change-show-seen.json",
            "change-show.json",
            "change-write-adapt-commit.json",
            "change-write-adapt-dropped.json",
            "change-write-adapt.json",
            "change-write-agree.json",
            "change-write-change.json",
            "change-write-close.json",
            "change-write-object.json",
            "change-write-publish.json",
            "consulta-inbox.json",
            "consulta-show-answered.json",
            "consulta-show.json",
            "error-not-allowed.json",
            "inbox.json",
            "inboxes.json",
            "init.json",
            "list.json",
            "proposal-inbox-ack.json",
            "proposal-inbox-apply.json",
            "proposal-inbox-decide.json",
            "proposal-list.json",
            "proposal-show-applied.json",
            "proposal-show-deferred.json",
            "proposal-write-apply.json",
            "proposal-write-propose.json",
            "repos.json",
            "show-files.json",
            "show-wait-message.json",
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
fn the_inboxes_read_one_inbox_per_repo_equal_to_the_single_one() {
    let inboxes: Inboxes = read("inboxes.json");
    let repos: Repos = read("repos.json");
    let names: Vec<&str> = inboxes.inboxes.iter().map(|i| i.repo.as_str()).collect();
    let expected: Vec<&str> = repos.repos.iter().map(|r| r.repo.as_str()).collect();
    assert_eq!(names, expected);
    let single: Inbox = read("inbox.json");
    let same = inboxes.inboxes.iter().find(|i| i.repo == single.repo);
    assert_eq!(same, Some(&single));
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

#[test]
fn the_change_inboxes_read_their_channel_short_id_and_action() {
    for (name, repo, role, action) in [
        (
            "change-inbox-consumer-ack.json",
            "acme/gworld",
            Role::Destination,
            PendingAction::Ack,
        ),
        (
            "change-inbox-consumer-decide.json",
            "acme/gworld",
            Role::Destination,
            PendingAction::Decide,
        ),
        (
            "change-inbox-consumer-adapt.json",
            "acme/gvoice",
            Role::Destination,
            PendingAction::Adapt,
        ),
        (
            "change-inbox-owner-answer.json",
            "acme/galivelop-runtime",
            Role::Origin,
            PendingAction::Answer,
        ),
        (
            "change-inbox-owner-publish.json",
            "acme/galivelop-runtime",
            Role::Origin,
            PendingAction::Publish,
        ),
    ] {
        let inbox: Inbox = read(name);
        assert_eq!(inbox.repo, repo, "{name}");
        let [item] = inbox.items.as_slice() else {
            panic!("{name}: one item: {:?}", inbox.items);
        };
        assert_eq!(item.channel, Channel::Change, "{name}");
        assert!(item.short.starts_with("C-"), "{name}: {}", item.short);
        assert_eq!((&item.role, &item.action), (&role, &action), "{name}");
        assert_eq!(item.request_type, None, "{name}");
        assert!(!item.to.is_empty(), "{name}");
    }
}

#[test]
fn a_change_in_the_middle_of_its_cycle_reads_contract_draft_and_consumers() {
    let message: gvsd_client::Message = read("change-show.json");
    assert_eq!(
        (message.channel.clone(), message.status.clone()),
        (Channel::Change, Status::Open)
    );
    assert_eq!(message.to, None);
    let contract = message.contract.as_ref().expect("a contract");
    assert_eq!(
        (
            contract.current.as_str(),
            contract.next.as_str(),
            contract.breaking
        ),
        ("grun.lock/1", "grun.lock/2", true)
    );
    let draft = message.draft.as_ref().expect("a draft");
    assert_eq!(draft.schema, "schemas/grun.lock.2.json");
    assert_eq!(draft.commit.len(), 40);
    assert_eq!((&message.published, &message.closed), (&None, &None));
    let consumers: Vec<_> = message
        .consumers
        .iter()
        .map(|c| {
            (
                c.repo.as_str(),
                &c.response,
                c.reason.as_deref(),
                c.answered,
            )
        })
        .collect();
    assert_eq!(
        consumers,
        [
            ("acme/gvoice", &ConsumerResponse::Agreed, Some("fine"), None),
            (
                "acme/gworld",
                &ConsumerResponse::Objected,
                Some("worlds reads pid on Windows"),
                Some(true)
            ),
        ]
    );
    let [reply] = message.replies.as_slice() else {
        panic!("one reply: {:?}", message.replies);
    };
    assert_eq!(reply.objection.as_deref(), Some("acme/gworld"));
    let names: Vec<Option<&EventName>> = message.events.iter().map(|e| e.event.as_ref()).collect();
    assert!(names.contains(&Some(&EventName::Agree)) && names.contains(&Some(&EventName::Object)));
}

#[test]
fn a_published_change_reads_what_was_published_and_how_each_consumer_adapted() {
    let published: gvsd_client::Message = read("change-show-published.json");
    assert_eq!(published.status, Status::Published);
    let at = published.published.as_ref().expect("published");
    assert_eq!(at.commit.as_deref().map(str::len), Some(40));
    assert_eq!(
        (&at.version, &at.without, &at.despite, &at.reason),
        (&None, &vec![], &vec![], &None)
    );
    assert!(published.consumers.iter().all(|c| c.adapted.is_none()));
    assert!(
        published
            .events
            .iter()
            .any(|e| e.event == Some(EventName::Publish))
    );

    let adapted: gvsd_client::Message = read("change-show-adapted.json");
    let done = adapted.consumers[0].adapted.as_ref().expect("adapted");
    assert_eq!(
        (
            done.version.as_deref(),
            done.commit.as_deref(),
            done.dropped
        ),
        (Some("1.0"), None, false)
    );
    assert_eq!(adapted.consumers[1].adapted, None);
    assert!(
        adapted
            .events
            .iter()
            .any(|e| e.event == Some(EventName::Adapt))
    );
}

#[test]
fn the_change_writes_read_with_the_status_after_the_event() {
    for (name, event, status) in [
        ("change-write-change.json", EventName::Created, Status::Open),
        ("change-write-agree.json", EventName::Agree, Status::Open),
        ("change-write-object.json", EventName::Object, Status::Open),
        (
            "change-write-adapt.json",
            EventName::Adapt,
            Status::Published,
        ),
    ] {
        let answer: WriteAnswer = read(name);
        assert_eq!((&answer.event, &answer.status), (&event, &status), "{name}");
        assert!(answer.short.starts_with("C-"), "{name}");
        assert_eq!(answer.commit.as_deref().map(str::len), Some(40), "{name}");
    }
}

#[test]
fn the_refusal_of_a_change_write_reads_with_its_reason() {
    let answer: ErrorAnswer = read("change-error-agree.json");
    assert_eq!(answer.error.code, "not_allowed");
    assert_eq!(answer.error.reason.as_deref(), Some("wrong_repo"));
    assert!(answer.error.message.contains("not a consumer"));
}

#[test]
fn a_0_5_document_reads_the_same_with_the_change_fields_empty() {
    let message: gvsd_client::Message = read("show.json");
    assert_eq!(
        (
            &message.contract,
            &message.draft,
            &message.published,
            &message.closed
        ),
        (&None, &None, &None, &None)
    );
    assert!(message.consumers.is_empty());
    assert_eq!(message.replies[0].objection, None);
    let inbox: Inbox = read("inbox.json");
    assert_eq!(inbox.items.len(), 2);
    assert_eq!(inbox.items[0].action, PendingAction::Decide);
}

#[test]
fn an_item_with_an_unknown_action_and_channel_does_not_fail_the_inbox() {
    let text = r#"{"kind":"gvsd.inbox/1","repo":"acme/a","at":"t","items":[
        {"id":"m1","short":"X-000001","channel":"telegram","status":"dormant","role":"observer",
         "action":"escalate","from":"acme/a","to":"acme/b","title":"t","created":"c","updated":"u","replies":0},
        {"id":"m2","short":"C-000002","channel":"change","status":"open","role":"destination",
         "action":"ack","from":"acme/a","to":"acme/b","title":"t","created":"c","updated":"u","replies":0}]}"#;
    let inbox: Inbox = serde_json::from_str(text).expect("the whole inbox reads");
    let [odd, known] = inbox.items.as_slice() else {
        panic!("two items: {:?}", inbox.items);
    };
    assert_eq!(odd.channel, Channel::Other("telegram".into()));
    assert_eq!(odd.action, PendingAction::Other("escalate".into()));
    assert_eq!(odd.action.to_string(), "escalate");
    assert_eq!(known.action, PendingAction::Ack);
    let consumer: ConsumerResponse = serde_json::from_str(r#""retired""#).expect("any string");
    assert_eq!(consumer, ConsumerResponse::Other("retired".into()));
}

#[test]
fn a_consumer_that_only_saw_the_change_reads_as_seen() {
    let message: gvsd_client::Message = read("change-show-seen.json");
    let responses: Vec<(&str, &ConsumerResponse)> = message
        .consumers
        .iter()
        .map(|c| (c.repo.as_str(), &c.response))
        .collect();
    assert_eq!(
        responses,
        [
            ("acme/gart", &ConsumerResponse::Pending),
            ("acme/gvoice", &ConsumerResponse::Objected),
            ("acme/gworld", &ConsumerResponse::Seen),
        ]
    );
    assert_eq!(message.consumers[2].reason, None);
    assert_eq!(message.consumers[2].answered, None);
}

#[test]
fn a_change_published_by_version_despite_an_objection_reads_who_was_left_out() {
    let message: gvsd_client::Message = read("change-show-adapted-commit-dropped.json");
    let published = message.published.as_ref().expect("published");
    assert_eq!(published.version.as_deref(), Some("0.5.0"));
    assert_eq!(published.commit, None);
    assert_eq!(published.without, ["acme/gart", "acme/gworld"]);
    assert_eq!(published.despite, ["acme/gvoice"]);
    assert_eq!(published.reason.as_deref(), Some("it has to go"));
    assert_eq!(message.closed, None);
    let [gart, gvoice, gworld] = message.consumers.as_slice() else {
        panic!("three consumers: {:?}", message.consumers);
    };
    assert_eq!(gart.adapted, None);
    let by_commit = gvoice.adapted.as_ref().expect("adapted by commit");
    assert_eq!(
        (
            by_commit.commit.as_deref().map(str::len),
            &by_commit.version,
            by_commit.dropped
        ),
        (Some(40), &None, false)
    );
    let dropped = gworld.adapted.as_ref().expect("dropped");
    assert_eq!(
        (&dropped.commit, &dropped.version, dropped.dropped),
        (&None, &None, true)
    );
    assert_eq!(gworld.response, ConsumerResponse::Seen);
}

#[test]
fn a_closed_change_reads_when_and_why_and_the_other_writes_read() {
    let message: gvsd_client::Message = read("change-show-closed.json");
    assert_eq!(message.status, Status::Closed);
    let closed = message.closed.as_ref().expect("closed");
    assert_eq!(closed.reason, "not needed any more");
    assert!(closed.at.ends_with('Z'));
    assert!(message.published.is_some());
    for (name, event, status) in [
        (
            "change-write-publish.json",
            EventName::Publish,
            Status::Published,
        ),
        (
            "change-write-adapt-commit.json",
            EventName::Adapt,
            Status::Published,
        ),
        (
            "change-write-adapt-dropped.json",
            EventName::Adapt,
            Status::Published,
        ),
        ("change-write-close.json", EventName::Close, Status::Closed),
    ] {
        let answer: WriteAnswer = read(name);
        assert_eq!((&answer.event, &answer.status), (&event, &status), "{name}");
    }
}

#[test]
fn a_proposal_reads_its_repos_commit_reason_and_applied_version() {
    let deferred: gvsd_client::Message = read("proposal-show-deferred.json");
    assert_eq!(
        (deferred.channel.clone(), deferred.status.clone()),
        (Channel::Proposal, Status::Deferred)
    );
    assert_eq!(deferred.repos, ["acme/galivelop-grun"]);
    assert_eq!(deferred.commit.as_deref(), Some("0123abc"));
    assert_eq!(deferred.reason.as_deref(), Some("next quarter"));
    assert_eq!(deferred.applied_version, None);
    assert!(
        deferred
            .events
            .iter()
            .any(|e| e.event == Some(EventName::Defer))
    );

    let applied: gvsd_client::Message = read("proposal-show-applied.json");
    assert_eq!(applied.status, Status::Applied);
    assert_eq!(applied.applied_version.as_deref(), Some("0.12.0"));
    assert_eq!(applied.reason, None);
    assert!(
        applied
            .events
            .iter()
            .any(|e| e.event == Some(EventName::Apply))
    );
    assert!(applied.paths.is_empty() && applied.deadline.is_none());
}

#[test]
fn the_inbox_of_a_proposal_asks_ack_decide_and_apply() {
    for (name, status, action) in [
        ("proposal-inbox-ack.json", Status::Open, PendingAction::Ack),
        (
            "proposal-inbox-decide.json",
            Status::Deferred,
            PendingAction::Decide,
        ),
        (
            "proposal-inbox-apply.json",
            Status::Accepted,
            PendingAction::Apply,
        ),
    ] {
        let inbox: Inbox = read(name);
        let [item] = inbox.items.as_slice() else {
            panic!("{name}: one item, not {:?}", inbox.items);
        };
        assert_eq!(item.channel, Channel::Proposal, "{name}");
        assert_eq!((&item.status, &item.action), (&status, &action), "{name}");
        assert_eq!(item.request_type, None, "{name}");
    }
}

#[test]
fn the_list_of_proposals_and_the_apply_answer_read() {
    let list: MessageList = read("proposal-list.json");
    let [item] = list.items.as_slice() else {
        panic!("one proposal, not {:?}", list.items);
    };
    assert_eq!(
        (&item.channel, &item.status, item.applied_version.as_deref()),
        (&Channel::Proposal, &Status::Applied, Some("0.12.0"))
    );
    let apply: WriteAnswer = read("proposal-write-apply.json");
    assert_eq!(
        (apply.event, apply.status),
        (EventName::Apply, Status::Applied)
    );
    let propose: WriteAnswer = read("proposal-write-propose.json");
    assert_eq!(
        (propose.event, propose.status),
        (EventName::Created, Status::Open)
    );
}

#[test]
fn a_consulta_reads_its_scope_and_its_answer() {
    let asked: gvsd_client::Message = read("consulta-show.json");
    assert_eq!(asked.request_type, Some(RequestType::Consulta));
    assert_eq!(asked.paths, ["src/fonts.rs", "docs"]);
    assert_eq!(asked.commit.as_deref(), Some("0123abc"));
    assert_eq!(asked.deadline.as_deref(), Some("9999-12-31"));
    assert!(asked.delivery.is_none());

    let answered: gvsd_client::Message = read("consulta-show-answered.json");
    assert_eq!(answered.status, Status::Delivered);
    let delivery = answered.delivery.as_ref().expect("a delivery");
    assert_eq!(
        delivery.answer.as_deref(),
        Some("It is chosen in src/fonts.rs by the first match.\nSee also docs/fonts.md.")
    );
    assert_eq!(
        (&delivery.commit, &delivery.version, &delivery.file),
        (&None, &None, &None)
    );

    let inbox: Inbox = read("consulta-inbox.json");
    assert_eq!(inbox.items[0].request_type, Some(RequestType::Consulta));
}

#[test]
fn a_message_wait_reads_pending_with_the_status_to_go_back_to() {
    let message: gvsd_client::Message = read("show-wait-message.json");
    assert_eq!(message.status, Status::Waiting);
    assert_eq!(message.back_to, Some(Status::Seen));
    let wait = message.wait.as_ref().expect("a wait");
    assert_eq!(
        (wait.message.as_deref(), wait.short.as_deref()),
        (Some("00000000000000000000000017"), Some("P-000017"))
    );
    assert_eq!(wait.status, Some(Status::Open));
    assert_eq!((wait.met, wait.fell), (false, false));
    assert_eq!((&wait.repo, &wait.version), (&None, &None));
}

#[test]
fn both_waits_read_met_fell_and_on_a_message_the_reader_cannot_see() {
    let wait = |text: &str| -> Wait { serde_json::from_str(text).expect("a wait") };
    let version = wait(r#"{"repo": "acme/gart", "version": "0.4", "met": true}"#);
    assert_eq!(
        (version.repo.as_deref(), version.version.as_deref()),
        (Some("acme/gart"), Some("0.4"))
    );
    assert_eq!(
        (version.message, version.met, version.fell),
        (None, true, false)
    );
    let met = wait(r#"{"message": "M", "short": "P-1", "status": "delivered", "met": true}"#);
    assert_eq!(
        (met.status, met.met, met.fell),
        (Some(Status::Delivered), true, false)
    );
    let fell = wait(
        r#"{"message": "M", "short": "P-1", "status": "withdrawn", "met": false, "fell": true}"#,
    );
    assert_eq!(
        (fell.status, fell.met, fell.fell),
        (Some(Status::Withdrawn), false, true)
    );
    let unseen = wait(r#"{"message": "M", "met": false}"#);
    assert_eq!(
        (unseen.message.as_deref(), unseen.short, unseen.status),
        (Some("M"), None, None)
    );
}
