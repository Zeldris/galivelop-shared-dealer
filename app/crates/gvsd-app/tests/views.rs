//! The views and the actions of the person, headless, over a fake client that answers with the fixtures of `gvsd-client`.
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use freya::prelude::*;
use freya_testing::prelude::*;
use gvsd_app::model::{ActionKind, CONFIRM_DELAY};
use gvsd_app::setup::{Mark, Preparation, Prepare, Report, Row};
use gvsd_app::state::StateFile;
use gvsd_app::views::{MARK_ERROR, MARK_OK, MARK_STALE, marked};
use gvsd_app::{Client, layout, strings, tokens};
use gvsd_client::{
    CallError, ErrorAnswer, Gvsd, Inbox, ListFilters, Message, MessageList, Repos, WriteAnswer,
};
use serde::de::DeserializeOwned;
use serde_json::Value;

fn fixture(name: &str) -> Value {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../gvsd-client/tests/fixtures")
        .join(name);
    let text = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    serde_json::from_str(&text).expect("a fixture is JSON")
}

/// The fake `gvsd`: the fixtures, `stale` when asked, the error of `error-not-allowed.json` for `fail`, and
/// the calls it got.
#[derive(Default)]
struct Fake {
    stale: bool,
    fail: Vec<&'static str>,
    show: Option<Value>,
    list: Option<Value>,
    inbox: Option<Value>,
    calls: Mutex<Vec<String>>,
}

impl Fake {
    fn answer<T: DeserializeOwned>(
        &self,
        call: &'static str,
        said: String,
        name: &str,
    ) -> Result<T, CallError> {
        self.calls.lock().expect("calls").push(said);
        if self.fail.contains(&call) {
            let answer: ErrorAnswer =
                serde_json::from_value(fixture("error-not-allowed.json")).expect("an error");
            return Err(CallError::Cli(answer.error));
        }
        let mut value = match (call, &self.show) {
            ("show", Some(show)) => show.clone(),
            ("inbox", _) if name == "inbox.json" => {
                self.inbox.clone().unwrap_or_else(|| fixture(name))
            }
            ("list", _) => self.list.clone().unwrap_or_else(|| fixture(name)),
            _ => fixture(name),
        };
        if self.stale {
            value["stale"] = Value::Bool(true);
        }
        Ok(serde_json::from_value(value).expect("the fixture reads"))
    }

    fn calls(&self) -> Vec<String> {
        self.calls.lock().expect("calls").clone()
    }
}

impl Gvsd for Fake {
    fn repo_list(&self) -> Result<Repos, CallError> {
        self.answer("repos", "repo list".into(), "repos.json")
    }
    fn inboxes(&self) -> Result<gvsd_client::Inboxes, CallError> {
        // `fail` with `inbox` refuses both ways of asking for the Buzón.
        let mut all: gvsd_client::Inboxes =
            self.answer("inbox", "inbox --all".into(), "inboxes.json")?;
        // A test with its own Buzón gives it in place of the one of its Repo.
        if let Some(value) = &self.inbox {
            let own: Inbox = serde_json::from_value(value.clone()).expect("an inbox");
            all.inboxes.retain(|inbox| inbox.repo != own.repo);
            all.inboxes.push(own);
        }
        for inbox in &mut all.inboxes {
            inbox.stale = self.stale;
        }
        Ok(all)
    }
    fn inbox(&self, repo: &str) -> Result<Inbox, CallError> {
        self.answer("inbox", format!("inbox {repo}"), "inbox.json")
    }
    fn list(&self, filters: &ListFilters) -> Result<MessageList, CallError> {
        self.answer("list", format!("list {filters:?}"), "list.json")
    }
    fn show(&self, id: &str) -> Result<Message, CallError> {
        self.answer("show", format!("show {id}"), "show.json")
    }
    fn ack(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError> {
        self.answer("ack", format!("ack {repo} {id}"), "write-ack.json")
    }
    fn accept(&self, repo: &str, id: &str) -> Result<WriteAnswer, CallError> {
        self.answer("accept", format!("accept {repo} {id}"), "write-ack.json")
    }
    fn reject(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        self.answer(
            "reject",
            format!("reject {repo} {id} {reason:?}"),
            "write-ack.json",
        )
    }
    fn close(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        self.answer(
            "close",
            format!("close {repo} {id} {reason:?}"),
            "write-ack.json",
        )
    }
    fn withdraw(
        &self,
        repo: &str,
        id: &str,
        reason: Option<&str>,
    ) -> Result<WriteAnswer, CallError> {
        self.answer(
            "withdraw",
            format!("withdraw {repo} {id} {reason:?}"),
            "write-ack.json",
        )
    }
    fn reply(&self, repo: &str, id: &str, text: &str) -> Result<WriteAnswer, CallError> {
        self.answer(
            "reply",
            format!("reply {repo} {id} {text}"),
            "write-reply.json",
        )
    }
    fn agree(&self, repo: &str, id: &str, reason: Option<&str>) -> Result<WriteAnswer, CallError> {
        self.answer(
            "agree",
            format!("agree {repo} {id} {reason:?}"),
            "write-ack.json",
        )
    }
    fn object(&self, repo: &str, id: &str, reason: &str) -> Result<WriteAnswer, CallError> {
        self.answer(
            "object",
            format!("object {repo} {id} {reason}"),
            "write-ack.json",
        )
    }
    fn init(&self, data: &str, create: bool) -> Result<gvsd_client::contract::Init, CallError> {
        self.answer("init", format!("init {data} {create}"), "init.json")
    }
}

/// A temporary folder for the state file, removed at the end. Each one is its own, also for the same `name`: the tests
/// run in parallel in one process, and a shared folder lets one remove the state of another.
struct Place(PathBuf);

impl Place {
    fn new(name: &str) -> Self {
        static NEXT: AtomicUsize = AtomicUsize::new(0);
        let number = NEXT.fetch_add(1, Ordering::Relaxed);
        let dir =
            std::env::temp_dir().join(format!("gvsd-app-{name}-{}-{number}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).expect("a temporary folder");
        Self(dir)
    }

    fn state(&self) -> StateFile {
        StateFile::new(self.0.join("gvsd-app").join("state.json"))
    }

    fn remember(&self, repo: &str) {
        let file = self.state();
        std::fs::create_dir_all(file.path().parent().expect("a folder")).expect("the folder");
        std::fs::write(file.path(), format!("{{\"repo\": \"{repo}\"}}")).expect("writes");
    }
}

impl Drop for Place {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn start(fake: Arc<Fake>, place: &Place) -> TestingRunner {
    start_at(fake, place, (1280., 800.))
}

/// The app in a window of `size`.
fn start_at(fake: Arc<Fake>, place: &Place, size: (f32, f32)) -> TestingRunner {
    let app = gvsd_app::app(Client::Ready(fake), Some(place.state()));
    let (mut runner, ()) = TestingRunner::new(app, size.into(), |_| {}, 1.);
    runner.sync_and_update();
    runner.sync_and_update();
    runner
}

fn shows(runner: &TestingRunner, text: &str) -> bool {
    !runner
        .find_many(|_, element| {
            Label::try_downcast(element)
                .filter(|label| label.text == text)
                .map(|_| ())
        })
        .is_empty()
}

/// Runs the interface until `text` shows, for at most ten seconds.
fn wait_for(runner: &mut TestingRunner, text: &str) {
    let started = Instant::now();
    while !shows(runner, text) {
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "timed out waiting for {text:?}"
        );
        runner.poll_n(Duration::from_millis(5), 1);
    }
    runner.sync_and_update();
}

/// Clicks the element named `name` for assistive technology.
fn click(runner: &mut TestingRunner, name: &str) {
    let found = runner.find_many(|node, element| {
        (element.accessibility().builder.label() == Some(name)).then(|| {
            let area = node.layout().area;
            (
                f64::from((area.min_x() + area.max_x()) / 2.),
                f64::from((area.min_y() + area.max_y()) / 2.),
            )
        })
    });
    assert_eq!(found.len(), 1, "{name:?}: {found:?}");
    runner.move_cursor(found[0]);
    runner.click_cursor(found[0]);
    runner.poll(Duration::from_millis(5), Duration::from_millis(50));
    runner.sync_and_update();
}

#[test]
fn without_a_remembered_repo_it_shows_the_repos() {
    let place = Place::new("repos");
    let mut runner = start(Arc::new(Fake::default()), &place);
    assert!(shows(&runner, strings::NO_REPO));
    wait_for(&mut runner, "acme/gart");
    assert!(shows(&runner, "acme/galivelop-grun"));
    assert!(!shows(&runner, &marked(MARK_STALE, strings::STALE)));
}

#[test]
fn choosing_a_repo_remembers_it_and_shows_its_inbox() {
    let place = Place::new("choose");
    let fake = Arc::new(Fake::default());
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "acme/gart");
    click(&mut runner, &strings::choose_repo("acme/gart"));
    assert_eq!(place.state().load().repo.as_deref(), Some("acme/gart"));
    wait_for(&mut runner, "Need a contract");
    assert!(shows(&runner, &strings::inbox_of("acme/gart")));
    assert!(shows(&runner, &strings::acting("acme/gart")));
    // One item per line: short, Canal, Origen (by its short name), title, status (icon and value), pending action.
    for text in [
        "P-000001", "request", "grun", "◐ seen", "decide", "A-000005", "○ open", "ack",
    ] {
        assert!(shows(&runner, text), "{text:?} missing");
    }
    assert!(
        fake.calls().contains(&"inbox --all".to_owned()),
        "{:?}",
        fake.calls()
    );
}

#[test]
fn a_remembered_repo_opens_its_inbox() {
    let place = Place::new("remembered");
    place.remember("acme/gart");
    let fake = Arc::new(Fake::default());
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "Need a contract");
    assert!(shows(&runner, &strings::inbox_of("acme/gart")));
    assert!(fake.calls().contains(&"inbox --all".to_owned()));
}

#[test]
fn the_open_window_refreshes_the_inbox_when_it_gets_the_focus() {
    let place = Place::new("focus");
    place.remember("acme/gart");
    let fake = Arc::new(Fake::default());
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "Need a contract");
    let inboxes = |fake: &Fake| {
        fake.calls()
            .iter()
            .filter(|call| *call == "inbox --all")
            .count()
    };
    assert_eq!(inboxes(&fake), 1);
    let focus = |runner: &mut TestingRunner, focused: bool| {
        runner.run_in(|| {
            Platform::get()
                .current_window()
                .is_app_focused
                .clone()
                .set(focused)
        });
        let started = Instant::now();
        while started.elapsed() < Duration::from_millis(2500) {
            runner.poll_n(Duration::from_millis(50), 1);
        }
    };
    focus(&mut runner, false);
    assert_eq!(inboxes(&fake), 1, "losing the focus refreshes nothing");
    focus(&mut runner, true);
    assert_eq!(inboxes(&fake), 2, "getting it back refreshes once");
}

#[test]
fn a_stale_answer_says_so_in_the_heading() {
    let place = Place::new("stale");
    place.remember("acme/gart");
    let fake = Arc::new(Fake {
        stale: true,
        ..Fake::default()
    });
    let mut runner = start(fake, &place);
    wait_for(&mut runner, "Need a contract");
    assert!(shows(&runner, &marked(MARK_STALE, strings::STALE)));
}

#[test]
fn an_error_of_the_cli_shows_its_code_and_reason() {
    let place = Place::new("error");
    place.remember("acme/gart");
    let fake = Arc::new(Fake {
        fail: vec!["inbox"],
        ..Fake::default()
    });
    let mut runner = start(fake, &place);
    wait_for(
        &mut runner,
        &marked(MARK_ERROR, &strings::error_code("not_allowed")),
    );
    assert!(shows(&runner, &strings::error_reason("wrong_repo")));
    assert!(!shows(&runner, "Need a contract"));
}

#[test]
fn the_messages_list_and_its_filters() {
    let place = Place::new("messages");
    place.remember("acme/gart");
    let fake = Arc::new(Fake::default());
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, strings::TAB_MESSAGES);
    wait_for(&mut runner, "Gart 0.4");
    assert!(shows(&runner, "◆ published"));
    click(&mut runner, &strings::filter_channel(strings::FILTER_ANY));
    wait_for(&mut runner, &strings::filter_channel("request"));
    click(&mut runner, strings::SHOW_CLOSED);
    wait_for(&mut runner, strings::HIDE_CLOSED);
    let wanted = format!(
        "list {:?}",
        ListFilters {
            channel: Some("request".into()),
            all: true,
            ..ListFilters::default()
        }
    );
    // The label changes before the call reaches the client: wait for the call too.
    let started = Instant::now();
    while !fake.calls().contains(&wanted) {
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "timed out waiting for {wanted:?} in {:?}",
            fake.calls()
        );
        runner.poll_n(Duration::from_millis(5), 1);
    }
}

/// The widths of the labels reading `text`.
fn widths(runner: &TestingRunner, text: &str) -> Vec<f32> {
    runner.find_many(|node, element| {
        Label::try_downcast(element)
            .filter(|label| label.text == text)
            .map(|_| node.layout().area.width())
    })
}

#[test]
fn at_the_minimum_width_the_list_shows_whole_ids_and_short_repos() {
    let place = Place::new("narrow");
    place.remember("acme/gart");
    let (width, height) = layout::WINDOW_MIN_SIZE;
    let size = (width as f32, height as f32);
    let mut runner = start_at(Arc::new(Fake::default()), &place, size);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, strings::TAB_MESSAGES);
    wait_for(&mut runner, "Gart 0.4");
    // The Id column is fixed, not a share of the line.
    assert_eq!(widths(&runner, "P-000001"), vec![layout::ID_WIDTH]);
    // Origen and Destino by the short name of the Repo, not `owner/name`.
    assert!(shows(&runner, "grun"));
    assert!(shows(&runner, "gart"));
    assert!(!shows(&runner, "acme/galivelop-grun"));
    assert!(!shows(&runner, "acme/gart"));
}

#[test]
fn the_detail_shows_header_body_delivery_wait_thread_and_events() {
    let place = Place::new("detail");
    place.remember("acme/gart");
    let mut show = fixture("show.json");
    show["delivery"] = serde_json::json!({"version": "0.4.0"});
    show["wait"] = serde_json::json!({"repo": "acme/gart", "version": "0.4.0", "met": false});
    show["events"]
        .as_array_mut()
        .expect("events")
        .push(serde_json::json!({"applied": false, "reason": "after_close", "event": "ack"}));
    let fake = Arc::new(Fake {
        show: Some(show),
        ..Fake::default()
    });
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, &strings::open_message("P-000001"));
    wait_for(&mut runner, "The fields of the contract.");
    assert!(shows(&runner, "P-000001 · Need a contract"));
    assert!(shows(&runner, "◐ seen"));
    assert!(shows(
        &runner,
        &strings::route("acme/galivelop-grun", Some("acme/gart"))
    ));
    assert!(shows(
        &runner,
        &strings::delivery(None, Some("0.4.0"), None)
    ));
    assert!(shows(&runner, &strings::wait("acme/gart", "0.4.0", false)));
    assert!(shows(&runner, "Working on it"));
    assert!(shows(&runner, strings::APPLIED));
    assert!(shows(&runner, &strings::ignored(Some("after_close"))));
    assert!(
        fake.calls()
            .contains(&"show 00000000000000000000000001".to_owned())
    );
    click(&mut runner, strings::BACK);
    wait_for(&mut runner, &strings::inbox_of("acme/gart"));
}

#[test]
fn the_detail_shows_a_message_wait_pending_met_fell_or_on_an_unseen_message() {
    // The CLI meets or drops a message wait by the status of the other message: both change together.
    let seen = |status: &str, met: bool, fell: bool| {
        let mut wait = fixture("show-wait-message.json")["wait"].clone();
        wait["status"] = status.into();
        wait["met"] = met.into();
        if fell {
            wait["fell"] = true.into();
        }
        wait
    };
    let wait = fixture("show-wait-message.json")["wait"].clone();
    let short = wait["short"].as_str().expect("a short id");
    let unseen = serde_json::json!({"message": wait["message"], "met": false});
    for (name, wait, text) in [
        (
            "pending",
            seen("open", false, false),
            format!("{short}: pendiente"),
        ),
        (
            "met",
            seen("delivered", true, false),
            format!("{short}: cumplida"),
        ),
        (
            "fell",
            seen("withdrawn", false, true),
            format!("{short}: caída"),
        ),
        (
            "unseen",
            unseen,
            "Un mensaje que no puedes ver: pendiente".to_owned(),
        ),
    ] {
        let mut show = fixture("show.json");
        show["wait"] = wait;
        let (_place, runner) = open_detail(name, show, (1280., 800.), PreferredTheme::Light);
        assert!(shows(&runner, strings::WAIT_MESSAGE), "{name}");
        assert!(!shows(&runner, strings::WAIT), "{name}");
        assert!(shows(&runner, &text), "{name}: {text:?} missing");
    }
}

/// The tops of the labels reading `text`.
fn tops(runner: &TestingRunner, text: &str) -> Vec<f32> {
    runner.find_many(|node, element| {
        Label::try_downcast(element)
            .filter(|label| label.text == text)
            .map(|_| node.layout().area.min_y())
    })
}

/// The first top of the label reading `text`.
fn top(runner: &TestingRunner, text: &str) -> f32 {
    let found = tops(runner, text);
    assert_eq!(found.len(), 1, "{text:?}: {found:?}");
    found[0]
}

/// The window (of `size`, in the `theme` of the system) with the detail of `show` open.
fn open_detail(
    name: &str,
    show: Value,
    size: (f32, f32),
    theme: PreferredTheme,
) -> (Place, TestingRunner) {
    let place = Place::new(name);
    place.remember("acme/gart");
    let body = show["body"].as_str().expect("a body").to_owned();
    let fake = Arc::new(Fake {
        show: Some(show),
        ..Fake::default()
    });
    let app = gvsd_app::themed(
        Arc::new(AtomicBool::new(true)),
        gvsd_app::app(Client::Ready(fake), Some(place.state())),
    );
    let (mut runner, ()) = TestingRunner::new(app, size.into(), |_| {}, 1.);
    runner.sync_and_update();
    runner.sync_and_update();
    set_theme(&mut runner, theme);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, &strings::open_message("P-000001"));
    wait_for(&mut runner, &body);
    (place, runner)
}

/// `show-files.json` with `count` files (the first two are the ones of the fixture when `count` is 2 or more) and
/// two more events at the end.
fn show_with_files(count: usize) -> Value {
    let mut show = fixture("show-files.json");
    let files = show["files"].as_array_mut().expect("files");
    files.truncate(2.min(count));
    for n in files.len()..count {
        files.push(serde_json::json!({
            "path": format!("exports/batch/file-{n:02}.png"),
            "size": 1000 + n,
            "sha256": "0".repeat(64),
            "piece": "75",
        }));
    }
    for reason in ["after_one", "after_two"] {
        show["events"]
            .as_array_mut()
            .expect("events")
            .push(serde_json::json!({"applied": false, "reason": reason, "event": "ack"}));
    }
    show
}

const WINDOWS: [(&str, PreferredTheme); 2] = [
    ("light", PreferredTheme::Light),
    ("dark", PreferredTheme::Dark),
];

#[test]
fn a_detail_without_the_v0_5_fields_shows_none_of_their_sections() {
    for (name, theme) in WINDOWS {
        let (_place, runner) = open_detail(
            &format!("files-none-{name}"),
            fixture("show.json"),
            (1280., 800.),
            theme,
        );
        for section in [strings::PIECES, strings::DELIVERY, strings::RETURNS] {
            assert!(!shows(&runner, section), "{name}: {section}");
        }
        assert!(shows(&runner, strings::THREAD) && shows(&runner, strings::EVENTS));
    }
}

#[test]
fn a_detail_with_two_files_shows_pieces_the_delivery_its_files_and_the_return() {
    for (name, theme) in WINDOWS {
        let (_place, runner) = open_detail(
            &format!("files-two-{name}"),
            show_with_files(2),
            (1280., 800.),
            theme,
        );
        let text = |text: &str| assert!(shows(&runner, text), "{name}: {text:?}");
        text("73 · Logo of the app");
        text("formato png · 512 × 512 px · ruta assets/logo.png");
        text("74 · Hero image");
        text("ancho 1920 px");
        text("75 · Icon set");
        text(&strings::files_count(2));
        text("e/73.png");
        text("6 B · Pieza 73");
        text("e/74/a.txt");
        text("9 B · Pieza 74 · Candidata");
        text("The logo has the wrong colours");
        text(&strings::giving_back(
            "acme/galivelop-grun",
            "agent",
            "2000-01-01T00:00:00.000Z",
        ));
        // The order: cuerpo, Piezas, Entrega, Devoluciones, Hilo, Eventos.
        let order = [
            strings::BODY,
            strings::PIECES,
            strings::DELIVERY,
            strings::RETURNS,
            strings::THREAD,
            strings::EVENTS,
        ]
        .map(|section| top(&runner, section));
        assert!(order.windows(2).all(|pair| pair[0] < pair[1]), "{order:?}");
        assert!(top(&runner, "73 · Logo of the app") < top(&runner, strings::DELIVERY));
        assert!(top(&runner, "e/73.png") < top(&runner, "e/74/a.txt"));
        // The Devolución is also an event of the list, once, without the reason (it is not in the event).
        assert_eq!(
            runner
                .find_many(|_, element| Label::try_downcast(element)
                    .filter(|label| label.text.starts_with("return · "))
                    .map(|_| ()))
                .len(),
            1,
            "{name}"
        );
    }
}

#[test]
fn a_piece_with_only_a_height_or_nothing_reads_well() {
    let mut show = show_with_files(2);
    show["pieces"] = serde_json::json!([
        {"key": "a", "description": "Tall", "height": 600.0},
        {"key": "b", "description": "Plain"},
    ]);
    let (_place, runner) = open_detail("files-height", show, (1280., 800.), PreferredTheme::Light);
    assert!(shows(&runner, "alto 600 px"));
    assert!(shows(&runner, "b · Plain"));
    assert!(top(&runner, "b · Plain") > top(&runner, "alto 600 px"));
}

#[test]
fn with_93_files_the_last_one_and_the_events_after_it_are_reached_by_scrolling() {
    for (name, theme) in WINDOWS {
        let size = (1280., 800.);
        let (_place, mut runner) = open_detail(
            &format!("files-many-{name}"),
            show_with_files(93),
            size,
            theme,
        );
        assert!(shows(&runner, &strings::files_count(93)), "{name}");
        let last = "exports/batch/file-92.png";
        let event = strings::ignored(Some("after_two"));
        assert!(shows(&runner, last) && shows(&runner, &event), "{name}");
        let before = (top(&runner, last), tops(&runner, &event)[0]);
        assert!(
            before.0 > size.1,
            "{name}: the last file starts below the window: {before:?}"
        );
        runner.scroll((640., 400.), (0., -100_000.));
        runner.sync_and_update();
        let after = (top(&runner, last), tops(&runner, &event)[0]);
        assert!(
            after.1 < size.1,
            "{name}: the last event is in the window: {after:?}"
        );
        assert!(after.0 < after.1 && after.0 < size.1, "{name}: {after:?}");
    }
}

#[test]
fn at_the_minimum_width_a_long_path_wraps_and_does_not_overflow() {
    let (width, height) = layout::WINDOW_MIN_SIZE;
    let size = (width as f32, height as f32);
    let path = format!("exports/{}/final.png", "very-long-folder-name-".repeat(8));
    for (name, theme) in WINDOWS {
        let mut show = show_with_files(2);
        show["files"][0]["path"] = Value::String(path.clone());
        show["pieces"][0]["path"] = Value::String(path.clone());
        let (_place, runner) = open_detail(&format!("files-narrow-{name}"), show, size, theme);
        let widths = widths(&runner, &path);
        assert_eq!(widths.len(), 1, "{name}: {widths:?}");
        assert!(
            widths[0] <= size.0,
            "{name}: {} wider than the window",
            widths[0]
        );
        let height = |text: &str| {
            runner.find_many(|node, element| {
                Label::try_downcast(element)
                    .filter(|label| label.text == text)
                    .map(|_| node.layout().area.height())
            })[0]
        };
        assert!(
            height(&path) > height("e/74/a.txt") * 1.5,
            "{name}: it wraps: {} against {}",
            height(&path),
            height("e/74/a.txt")
        );
        assert!(shows(&runner, &strings::files_count(2)));
        // The Pieza says the same path inside its details: it wraps and does not overflow either.
        let piece = runner.find_many(|node, element| {
            Label::try_downcast(element)
                .filter(|label| label.text != path.as_str() && label.text.contains(&path))
                .map(|_| node.layout().area)
        });
        assert_eq!(piece.len(), 1, "{name}: {piece:?}");
        assert!(piece[0].max_x() <= size.0 + 0.5, "{name}: {:?}", piece[0]);
        assert!(piece[0].height() > height("e/74/a.txt") * 1.5, "{name}");
    }
}

#[test]
fn without_gvsd_it_says_how_to_install_it() {
    let app = gvsd_app::app(Client::Missing("gvsd".into()), None);
    let (mut runner, ()) = TestingRunner::new(app, (1280., 800.).into(), |_| {}, 1.);
    runner.sync_and_update();
    assert!(shows(&runner, &marked(MARK_ERROR, strings::MISSING_TITLE)));
    assert!(shows(&runner, &strings::missing_program("gvsd")));
    assert!(shows(&runner, strings::MISSING_HOW));
}

#[test]
fn finds_a_program_by_path_or_on_the_path() {
    let place = Place::new("find");
    let program = place.0.join("gvsd");
    std::fs::write(&program, "").expect("writes");
    assert!(gvsd_app::find_program(&program, None));
    assert!(gvsd_app::find_program(
        Path::new("gvsd"),
        Some(place.0.as_os_str())
    ));
    assert!(!gvsd_app::find_program(
        Path::new("gvsd-nowhere"),
        Some(place.0.as_os_str())
    ));
    assert!(!gvsd_app::find_program(&place.0.join("missing"), None));
}

const ID: &str = "00000000000000000000000001";

/// Runs the interface until the fake got `call`, for at most ten seconds.
fn wait_call(runner: &mut TestingRunner, fake: &Fake, call: &str) {
    let started = Instant::now();
    while !fake.calls().iter().any(|said| said == call) {
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "timed out waiting for {call:?} in {:?}",
            fake.calls()
        );
        runner.poll_n(Duration::from_millis(5), 1);
    }
}

/// The detail of `show.json` with `status`, opened by the Repo `repo` from its Buzón.
fn detail_as(
    name: &str,
    status: &str,
    repo: &str,
    fail: Vec<&'static str>,
) -> (Place, Arc<Fake>, TestingRunner) {
    let mut show = fixture("show.json");
    show["status"] = Value::String(status.into());
    detail_of(name, show, repo, fail, (1280., 800.))
}

/// The detail of `show`, opened by the Repo `repo` from its Buzón in a window of `size`.
fn detail_of(
    name: &str,
    show: Value,
    repo: &str,
    fail: Vec<&'static str>,
    size: (f32, f32),
) -> (Place, Arc<Fake>, TestingRunner) {
    let place = Place::new(name);
    place.remember(repo);
    let body = show["body"].as_str().expect("a body").to_owned();
    // Its Buzón, whatever the Repo, holds the message of the detail.
    let mut inbox = fixture("inbox.json");
    inbox["repo"] = Value::String(repo.into());
    let fake = Arc::new(Fake {
        show: Some(show),
        inbox: Some(inbox),
        fail,
        ..Fake::default()
    });
    let mut runner = start_at(fake.clone(), &place, size);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, &strings::open_message("P-000001"));
    wait_for(&mut runner, &body);
    (place, fake, runner)
}

/// The action of the button `button`.
fn kind_of(button: &str) -> ActionKind {
    match button {
        strings::ACT_ACK => ActionKind::Ack,
        strings::ACT_ACCEPT => ActionKind::Accept,
        strings::ACT_REJECT => ActionKind::Reject,
        strings::ACT_CLOSE => ActionKind::Close,
        strings::ACT_WITHDRAW => ActionKind::Withdraw,
        strings::ACT_REPLY => ActionKind::Reply,
        other => panic!("not an action: {other:?}"),
    }
}

/// Lets the time of `CONFIRM_DELAY` pass, so the next click on «¿Seguro?» counts.
fn wait_confirm_delay(runner: &mut TestingRunner) {
    let started = Instant::now();
    while started.elapsed() < CONFIRM_DELAY + Duration::from_millis(50) {
        runner.poll_n(Duration::from_millis(5), 1);
    }
    runner.sync_and_update();
}

/// Clicks the action `button` (after writing `text` in `field`, if any; then «¿Seguro?» if it asks for it) and
/// checks the call it made and the reload of the detail that follows it.
fn act(
    name: &str,
    status: &str,
    repo: &str,
    typed: Option<(&str, &str)>,
    button: &str,
    call: &str,
) {
    let (_place, fake, mut runner) = detail_as(name, status, repo, Vec::new());
    if let Some((field, text)) = typed {
        click(&mut runner, field);
        runner.write_text(text);
        runner.sync_and_update();
    }
    click(&mut runner, button);
    if kind_of(button).needs_confirmation() {
        wait_confirm_delay(&mut runner);
        click(&mut runner, strings::CONFIRM);
    }
    wait_call(&mut runner, &fake, call);
    let started = Instant::now();
    loop {
        let calls = fake.calls();
        let at = calls
            .iter()
            .position(|said| said == call)
            .expect("the call");
        if calls[at..].contains(&format!("show {ID}")) {
            break;
        }
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "no reload after {call:?}: {calls:?}"
        );
        runner.poll_n(Duration::from_millis(5), 1);
    }
    wait_for(&mut runner, "The fields of the contract.");
}

#[test]
fn each_action_launches_its_order() {
    let (dest, origin) = ("acme/gart", "acme/galivelop-grun");
    act(
        "ack",
        "open",
        dest,
        None,
        strings::ACT_ACK,
        &format!("ack {dest} {ID}"),
    );
    act(
        "accept",
        "seen",
        dest,
        None,
        strings::ACT_ACCEPT,
        &format!("accept {dest} {ID}"),
    );
    act(
        "reject",
        "seen",
        dest,
        None,
        strings::ACT_REJECT,
        &format!("reject {dest} {ID} None"),
    );
    act(
        "reject-reason",
        "seen",
        dest,
        Some((strings::REASON_FIELD, "out of scope")),
        strings::ACT_REJECT,
        &format!("reject {dest} {ID} Some(\"out of scope\")"),
    );
    act(
        "close",
        "delivered",
        origin,
        None,
        strings::ACT_CLOSE,
        &format!("close {origin} {ID} None"),
    );
    act(
        "withdraw",
        "delivered",
        origin,
        None,
        strings::ACT_WITHDRAW,
        &format!("withdraw {origin} {ID} None"),
    );
    act(
        "reply",
        "seen",
        dest,
        Some((strings::REPLY_FIELD, "On it")),
        strings::ACT_REPLY,
        &format!("reply {dest} {ID} On it"),
    );
}

#[test]
fn withdraw_from_open_and_waiting_goes_to_the_cli() {
    let origin = "acme/galivelop-grun";
    for status in ["open", "waiting"] {
        act(
            &format!("withdraw-{status}"),
            status,
            origin,
            None,
            strings::ACT_WITHDRAW,
            &format!("withdraw {origin} {ID} None"),
        );
    }
}

#[test]
fn withdraw_a_notice_goes_to_the_cli() {
    let origin = "acme/galivelop-grun";
    let mut show = fixture("show.json");
    show["channel"] = Value::String("notice".into());
    show["status"] = Value::String("open".into());
    show.as_object_mut().expect("object").remove("request_type");
    let (_place, fake, mut runner) =
        detail_of("withdraw-notice", show, origin, Vec::new(), (1280., 800.));
    assert!(shows(&runner, strings::ACT_WITHDRAW));
    assert!(!shows(&runner, strings::ACT_REPLY));
    click(&mut runner, strings::ACT_WITHDRAW);
    wait_confirm_delay(&mut runner);
    click(&mut runner, strings::CONFIRM);
    wait_call(&mut runner, &fake, &format!("withdraw {origin} {ID} None"));
}

#[test]
fn reply_does_nothing_with_an_empty_or_blank_text() {
    let (_place, fake, mut runner) = detail_as("reply-empty", "seen", "acme/gart", Vec::new());
    click(&mut runner, strings::ACT_REPLY);
    click(&mut runner, strings::REPLY_FIELD);
    runner.write_text("   ");
    runner.sync_and_update();
    click(&mut runner, strings::ACT_REPLY);
    runner.poll(Duration::from_millis(5), Duration::from_millis(300));
    assert!(
        !fake.calls().iter().any(|call| call.starts_with("reply")),
        "{:?}",
        fake.calls()
    );
}

#[test]
fn only_the_actions_that_fit_status_and_role_show() {
    let all = [
        strings::ACT_ACK,
        strings::ACT_ACCEPT,
        strings::ACT_REJECT,
        strings::ACT_CLOSE,
        strings::ACT_WITHDRAW,
        strings::ACT_REPLY,
    ];
    let cases = [
        (
            "fit-seen",
            "seen",
            "acme/gart",
            vec![strings::ACT_ACCEPT, strings::ACT_REJECT, strings::ACT_REPLY],
        ),
        (
            "fit-open",
            "open",
            "acme/gart",
            vec![strings::ACT_ACK, strings::ACT_REPLY],
        ),
        (
            "fit-origin",
            "delivered",
            "acme/galivelop-grun",
            vec![
                strings::ACT_CLOSE,
                strings::ACT_WITHDRAW,
                strings::ACT_REPLY,
            ],
        ),
        ("fit-closed", "closed", "acme/galivelop-grun", vec![]),
    ];
    for (name, status, repo, wanted) in cases {
        let (_place, _fake, runner) = detail_as(name, status, repo, Vec::new());
        for text in all {
            assert_eq!(
                shows(&runner, text),
                wanted.contains(&text),
                "{text:?} as {repo} on {status}"
            );
        }
        assert_eq!(shows(&runner, strings::ACTIONS), !wanted.is_empty());
    }
}

#[test]
fn a_refused_action_shows_its_code_and_reason_and_reloads() {
    let (_place, fake, mut runner) = detail_as("refused", "seen", "acme/gart", vec!["accept"]);
    click(&mut runner, strings::ACT_ACCEPT);
    wait_for(
        &mut runner,
        &marked(MARK_ERROR, &strings::error_code("not_allowed")),
    );
    assert!(shows(&runner, &strings::error_reason("wrong_repo")));
    let shows_of = |fake: &Fake| {
        fake.calls()
            .iter()
            .filter(|said| **said == format!("show {ID}"))
            .count()
    };
    let started = Instant::now();
    while shows_of(&fake) < 2 {
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "no reload: {:?}",
            fake.calls()
        );
        runner.poll_n(Duration::from_millis(5), 1);
    }
    let inboxes = fake
        .calls()
        .iter()
        .filter(|said| *said == "inbox --all")
        .count();
    click(&mut runner, strings::BACK);
    wait_call(&mut runner, &fake, "inbox --all");
    let started = Instant::now();
    while fake
        .calls()
        .iter()
        .filter(|said| *said == "inbox --all")
        .count()
        <= inboxes
    {
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "no Buzón after: {:?}",
            fake.calls()
        );
        runner.poll_n(Duration::from_millis(5), 1);
    }
    wait_for(&mut runner, "Need a contract");
}

#[test]
fn another_repo_shows_its_inbox_from_the_same_answer() {
    let place = Place::new("switch");
    place.remember("acme/gart");
    let fake = Arc::new(Fake::default());
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, strings::TAB_REPOS);
    wait_for(&mut runner, "acme/galivelop-grun");
    click(&mut runner, &strings::choose_repo("acme/galivelop-grun"));
    assert!(shows(&runner, &strings::inbox_of("acme/galivelop-grun")));
    assert!(
        !shows(&runner, "Need a contract"),
        "the Buzón of grun is empty"
    );
    assert_eq!(count(&fake, "inbox --all"), 1, "{:?}", fake.calls());
}

#[test]
fn after_an_action_the_inbox_is_asked_again() {
    let (_place, fake, mut runner) = detail_as("acted", "open", "acme/gart", Vec::new());
    assert_eq!(count(&fake, "inbox --all"), 1);
    click(&mut runner, strings::ACT_ACK);
    wait_count(&mut runner, &fake, &format!("show {ID}"), 2);
    wait_for(&mut runner, "The fields of the contract.");
    click(&mut runner, strings::BACK);
    wait_count(&mut runner, &fake, "inbox --all", 2);
    wait_for(&mut runner, "Need a contract");
}

#[test]
fn a_repo_out_of_the_data_repo_is_asked_for_its_own_inbox() {
    let place = Place::new("out-of-data");
    place.remember("acme/other");
    let fake = Arc::new(Fake::default());
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "Need a contract");
    assert_eq!(count(&fake, "inbox --all"), 1, "{:?}", fake.calls());
    assert_eq!(count(&fake, "inbox acme/other"), 1, "{:?}", fake.calls());
}

#[test]
fn a_done_action_says_what_it_did() {
    let (_place, _fake, mut runner) = detail_as("done", "open", "acme/gart", Vec::new());
    click(&mut runner, strings::ACT_ACK);
    let answer = fixture("write-ack.json");
    wait_for(
        &mut runner,
        &strings::action_done(
            answer["event"].as_str().expect("event"),
            answer["status"].as_str().expect("status"),
        ),
    );
}

fn count(fake: &Fake, call: &str) -> usize {
    fake.calls().iter().filter(|said| *said == call).count()
}

/// Runs the interface until the fake got `call` `times` times, for at most ten seconds.
fn wait_count(runner: &mut TestingRunner, fake: &Fake, call: &str, times: usize) {
    let started = Instant::now();
    while count(fake, call) < times {
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "timed out waiting for {times} {call:?} in {:?}",
            fake.calls()
        );
        runner.poll_n(Duration::from_millis(5), 1);
    }
}

/// Writes a respuesta, sends it and waits for its answer and the reload of the detail.
fn send_reply(runner: &mut TestingRunner, fake: &Fake, call: &str, sent: usize) {
    click(runner, strings::ACT_REPLY);
    wait_count(runner, fake, call, sent);
    wait_count(runner, fake, &format!("show {ID}"), sent + 1);
    wait_for(runner, "The fields of the contract.");
}

#[test]
fn a_reply_draft_survives_a_refused_action_and_goes_with_a_done_one() {
    let call = format!("reply acme/gart {ID} On it");
    let (_place, fake, mut runner) = detail_as("draft-refused", "seen", "acme/gart", vec!["reply"]);
    click(&mut runner, strings::REPLY_FIELD);
    runner.write_text("On it");
    runner.sync_and_update();
    send_reply(&mut runner, &fake, &call, 1);
    assert!(shows(
        &runner,
        &marked(MARK_ERROR, &strings::error_code("not_allowed"))
    ));
    // The text is still there: Responder sends it again.
    send_reply(&mut runner, &fake, &call, 2);

    let (_place, fake, mut runner) = detail_as("draft-done", "seen", "acme/gart", Vec::new());
    click(&mut runner, strings::REPLY_FIELD);
    runner.write_text("On it");
    runner.sync_and_update();
    send_reply(&mut runner, &fake, &call, 1);
    // The text went with the respuesta: Responder is off again.
    click(&mut runner, strings::ACT_REPLY);
    runner.poll(Duration::from_millis(5), Duration::from_millis(300));
    assert_eq!(count(&fake, &call), 1, "{:?}", fake.calls());
}

/// The calls of the fake that write: none of the reads (`repo list`, `inbox`, `list`, `show`).
fn writes(fake: &Fake) -> Vec<String> {
    fake.calls()
        .into_iter()
        .filter(|said| {
            !["repo ", "inbox ", "list", "show "]
                .iter()
                .any(|read| said.starts_with(read))
        })
        .collect()
}

#[test]
fn withdraw_reject_and_close_ask_for_a_second_click() {
    let (dest, origin) = ("acme/gart", "acme/galivelop-grun");
    let cases = [
        (
            "sure-reject",
            "seen",
            dest,
            strings::ACT_REJECT,
            format!("reject {dest} {ID} None"),
        ),
        (
            "sure-close",
            "delivered",
            origin,
            strings::ACT_CLOSE,
            format!("close {origin} {ID} None"),
        ),
        (
            "sure-withdraw",
            "delivered",
            origin,
            strings::ACT_WITHDRAW,
            format!("withdraw {origin} {ID} None"),
        ),
    ];
    for (name, status, repo, button, call) in cases {
        let (_place, fake, mut runner) = detail_as(name, status, repo, Vec::new());
        click(&mut runner, button);
        runner.poll(Duration::from_millis(5), Duration::from_millis(200));
        assert!(writes(&fake).is_empty(), "{button}: {:?}", fake.calls());
        assert!(shows(&runner, strings::CONFIRM), "{button}");
        assert!(!shows(&runner, button), "{button}");
        wait_confirm_delay(&mut runner);
        click(&mut runner, strings::CONFIRM);
        wait_call(&mut runner, &fake, &call);
        assert_eq!(writes(&fake), vec![call]);
    }
}

#[test]
fn opening_another_message_or_another_action_cancels_the_second_click() {
    let (_place, fake, mut runner) = detail_as(
        "sure-cancel",
        "delivered",
        "acme/galivelop-grun",
        Vec::new(),
    );
    click(&mut runner, strings::ACT_CLOSE);
    assert!(shows(&runner, strings::CONFIRM));
    click(&mut runner, strings::ACT_WITHDRAW);
    // Retirar asks now; Cerrar is back.
    assert!(shows(&runner, strings::CONFIRM) && shows(&runner, strings::ACT_CLOSE));
    assert!(!shows(&runner, strings::ACT_WITHDRAW));
    click(&mut runner, strings::BACK);
    click(&mut runner, &strings::open_message("A-000005"));
    wait_call(&mut runner, &fake, "show 00000000000000000000000005");
    wait_for(&mut runner, "The fields of the contract.");
    assert!(!shows(&runner, strings::CONFIRM));
    assert!(shows(&runner, strings::ACT_WITHDRAW));
    assert!(writes(&fake).is_empty(), "{:?}", fake.calls());
}

#[test]
fn a_double_tap_does_not_confirm() {
    let origin = "acme/galivelop-grun";
    // On a loaded machine the two clicks may take longer than the delay, and then the second one rightly confirms:
    // only a pair known to be quicker is a double tap.
    let (_place, fake, mut runner) = (0..20)
        .find_map(|attempt| {
            let name = format!("sure-double-{attempt}");
            let (place, fake, mut runner) = detail_as(&name, "delivered", origin, Vec::new());
            let start = Instant::now();
            click(&mut runner, strings::ACT_CLOSE);
            click(&mut runner, strings::CONFIRM);
            (start.elapsed() < CONFIRM_DELAY).then_some((place, fake, runner))
        })
        .expect("two clicks quicker than the delay");
    runner.poll(Duration::from_millis(5), Duration::from_millis(100));
    assert!(writes(&fake).is_empty(), "{:?}", fake.calls());
    assert!(shows(&runner, strings::CONFIRM), "still pending");
    wait_confirm_delay(&mut runner);
    click(&mut runner, strings::CONFIRM);
    let call = format!("close {origin} {ID} None");
    wait_call(&mut runner, &fake, &call);
    assert_eq!(writes(&fake), vec![call]);
}

#[test]
fn acuse_still_goes_with_one_click() {
    let (_place, fake, mut runner) = detail_as("one-click", "open", "acme/gart", Vec::new());
    click(&mut runner, strings::ACT_ACK);
    wait_call(&mut runner, &fake, &format!("ack acme/gart {ID}"));
    assert!(!shows(&runner, strings::CONFIRM));
}

/// The checks of the start, fixed: `rows` and the fake client.
struct Prep {
    rows: Vec<Row>,
    client: Arc<Fake>,
}

impl Prepare for Prep {
    fn prepare(&self) -> Preparation {
        Preparation {
            report: Report {
                rows: self.rows.clone(),
                appimage: false,
            },
            client: self.client.clone(),
        }
    }
    fn add_to_menu(&self) -> Result<PathBuf, String> {
        Err("not an AppImage".into())
    }
}

fn check(name: &'static str, mark: Mark, text: &str, how: Option<&str>) -> Row {
    Row {
        name,
        mark,
        text: text.into(),
        how: how.map(str::to_owned),
    }
}

fn all_ok() -> Vec<Row> {
    vec![
        check(strings::CHECK_PYTHON, Mark::Ok, "Python 3.12", None),
        check(strings::CHECK_GIT, Mark::Ok, "git version 2.45", None),
    ]
}

/// The app as it ships, over `rows` and `fake`.
fn start_prepared(rows: Vec<Row>, fake: Arc<Fake>, place: &Place) -> TestingRunner {
    let preparer = Arc::new(Prep {
        rows,
        client: fake.clone(),
    });
    let app = gvsd_app::prepared_app(preparer, fake, Some(place.state()));
    let (mut runner, ()) = TestingRunner::new(app, (1280., 800.).into(), |_| {}, 1.);
    runner.sync_and_update();
    runner.sync_and_update();
    runner
}

#[test]
fn preparacion_paints_each_state_and_how_to_fix_it() {
    let place = Place::new("prep-states");
    let rows = vec![
        check(strings::CHECK_PYTHON, Mark::Ok, "Python 3.12", None),
        check(
            strings::CHECK_GIT,
            Mark::Fail,
            "no se encuentra",
            Some("instálalo"),
        ),
        check(
            strings::CHECK_PATH,
            Mark::Warn,
            "otro gvsd en /usr/bin/gvsd",
            Some("quítalo"),
        ),
    ];
    let mut runner = start_prepared(rows, Arc::new(Fake::default()), &place);
    wait_for(
        &mut runner,
        &marked(
            MARK_OK,
            &strings::check(strings::CHECK_DATA, strings::DATA_OK),
        ),
    );
    assert!(shows(
        &runner,
        &marked(
            MARK_OK,
            &strings::check(strings::CHECK_PYTHON, "Python 3.12")
        )
    ));
    assert!(shows(
        &runner,
        &marked(
            MARK_ERROR,
            &strings::check(strings::CHECK_GIT, "no se encuentra")
        )
    ));
    assert!(shows(&runner, &strings::how("instálalo")));
    assert!(shows(
        &runner,
        &marked(
            MARK_STALE,
            &strings::check(strings::CHECK_PATH, "otro gvsd en /usr/bin/gvsd")
        )
    ));
    assert!(shows(&runner, &strings::how("quítalo")));
}

#[test]
fn it_opens_in_preparacion_only_while_something_necessary_is_missing() {
    let place = Place::new("prep-opens");
    place.remember("acme/gart");
    let mut rows = all_ok();
    rows[1] = check(strings::CHECK_GIT, Mark::Fail, "no se encuentra", None);
    let mut runner = start_prepared(rows, Arc::new(Fake::default()), &place);
    wait_for(
        &mut runner,
        &marked(
            MARK_OK,
            &strings::check(strings::CHECK_DATA, strings::DATA_OK),
        ),
    );
    assert!(!shows(&runner, &strings::inbox_of("acme/gart")));

    let fake = Arc::new(Fake {
        fail: vec!["repos"],
        ..Fake::default()
    });
    let mut runner = start_prepared(all_ok(), fake, &place);
    wait_for(
        &mut runner,
        &marked(
            MARK_ERROR,
            &strings::check(strings::CHECK_DATA, &strings::error_code("not_allowed")),
        ),
    );
    assert!(!shows(&runner, &strings::inbox_of("acme/gart")));

    let mut runner = start_prepared(all_ok(), Arc::new(Fake::default()), &place);
    wait_for(&mut runner, &strings::inbox_of("acme/gart"));
}

#[test]
fn the_form_of_the_repo_de_datos_runs_init() {
    let place = Place::new("prep-init");
    let fake = Arc::new(Fake {
        fail: vec!["repos"],
        ..Fake::default()
    });
    let mut runner = start_prepared(all_ok(), fake.clone(), &place);
    wait_for(&mut runner, &strings::how(strings::DATA_HOW));
    click(&mut runner, strings::REMOTE_FIELD);
    runner.write_text("acme/data");
    runner.sync_and_update();
    click(&mut runner, strings::CREATE);
    click(&mut runner, strings::INIT);
    wait_call(&mut runner, &fake, "init acme/data true");
    wait_for(&mut runner, &strings::init_flags(false, true, None));
}

#[test]
fn a_repo_without_a_short_name_shows_whole() {
    // Same-named Repos of two owners stay apart; the default short name is the CLI's to give.
    for name in ["zeldris/galivelop-ade", "acme/tools", "zed/tools"] {
        assert_eq!(gvsd_app::views::repo_short(name, None), name);
    }
}

#[test]
fn the_bar_has_the_accent_fillet_under_it() {
    let place = Place::new("fillet");
    place.remember("acme/gart");
    let runner = start(Arc::new(Fake::default()), &place);
    let accent = Fill::Color(tokens::ACENTO.color());
    let fillets = runner.find_many(|node, element| {
        let area = node.layout().area;
        (element.style().background == accent && area.height() == tokens::BORDER)
            .then(|| (area.min_y(), area.width()))
    });
    assert_eq!(fillets, vec![(layout::BAR_HEIGHT - tokens::BORDER, 1280.)]);
}

#[test]
fn at_the_minimum_width_long_repo_names_stay_apart() {
    let place = Place::new("elided");
    place.remember("acme/gart");
    let mut list = fixture("list.json");
    list["items"][0]["from"] = "zeldris/galivelop-ade".into();
    list["items"][0]["to"] = "zeldris/galivelop-artifacts".into();
    let fake = Fake {
        list: Some(list),
        ..Fake::default()
    };
    let (width, height) = layout::WINDOW_MIN_SIZE;
    let mut runner = start_at(Arc::new(fake), &place, (width as f32, height as f32));
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, strings::TAB_MESSAGES);
    wait_for(&mut runner, "Gart 0.4");
    assert!(shows(&runner, "zeldr\u{2026}op-ade"));
    assert!(shows(&runner, "zeldr\u{2026}ifacts"));
}

/// How many boxes have `colour` as their background.
fn painted(runner: &TestingRunner, colour: tokens::Rgb) -> usize {
    let fill = Fill::from(colour.color());
    runner
        .find_many(|_, element| {
            Rect::try_downcast(element)
                .filter(|rect| rect.style.background == fill)
                .map(|_| ())
        })
        .len()
}

/// The window of `client` where the system gives a theme or not; Freya says «light» in the tests.
fn start_themed(client: Client, place: &Place, given: bool) -> TestingRunner {
    let app = gvsd_app::themed(
        Arc::new(AtomicBool::new(given)),
        gvsd_app::app(client, Some(place.state())),
    );
    let (mut runner, ()) = TestingRunner::new(app, (1280., 800.).into(), |_| {}, 1.);
    runner.sync_and_update();
    runner.sync_and_update();
    runner
}

fn set_theme(runner: &mut TestingRunner, theme: PreferredTheme) {
    runner.run_in(|| {
        Platform::get()
            .current_window()
            .preferred_theme
            .clone()
            .set(theme)
    });
    runner.sync_and_update();
    runner.sync_and_update();
}

#[test]
fn the_window_follows_the_theme_of_the_system_while_it_runs() {
    let place = Place::new("theme-system");
    let client = Client::Ready(Arc::new(Fake::default()));
    let mut runner = start_themed(client, &place, true);
    assert!(painted(&runner, tokens::LIGHT.fondo) > 0);
    assert_eq!(painted(&runner, tokens::DARK.fondo), 0);
    set_theme(&mut runner, PreferredTheme::Dark);
    assert!(painted(&runner, tokens::DARK.fondo) > 0);
    assert_eq!(painted(&runner, tokens::LIGHT.fondo), 0);
}

#[test]
fn the_theme_chosen_in_ajustes_beats_the_system_at_once_and_is_remembered() {
    let place = Place::new("theme-choice");
    let client = Client::Ready(Arc::new(Fake::default()));
    let mut runner = start_themed(client.clone(), &place, true);
    assert!(painted(&runner, tokens::LIGHT.fondo) > 0);
    click(&mut runner, strings::TAB_SETTINGS);
    click(&mut runner, strings::THEME_DARK);
    assert!(painted(&runner, tokens::DARK.fondo) > 0);
    assert_eq!(painted(&runner, tokens::LIGHT.fondo), 0);
    // Reopened, the app remembers it over the light system.
    let mut again = start_themed(client, &place, true);
    assert!(painted(&again, tokens::DARK.fondo) > 0);
    assert_eq!(painted(&again, tokens::LIGHT.fondo), 0);
    // «Sistema» gives the rule back to the system.
    click(&mut again, strings::TAB_SETTINGS);
    click(&mut again, strings::THEME_SYSTEM);
    assert!(painted(&again, tokens::LIGHT.fondo) > 0);
    assert_eq!(painted(&again, tokens::DARK.fondo), 0);
}

#[test]
fn without_a_theme_from_the_system_it_stays_dark() {
    let place = Place::new("theme-none");
    let client = Client::Ready(Arc::new(Fake::default()));
    let runner = start_themed(client, &place, false);
    assert!(painted(&runner, tokens::DARK.fondo) > 0);
    assert_eq!(painted(&runner, tokens::LIGHT.fondo), 0);
}

#[test]
fn the_screen_without_gvsd_is_light_on_a_light_system() {
    let place = Place::new("theme-missing");
    let runner = start_themed(Client::Missing("gvsd".into()), &place, true);
    assert!(painted(&runner, tokens::LIGHT.fondo) > 0);
    assert_eq!(painted(&runner, tokens::DARK.fondo), 0);
}

#[cfg(target_os = "linux")]
mod portal_theme {
    use gvsd_app::portal::{Portal, followed, portal_theme};
    use mundy::ColorScheme;

    use super::*;

    #[test]
    fn each_value_of_the_portal_gives_its_theme() {
        assert_eq!(
            portal_theme(ColorScheme::Light),
            Some(PreferredTheme::Light)
        );
        assert_eq!(portal_theme(ColorScheme::Dark), Some(PreferredTheme::Dark));
        assert_eq!(portal_theme(ColorScheme::NoPreference), None);
    }

    /// The window of `client` on Linux, over what `portal` says.
    fn start_over(portal: Portal, client: Client, place: &Place) -> TestingRunner {
        let app = gvsd_app::themed(
            Arc::new(AtomicBool::new(true)),
            followed(portal, gvsd_app::app(client, Some(place.state()))),
        );
        let (mut runner, ()) = TestingRunner::new(app, (1280., 800.).into(), |_| {}, 1.);
        runner.sync_and_update();
        runner.sync_and_update();
        runner
    }

    /// The portal answers from its own thread, as the real one does.
    fn answer(runner: &mut TestingRunner, portal: &Portal, scheme: ColorScheme) {
        let portal = portal.clone();
        std::thread::spawn(move || portal.set(scheme))
            .join()
            .expect("portal thread");
        runner.sync_and_update();
        runner.sync_and_update();
    }

    fn is_dark(runner: &TestingRunner) -> bool {
        painted(runner, tokens::DARK.fondo) > 0 && painted(runner, tokens::LIGHT.fondo) == 0
    }

    fn is_light(runner: &TestingRunner) -> bool {
        painted(runner, tokens::LIGHT.fondo) > 0 && painted(runner, tokens::DARK.fondo) == 0
    }

    #[test]
    fn the_window_is_dark_until_the_portal_answers_and_then_follows_it() {
        let place = Place::new("theme-portal");
        let client = Client::Ready(Arc::new(Fake::default()));
        let portal = Portal::default();
        let mut runner = start_over(portal.clone(), client, &place);
        assert!(is_dark(&runner));
        answer(&mut runner, &portal, ColorScheme::Light);
        assert!(is_light(&runner));
        answer(&mut runner, &portal, ColorScheme::Dark);
        assert!(is_dark(&runner));
        answer(&mut runner, &portal, ColorScheme::Light);
        answer(&mut runner, &portal, ColorScheme::NoPreference);
        assert!(is_dark(&runner));
    }

    #[test]
    fn an_answer_that_came_before_the_window_is_not_lost() {
        let place = Place::new("theme-portal-early");
        let portal = Portal::default();
        portal.set(ColorScheme::Light);
        let mut runner = start_over(portal.clone(), Client::Missing("gvsd".into()), &place);
        runner.sync_and_update();
        assert!(is_light(&runner));
        answer(&mut runner, &portal, ColorScheme::Dark);
        assert!(is_dark(&runner));
    }

    /// Smoke test against the real portal: it answers at least once, also with no portal or D-Bus.
    #[test]
    fn the_real_portal_answers_without_blocking() {
        let started = Instant::now();
        let portal = Portal::watch();
        assert!(started.elapsed() < Duration::from_secs(1));
        while portal.latest().is_none() {
            assert!(started.elapsed() < Duration::from_secs(30), "no answer");
            std::thread::sleep(Duration::from_millis(10));
        }
        let answer = portal.latest();
        println!("portal: {answer:?}");
        // With `GVSD_REAL_PORTAL=1` (a session with a portal) a «no preference» is a broken read, not an answer.
        let required = std::env::var("GVSD_REAL_PORTAL").as_deref() == Ok("1");
        assert!(real_answer_is_fine(answer, required), "{answer:?}");
    }

    /// Whether the answer of the real portal is acceptable: any, unless the portal is required to have a preference.
    fn real_answer_is_fine(answer: Option<ColorScheme>, required: bool) -> bool {
        !required || matches!(answer, Some(ColorScheme::Light | ColorScheme::Dark))
    }

    #[test]
    fn a_required_portal_does_not_pass_with_no_preference() {
        assert!(!real_answer_is_fine(Some(ColorScheme::NoPreference), true));
        assert!(!real_answer_is_fine(None, true));
        assert!(real_answer_is_fine(Some(ColorScheme::Dark), true));
        assert!(real_answer_is_fine(Some(ColorScheme::NoPreference), false));
    }
}

#[test]
fn ajustes_turns_the_vigia_off_and_sets_its_frequency() {
    let place = Place::new("ajustes");
    let mut runner = start(Arc::new(Fake::default()), &place);
    wait_for(&mut runner, "acme/gart");
    click(&mut runner, strings::TAB_SETTINGS);
    assert!(shows(&runner, strings::VIGIA_ON_LABEL));
    assert!(shows(&runner, &strings::vigia_minutes(5)));
    click(&mut runner, strings::VIGIA_MORE_ALT);
    assert!(shows(&runner, &strings::vigia_minutes(6)));
    click(&mut runner, strings::VIGIA_ON_LABEL);
    assert!(shows(&runner, strings::VIGIA_OFF_LABEL));
    let saved =
        std::fs::read_to_string(place.0.join("gvsd-app").join("vigia.json")).expect("saved");
    assert_eq!(saved, "{\"enabled\": false, \"minutes\": 6}\n");
}

/// The detail of a change of contract `acme/gworld` has to decide on: its Buzón item and its message.
fn on_a_change_to_decide() -> (Place, Arc<Fake>, TestingRunner) {
    let place = Place::new("change-decide");
    place.remember("acme/gworld");
    let inbox = fixture("change-inbox-consumer-decide.json");
    let mut show = fixture("change-show-seen.json");
    show["id"] = inbox["items"][0]["id"].clone();
    show["short"] = inbox["items"][0]["short"].clone();
    let fake = Arc::new(Fake {
        inbox: Some(inbox),
        show: Some(show),
        ..Fake::default()
    });
    let mut runner = start(fake.clone(), &place);
    wait_for(&mut runner, "Lock 2");
    click(&mut runner, &strings::open_message("C-000001"));
    wait_for(&mut runner, strings::ACT_AGREE);
    (place, fake, runner)
}

#[test]
fn a_change_to_decide_offers_agree_and_object_and_an_empty_objection_says_why() {
    let (_place, fake, mut runner) = on_a_change_to_decide();
    assert!(shows(&runner, strings::ACT_OBJECT));
    click(&mut runner, strings::ACT_OBJECT);
    wait_for(
        &mut runner,
        &marked(MARK_ERROR, strings::OBJECTION_NEEDS_REASON),
    );
    assert!(
        !fake.calls().iter().any(|call| call.starts_with("object")),
        "no call without a motivo: {:?}",
        fake.calls()
    );
}

#[test]
fn agree_goes_to_the_cli_without_a_motivo() {
    let (_place, fake, mut runner) = on_a_change_to_decide();
    click(&mut runner, strings::ACT_AGREE);
    let started = Instant::now();
    while !fake.calls().iter().any(|call| call.starts_with("agree")) {
        assert!(started.elapsed() < Duration::from_secs(10), "no agree call");
        runner.poll_n(Duration::from_millis(5), 1);
    }
    assert!(
        fake.calls()
            .contains(&"agree acme/gworld 00000000000000000000000001 None".to_owned()),
        "{:?}",
        fake.calls()
    );
}

/// `change-show.json` with `count` Consumers: the two of the fixture first, then pending, seen, agreed and objected
/// ones in turn, the last of them with a long motivo.
fn change_with_consumers(count: usize) -> Value {
    let mut show = fixture("change-show.json");
    let consumers = show["consumers"].as_array_mut().expect("consumers");
    if count == 1 {
        // The one that objected, the richest.
        consumers.remove(0);
    }
    consumers.truncate(2.min(count));
    for n in consumers.len()..count {
        let repo = format!("acme/consumer-{n:02}");
        consumers.push(match n % 4 {
            0 => serde_json::json!({"repo": repo, "response": "pending"}),
            1 => serde_json::json!({"repo": repo, "response": "seen"}),
            2 => serde_json::json!({"repo": repo, "response": "agreed", "reason": "fine"}),
            _ => serde_json::json!({
                "repo": repo,
                "response": "objected",
                "reason": "needs the old field ".repeat(12),
                "answered": false,
            }),
        });
    }
    show
}

/// Every label of the window ends inside it.
fn nothing_overflows(runner: &TestingRunner, width: f32, name: &str) {
    let wide = runner.find_many(|node, element| {
        Label::try_downcast(element)
            .filter(|_| node.layout().area.max_x() > width + 0.5)
            .map(|label| (label.text.to_string(), node.layout().area.max_x()))
    });
    assert!(wide.is_empty(), "{name}: wider than {width}: {wide:?}");
}

#[test]
fn the_detail_of_a_change_shows_contract_draft_and_consumers_in_both_themes() {
    let (width, height) = layout::WINDOW_MIN_SIZE;
    let size = (width as f32, height as f32);
    for count in [1, 20] {
        for (theme_name, theme) in WINDOWS {
            let name = format!("{count} consumers, {theme_name}");
            let (_place, runner) = open_detail(
                &format!("change-{count}-{theme_name}"),
                change_with_consumers(count),
                size,
                theme,
            );
            let text = |text: &str| assert!(shows(&runner, text), "{name}: {text:?}");
            text(strings::CONTRACT);
            text(&strings::contract_change(
                "grun.lock/1",
                "grun.lock/2",
                true,
            ));
            text(&strings::draft(
                "0000000000000000000000000000000000000000",
                "schemas/grun.lock.2.json",
            ));
            text(strings::CONSUMERS);
            text("acme/gworld · ✗ objected");
            text(&strings::consumer_reason("worlds reads pid on Windows"));
            text(strings::objection_answered(true));
            if count == 20 {
                text("acme/gvoice · ✓ agreed");
                text("acme/consumer-19 · ✗ objected");
                text("acme/consumer-16 · ○ pending");
                text("acme/consumer-17 · ◐ seen");
            }
            // The order: cuerpo, Contrato, Consumidores, Hilo.
            let order = [
                strings::BODY,
                strings::CONTRACT,
                strings::CONSUMERS,
                strings::THREAD,
            ]
            .map(|section| top(&runner, section));
            assert!(
                order.windows(2).all(|pair| pair[0] < pair[1]),
                "{name}: {order:?}"
            );
            nothing_overflows(&runner, size.0, &name);
        }
    }
}

#[test]
fn the_last_of_twenty_consumers_is_reached_by_scrolling_the_detail() {
    let (width, height) = layout::WINDOW_MIN_SIZE;
    let size = (width as f32, height as f32);
    let (_place, mut runner) = open_detail(
        "change-scroll",
        change_with_consumers(20),
        size,
        PreferredTheme::Dark,
    );
    let last = "acme/consumer-19 · ✗ objected";
    assert!(
        top(&runner, last) > size.1,
        "it starts below the window: {}",
        top(&runner, last)
    );
    runner.scroll((640., 400.), (0., -100_000.));
    runner.sync_and_update();
    assert!(
        top(&runner, last) < size.1,
        "it is in the window after scrolling: {}",
        top(&runner, last)
    );
}

#[test]
fn a_published_and_adapted_change_shows_the_publication_the_closure_and_each_adaptation() {
    let mut show = fixture("change-show-adapted-commit-dropped.json");
    show["closed"] =
        serde_json::json!({"at": "2000-01-02T00:00:00.000Z", "reason": "done by hand"});
    for (name, theme) in WINDOWS {
        let (_place, runner) = open_detail(
            &format!("change-adapted-{name}"),
            show.clone(),
            min_size(),
            theme,
        );
        let text = |text: &str| assert!(shows(&runner, text), "{name}: {text:?}");
        text(&strings::published(
            None,
            Some("0.5.0"),
            "2000-01-01T00:00:00.000Z",
        ));
        text(&strings::published_without(&[
            "acme/gart".to_owned(),
            "acme/gworld".to_owned(),
        ]));
        text(&strings::published_despite(&["acme/gvoice".to_owned()]));
        text(&strings::published_reason("it has to go"));
        text(&strings::closed("2000-01-02T00:00:00.000Z", "done by hand"));
        text("acme/gart · ○ pending");
        text("acme/gworld · ◐ seen");
        text(strings::objection_answered(true));
        text(&strings::adapted(
            Some("0000000000000000000000000000000000000000"),
            None,
            false,
            "2000-01-01T00:00:00.000Z",
        ));
        text(&strings::adapted(
            None,
            None,
            true,
            "2000-01-01T00:00:00.000Z",
        ));
        nothing_overflows(&runner, min_size().0, name);
    }
}

#[test]
fn an_unknown_response_of_a_consumer_shows_as_it_came() {
    let mut show = fixture("change-show.json");
    show["consumers"][0]["response"] = Value::String("vetoed".to_owned());
    let (_place, runner) = open_detail("change-unknown", show, (1280., 800.), PreferredTheme::Dark);
    assert!(shows(&runner, "acme/gvoice · · vetoed"));
}

#[test]
fn agree_ignores_a_motivo_already_typed_in_the_objection_field() {
    let (_place, fake, mut runner) = on_a_change_to_decide();
    click(&mut runner, strings::OBJECTION_FIELD);
    runner.write_text("not this way");
    runner.sync_and_update();
    click(&mut runner, strings::ACT_AGREE);
    let started = Instant::now();
    while !fake.calls().iter().any(|call| call.starts_with("agree")) {
        assert!(started.elapsed() < Duration::from_secs(10), "no agree call");
        runner.poll_n(Duration::from_millis(5), 1);
    }
    let agrees: Vec<String> = fake
        .calls()
        .into_iter()
        .filter(|call| call.starts_with("agree"))
        .collect();
    assert_eq!(
        agrees,
        vec!["agree acme/gworld 00000000000000000000000001 None".to_owned()]
    );
}

/// The minimum size of the window.
fn min_size() -> (f32, f32) {
    let (width, height) = layout::WINDOW_MIN_SIZE;
    (width as f32, height as f32)
}

#[test]
fn a_message_of_the_v0_5_shows_neither_contract_nor_consumers() {
    for (name, theme) in WINDOWS {
        let (_place, runner) = open_detail(
            &format!("change-none-{name}"),
            fixture("show.json"),
            min_size(),
            theme,
        );
        for section in [strings::CONTRACT, strings::CONSUMERS] {
            assert!(!shows(&runner, section), "{name}: {section}");
        }
        assert!(shows(&runner, strings::THREAD) && shows(&runner, strings::EVENTS));
    }
}

/// Whether a label of the window contains `text`.
fn shows_part(runner: &TestingRunner, text: &str) -> bool {
    !runner
        .find_many(|_, element| {
            Label::try_downcast(element)
                .filter(|label| label.text.contains(text))
                .map(|_| ())
        })
        .is_empty()
}

#[test]
fn a_state_that_cannot_be_saved_says_so_also_in_the_buzon_it_leaves_for() {
    let place = Place::new("save-error");
    // The folder of the state file is a file: saving fails.
    let blocker = place.0.join("blocker");
    std::fs::write(&blocker, "x").expect("a file");
    let app = gvsd_app::app(
        Client::Ready(Arc::new(Fake::default())),
        Some(StateFile::new(blocker.join("state.json"))),
    );
    let (mut runner, ()) = TestingRunner::new(app, (1280., 800.).into(), |_| {}, 1.);
    runner.sync_and_update();
    runner.sync_and_update();
    wait_for(&mut runner, "acme/gart");
    click(&mut runner, &strings::choose_repo("acme/gart"));
    wait_for(&mut runner, "Need a contract");
    assert!(shows(&runner, &strings::inbox_of("acme/gart")));
    assert!(
        shows_part(&runner, &strings::not_remembered("")[..12]),
        "the Buzón shows why the Repo was not remembered"
    );
}

#[test]
fn a_theme_that_cannot_be_saved_does_not_say_the_repo_was_not_remembered() {
    let place = Place::new("save-error-theme");
    let blocker = place.0.join("blocker");
    std::fs::write(&blocker, "x").expect("a file");
    let app = gvsd_app::app(
        Client::Ready(Arc::new(Fake::default())),
        Some(StateFile::new(blocker.join("state.json"))),
    );
    let (mut runner, ()) = TestingRunner::new(app, (1280., 800.).into(), |_| {}, 1.);
    runner.sync_and_update();
    runner.sync_and_update();
    wait_for(&mut runner, "acme/gart");
    click(&mut runner, strings::TAB_SETTINGS);
    click(&mut runner, strings::THEME_DARK);
    assert!(shows_part(&runner, &strings::not_remembered("")[..12]));
    assert!(
        !shows_part(&runner, "recordar el Repo"),
        "the theme is not a Repo"
    );
}

#[test]
fn stale_and_error_show_in_the_repos_the_messages_and_the_detail() {
    let stale = marked(MARK_STALE, strings::STALE);
    let error = marked(MARK_ERROR, &strings::error_code("not_allowed"));
    // Stale: the three views read the same fake.
    let place = Place::new("stale-all");
    place.remember("acme/gart");
    let fake = Arc::new(Fake {
        stale: true,
        ..Fake::default()
    });
    let mut runner = start(fake, &place);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, strings::TAB_REPOS);
    wait_for(&mut runner, "acme/gart");
    assert!(shows(&runner, &stale), "Repos");
    click(&mut runner, strings::TAB_MESSAGES);
    wait_for(&mut runner, "Gart 0.4");
    assert!(shows(&runner, &stale), "Mensajes");
    click(&mut runner, strings::TAB_INBOX);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, &strings::open_message("P-000001"));
    wait_for(&mut runner, "The fields of the contract.");
    assert!(shows(&runner, &stale), "Detalle");
    // Error: Mensajes and Detalle (a failing `repo list` opens Preparación instead of Repos).
    let place = Place::new("error-messages");
    place.remember("acme/gart");
    let fake = Arc::new(Fake {
        fail: vec!["list"],
        ..Fake::default()
    });
    let mut runner = start(fake, &place);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, strings::TAB_MESSAGES);
    wait_for(&mut runner, &error);
    assert!(
        shows(&runner, &strings::error_reason("wrong_repo")),
        "Mensajes"
    );
    let place = Place::new("error-detail");
    place.remember("acme/gart");
    let fake = Arc::new(Fake {
        fail: vec!["show"],
        ..Fake::default()
    });
    let mut runner = start(fake, &place);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, &strings::open_message("P-000001"));
    wait_for(&mut runner, &error);
    assert!(
        shows(&runner, &strings::error_reason("wrong_repo")),
        "Detalle"
    );
}

#[test]
fn the_tab_lit_in_the_detail_is_the_one_it_was_opened_from() {
    let lit = |runner: &TestingRunner, tab: &str| {
        let on = [&tokens::DARK, &tokens::LIGHT].map(|palette| tokens::chamfer(palette, true));
        let found = runner.find_many(|_, element| {
            Rect::try_downcast(element)
                .filter(|_| element.accessibility().builder.label() == Some(tab))
                .map(|rect| on.contains(&rect.style.background))
        });
        assert_eq!(found.len(), 1, "{tab}");
        found[0]
    };
    let (_place, _fake, mut runner) = detail_as("lit-inbox", "open", "acme/gart", Vec::new());
    let from_inbox = (
        lit(&runner, strings::TAB_INBOX),
        lit(&runner, strings::TAB_MESSAGES),
    );
    click(&mut runner, strings::BACK);
    wait_for(&mut runner, "Need a contract");
    click(&mut runner, strings::TAB_MESSAGES);
    wait_for(&mut runner, "Gart 0.4");
    click(&mut runner, &strings::open_message("P-000001"));
    wait_for(&mut runner, "The fields of the contract.");
    let from_messages = (
        lit(&runner, strings::TAB_INBOX),
        lit(&runner, strings::TAB_MESSAGES),
    );
    assert_ne!(from_inbox, from_messages);
    assert!(
        from_inbox.0 && !from_inbox.1,
        "opened from the Buzón: {from_inbox:?}"
    );
    assert!(from_messages.1 && !from_messages.0, "{from_messages:?}");
}

#[test]
fn the_answer_of_an_action_scrolls_with_the_detail() {
    let (width, height) = layout::WINDOW_MIN_SIZE;
    let size = (width as f32, height as f32);
    let mut show = show_with_files(93);
    show["status"] = Value::String("open".into());
    show["id"] = Value::String(ID.into());
    let (_place, _fake, mut runner) =
        detail_of("answer-scrolls", show, "acme/gart", vec!["ack"], size);
    click(&mut runner, strings::ACT_ACK);
    let error = marked(MARK_ERROR, &strings::error_code("not_allowed"));
    wait_for(&mut runner, &error);
    // The action asks for the detail again: until it comes back there is nothing to scroll.
    let last = strings::ignored(Some("after_two"));
    wait_for(&mut runner, &last);
    let before = top(&runner, &error);
    runner.scroll((480., 400.), (0., -100_000.));
    runner.sync_and_update();
    assert!(
        !shows(&runner, &error) || top(&runner, &error) < before,
        "the answer goes up with the content (it was at {before})"
    );
    assert!(
        top(&runner, &last) < size.1,
        "the end of the detail is in the window"
    );
}

#[test]
fn the_detail_of_a_proposal_shows_repos_commit_reason_and_applied_version() {
    let (_place, _fake, runner) = detail_of(
        "proposal-deferred",
        fixture("proposal-show-deferred.json"),
        "acme/gart",
        Vec::new(),
        (1280., 800.),
    );
    assert!(shows(&runner, "proposal"));
    assert!(shows(&runner, "▲ deferred"));
    assert!(shows(&runner, strings::PROPOSAL));
    assert!(shows(&runner, "Repos afectados: acme/galivelop-grun"));
    assert!(shows(&runner, "Commit 0123abc"));
    assert!(shows(&runner, "Motivo: next quarter"));
    assert!(!shows(&runner, "Aplicada en la versión 0.12.0"));
    // A Consulta's sections are not there.
    assert!(!shows(&runner, strings::SCOPE) && !shows(&runner, strings::ANSWER));

    let (_place, _fake, runner) = detail_of(
        "proposal-applied",
        fixture("proposal-show-applied.json"),
        "acme/galivelop-grun",
        Vec::new(),
        (1280., 800.),
    );
    assert!(shows(&runner, "✓ applied"));
    assert!(shows(&runner, "Aplicada en la versión 0.12.0"));
    assert!(!shows(&runner, "Motivo: next quarter"));
}

#[test]
fn the_detail_of_a_consulta_shows_its_scope_deadline_and_answer() {
    let (_place, _fake, runner) = detail_of(
        "consulta-answered",
        fixture("consulta-show-answered.json"),
        "acme/galivelop-grun",
        Vec::new(),
        (1280., 800.),
    );
    assert!(shows(&runner, strings::SCOPE));
    assert!(shows(&runner, "Rutas: src/fonts.rs, docs"));
    assert!(shows(&runner, "Commit 0123abc"));
    assert!(shows(&runner, "Plazo 9999-12-31"));
    assert!(shows(&runner, strings::ANSWER));
    assert!(shows(
        &runner,
        "It is chosen in src/fonts.rs by the first match.\nSee also docs/fonts.md."
    ));
    assert!(!shows(&runner, strings::PROPOSAL));

    // Not answered yet: the scope shows and the answer section does not.
    let (_place, _fake, runner) = detail_of(
        "consulta-asked",
        fixture("consulta-show.json"),
        "acme/gart",
        Vec::new(),
        (1280., 800.),
    );
    assert!(shows(&runner, strings::SCOPE));
    assert!(!shows(&runner, strings::ANSWER));
}

#[test]
fn a_proposal_offers_only_the_actions_the_app_can_do() {
    let all = [
        strings::ACT_ACK,
        strings::ACT_ACCEPT,
        strings::ACT_REJECT,
        strings::ACT_CLOSE,
        strings::ACT_WITHDRAW,
        strings::ACT_REPLY,
    ];
    for (name, status, repo, wanted) in [
        (
            "proposal-open",
            "open",
            "acme/gart",
            vec![strings::ACT_ACK, strings::ACT_REPLY],
        ),
        (
            "proposal-deferred-dest",
            "deferred",
            "acme/gart",
            vec![strings::ACT_ACCEPT, strings::ACT_REPLY],
        ),
        (
            "proposal-deferred-origin",
            "deferred",
            "acme/galivelop-grun",
            vec![strings::ACT_WITHDRAW, strings::ACT_REPLY],
        ),
        ("proposal-final", "applied", "acme/gart", vec![]),
    ] {
        let mut show = fixture("proposal-show-deferred.json");
        show["status"] = Value::String(status.into());
        let (_place, _fake, runner) = detail_of(name, show, repo, Vec::new(), (1280., 800.));
        for text in all {
            assert_eq!(
                shows(&runner, text),
                wanted.contains(&text),
                "{text:?} as {repo} on {status}"
            );
        }
    }
}
