//! The model of the interface, without Freya: what each view shows and the calls to `gvsd` it waits for.
//!
//! No domain logic: every value comes from `gvsd --json` as it is. The calls are [`Job`]s that run off the UI
//! thread; their [`Outcome`] comes back through [`Model::apply`]. Each view keeps a sequence number, so an answer
//! to an older call (a reload pressed twice) never overwrites a newer one.
use std::collections::HashMap;
use std::sync::Arc;
use std::time::{Duration, Instant};

use gvsd_client::contract::{Channel, Init, PendingAction, Status};
use gvsd_client::{
    CallError, Gvsd, Inbox, Inboxes, ListFilters, Message, MessageList, Repos, WriteAnswer,
};

use crate::setup::{Preparation, Report, SharedPrepare};
use crate::state::{AppState, StateFile};
use crate::strings;
use crate::tokens::ThemeChoice;
use crate::update::{Version, newest_after};
use crate::update_check::read_update;
use crate::updater::{self, Installed, Installer};
use crate::vigia_run::{Settings, VigiaDir, clamp_minutes};

/// The client the app talks to; a fake one in the tests.
pub type SharedGvsd = Arc<dyn Gvsd + Send + Sync>;

/// What a view holds of its call.
#[derive(Debug)]
pub enum Load<T> {
    /// Not asked yet.
    Idle,
    Loading,
    Ready(T),
    Failed(CallError),
}

impl<T> Load<T> {
    pub fn is_loading(&self) -> bool {
        matches!(self, Self::Loading)
    }

    pub fn ready(&self) -> Option<&T> {
        match self {
            Self::Ready(value) => Some(value),
            _ => None,
        }
    }
}

/// The view on screen.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Screen {
    /// Preparación: what the app needs and how to fix it.
    Prep,
    Repos,
    Inbox,
    Messages,
    Detail,
    /// Ajustes: the Vigía.
    Settings,
}

/// An action of the person on a message, without its arguments.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ActionKind {
    Ack,
    Accept,
    Reject,
    Close,
    Withdraw,
    Reply,
    /// Conformidad with a change of contract.
    Agree,
    /// Objeción to a change of contract.
    Object,
}

impl ActionKind {
    /// Whether the action asks for a second click before it goes: those that cannot be undone and end the
    /// message for the other side (Q-44).
    pub fn needs_confirmation(self) -> bool {
        matches!(self, Self::Reject | Self::Close | Self::Withdraw)
    }
}

/// The least time between the first click of an action that asks for confirmation and the second one: a
/// quicker second click (a double tap by mistake on the Deck) is ignored and the confirmation stays pending.
pub const CONFIRM_DELAY: Duration = Duration::from_millis(500);

/// What the person has written for the actions of a message and not sent yet: it survives the reloads and
/// a refused action, and goes only when the action that used it goes through.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Draft {
    /// The motivo of a Rechazo.
    pub reason: String,
    /// The text of a respuesta.
    pub reply: String,
}

/// A field of a [`Draft`].
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DraftField {
    Reason,
    Reply,
}

/// An action of the person with its arguments: the write call it becomes.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Action {
    /// `ack`.
    Ack,
    /// `accept --person`.
    Accept,
    /// `reject --person [--reason]`.
    Reject(Option<String>),
    /// `close`.
    Close,
    /// `withdraw`.
    Withdraw,
    /// `reply <text>`.
    Reply(String),
    /// `agree --person [--reason]`.
    Agree(Option<String>),
    /// `object --person --reason`: the reason is required.
    Object(String),
}

/// Why an action was not sent at all.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refusal {
    /// An Objeción with an empty or blank motivo.
    EmptyReason,
}

/// The actions that make sense on `message` for the Repo `repo`, by its status and the role of `repo`.
///
/// A mirror of the rules of the core (`gvsd/core.py`) only to hide what would be refused: the CLI has the last
/// word, and an unknown status or Canal (a newer CLI) offers nothing.
///
/// `pending` is what the Buzón says the item waits for (`None` if it is not in the Buzón): a change of contract
/// offers Conformidad and Objeción only for `decide`; its other actions are the CLI's and an unknown
/// one offers nothing.
pub fn available(
    message: &Message,
    repo: &str,
    pending: Option<&PendingAction>,
) -> Vec<ActionKind> {
    let destination = message.to.as_deref() == Some(repo);
    let origin = message.from == repo;
    let status = &message.status;
    let mut kinds = Vec::new();
    match message.channel {
        Channel::Request => {
            let open = matches!(
                status,
                Status::Open
                    | Status::Waiting
                    | Status::Seen
                    | Status::Accepted
                    | Status::Delivered
            );
            if destination && *status == Status::Open {
                kinds.push(ActionKind::Ack);
            }
            if destination && *status == Status::Seen {
                kinds.extend([ActionKind::Accept, ActionKind::Reject]);
            }
            if origin && *status == Status::Delivered {
                kinds.push(ActionKind::Close);
            }
            if origin && open {
                kinds.push(ActionKind::Withdraw);
            }
            if (origin || destination) && open {
                kinds.push(ActionKind::Reply);
            }
        }
        Channel::Notice if *status == Status::Open => {
            if destination {
                kinds.push(ActionKind::Ack);
            }
            if origin {
                kinds.push(ActionKind::Withdraw);
            }
        }
        Channel::Change => kinds.extend(change_actions(message, repo, pending)),
        // `reject` and `defer` ask for a reason and `apply` for a version: they stay with the CLI.
        Channel::Proposal => {
            let open = matches!(
                status,
                Status::Open | Status::Seen | Status::Accepted | Status::Deferred
            );
            if destination && *status == Status::Open {
                kinds.push(ActionKind::Ack);
            }
            if destination && matches!(status, Status::Seen | Status::Deferred) {
                kinds.push(ActionKind::Accept);
            }
            if origin && open {
                kinds.push(ActionKind::Withdraw);
            }
            if (origin || destination) && open {
                kinds.push(ActionKind::Reply);
            }
        }
        _ => {}
    }
    kinds
}

/// The actions of a Consumer on a change of contract: until it is published, its answer can change (v0.6), so the
/// detail says it from the Consumer's own response when it carries it, and from the Buzón (`pending`) when not.
/// The CLI asks for the Acuse before the first answer.
fn change_actions(
    message: &Message,
    repo: &str,
    pending: Option<&PendingAction>,
) -> Vec<ActionKind> {
    use gvsd_client::contract::ConsumerResponse as Response;
    let breaking = message.contract.as_ref().is_some_and(|c| c.breaking);
    if let Some(consumer) = message.consumers.iter().find(|c| c.repo == repo)
        && message.status == Status::Open
        && breaking
    {
        return match consumer.response {
            Response::Pending => vec![ActionKind::Ack],
            Response::Seen => vec![ActionKind::Agree, ActionKind::Object],
            Response::Agreed => vec![ActionKind::Object],
            Response::Objected => vec![ActionKind::Agree],
            _ => Vec::new(),
        };
    }
    match pending {
        Some(PendingAction::Ack) => vec![ActionKind::Ack],
        Some(PendingAction::Decide) => vec![ActionKind::Agree, ActionKind::Object],
        _ => Vec::new(),
    }
}

/// How often the open window reads `vigia.json` again while nothing else happens.
const VIGIA_REREAD: Duration = Duration::from_secs(10);

/// A call to `gvsd`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Request {
    Repos,
    /// The Buzones of every Repo of the data repo, in one call (`inbox --all`).
    Inboxes,
    /// The Buzón of one Repo: only when `Inboxes` cannot give it.
    Inbox(String),
    List(ListFilters),
    Show(String),
    /// An action of the person, by the Repo `repo` on the message `id`.
    Act {
        repo: String,
        id: String,
        action: Action,
    },
    /// The checks of the start (Python, git, the copy of the CLI, the launchers).
    Prepare,
    /// `init --data <data> [--create]`.
    Init {
        data: String,
        create: bool,
    },
    /// Download, check and install `version`.
    Update(Version),
}

/// The new version of the app, from the notice to the end of its install.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum UpdateState {
    /// Nothing newer than the installed version.
    None,
    Available(Version),
    Downloading(Version),
    /// It failed (hash included); nothing was changed. The button tries again.
    Failed(Version, String),
    /// Done: restarting, or the system installer opened.
    Done(Version, Installed),
}

/// A call to run off the UI thread.
pub struct Job {
    client: SharedGvsd,
    preparer: Option<SharedPrepare>,
    installer: Arc<dyn Installer>,
    seq: u64,
    pub request: Request,
}

impl Job {
    /// Runs the call (blocks: it is meant for `blocking::unblock`).
    pub fn run(self) -> Outcome {
        let answer = match &self.request {
            Request::Repos => Answer::Repos(self.client.repo_list()),
            Request::Inboxes => Answer::Inboxes(self.client.inboxes()),
            Request::Inbox(repo) => Answer::Inbox(self.client.inbox(repo)),
            Request::List(filters) => Answer::List(self.client.list(filters)),
            Request::Show(id) => Answer::Show(Box::new(self.client.show(id))),
            Request::Act { repo, id, action } => Answer::Act(Box::new(match action {
                Action::Ack => self.client.ack(repo, id),
                Action::Accept => self.client.accept(repo, id),
                Action::Reject(reason) => self.client.reject(repo, id, reason.as_deref()),
                Action::Close => self.client.close(repo, id, None),
                Action::Withdraw => self.client.withdraw(repo, id, None),
                Action::Reply(text) => self.client.reply(repo, id, text),
                Action::Agree(reason) => self.client.agree(repo, id, reason.as_deref()),
                Action::Object(reason) => self.client.object(repo, id, reason),
            })),
            Request::Prepare => match &self.preparer {
                Some(preparer) => Answer::Prepared(Box::new(preparer.prepare())),
                None => Answer::Nothing,
            },
            Request::Init { data, create } => {
                Answer::Init(Box::new(self.client.init(data, *create)))
            }
            Request::Update(version) => Answer::Updated(self.installer.install(*version)),
        };
        Outcome {
            seq: self.seq,
            answer,
        }
    }
}

/// The answer of a [`Job`].
pub struct Outcome {
    seq: u64,
    answer: Answer,
}

enum Answer {
    Repos(Result<Repos, CallError>),
    Inboxes(Result<Inboxes, CallError>),
    Inbox(Result<Inbox, CallError>),
    List(Result<MessageList, CallError>),
    Show(Box<Result<Message, CallError>>),
    Act(Box<Result<WriteAnswer, CallError>>),
    Prepared(Box<Preparation>),
    Init(Box<Result<Init, CallError>>),
    Updated(Result<Installed, String>),
    Nothing,
}

/// The sequence number of the last call of each view.
#[derive(Default)]
struct Seqs {
    repos: u64,
    inbox: u64,
    list: u64,
    detail: u64,
    action: u64,
    setup: u64,
    init: u64,
    update: u64,
}

pub struct Model {
    client: SharedGvsd,
    state_file: Option<StateFile>,
    screen: Screen,
    /// The Repo que actúa: chosen in the Repos view.
    repo: Option<String>,
    /// Where the detail goes back to.
    back: Screen,
    filters: ListFilters,
    detail_id: Option<String>,
    repos: Load<Repos>,
    inbox: Load<Inbox>,
    /// The last answer of `inbox --all`, until an action or a new call: another Repo shows from it.
    inboxes: Option<Inboxes>,
    /// Whether the call of the Buzón running is `inbox --all`, which serves whatever Repo is chosen.
    all_in_flight: bool,
    list: Load<MessageList>,
    detail: Load<Message>,
    /// The last action of the person in the detail: its answer, or its error.
    action: Load<WriteAnswer>,
    /// The message and the action of the last action asked.
    acted: Option<(String, Action)>,
    /// The last action the model did not send, and why.
    refusal: Option<Refusal>,
    /// The drafts of the actions, by message id.
    drafts: HashMap<String, Draft>,
    /// The action of the detail waiting for its second click: opening a message, reloading or any other
    /// action cancels it; with the time of its first click.
    confirming: Option<(ActionKind, Instant)>,
    /// Why the last choice of Repo could not be remembered.
    save_error: Option<String>,
    /// The theme chosen in Ajustes.
    theme: ThemeChoice,
    next_seq: u64,
    seqs: Seqs,
    jobs: Vec<Job>,
    /// The Buzón of the remembered Repo waits for `repo list` before it is asked.
    inbox_after_repos: bool,
    /// The checks of the start; `None` when the app was given a client ready (the tests of H5).
    preparer: Option<SharedPrepare>,
    setup: Load<Report>,
    /// The start is still deciding where to open: Preparación if something necessary is missing, else as in H5.
    opening: bool,
    /// The Repo remembered, for the start.
    remembered: Option<String>,
    /// The form of the Repo de datos.
    init_remote: String,
    init_create: bool,
    init: Load<Init>,
    /// What «Añadir al menú» gave: the file written or the error.
    menu: Option<Result<std::path::PathBuf, String>>,
    /// Where `vigia.json` lives (next to the state file) and the registration at login it follows.
    vigia_dir: Option<VigiaDir>,
    vigia: Settings,
    autostart: fn(bool) -> Result<(), String>,
    launcher: fn() -> Result<(), String>,
    vigia_error: Option<String>,
    update: UpdateState,
    installer: Arc<dyn Installer>,
    /// The installed version, what the notice compares with.
    current: String,
    /// Whether the window had the focus at the last look, and when the window last refreshed by itself.
    focused: bool,
    last_refresh: Instant,
    /// When `vigia.json` was last read by the window's look.
    last_vigia_read: Instant,
    /// A focus gained in the Buzón that could not refresh yet (a call was running): it refreshes when it can.
    focus_pending: bool,
}

/// Whether the open window refreshes the Buzón now: when it just got the focus or when `since_last` reaches
/// `interval`, and never while a call is already running.
pub fn refresh_due(
    focus_gained: bool,
    since_last: Duration,
    interval: Duration,
    loading: bool,
) -> bool {
    !loading && (focus_gained || since_last >= interval)
}

fn no_autostart(_: bool) -> Result<(), String> {
    Ok(())
}

fn no_launch() -> Result<(), String> {
    Ok(())
}

impl Model {
    /// The model over `client`, with the Repo remembered in `state_file`: its Buzón, or the Repos without one.
    pub fn load(client: SharedGvsd, state_file: Option<StateFile>) -> Self {
        Self::new(client, state_file, None)
    }

    /// The model of the app: it opens in Preparación, runs the checks of `preparer` and, once `repo list` answers,
    /// moves to the Buzón (or the Repos) unless something necessary is missing.
    pub fn load_prepared(
        client: SharedGvsd,
        state_file: Option<StateFile>,
        preparer: SharedPrepare,
    ) -> Self {
        Self::new(client, state_file, Some(preparer))
    }

    fn new(
        client: SharedGvsd,
        state_file: Option<StateFile>,
        preparer: Option<SharedPrepare>,
    ) -> Self {
        let remembered = state_file.as_ref().map(StateFile::load).unwrap_or_default();
        let vigia_dir = state_file
            .as_ref()
            .and_then(|file| file.path().parent())
            .map(VigiaDir::new);
        // Only the app with the real configuration folder registers itself at login; the tests never do.
        let real = state_file.as_ref().map(StateFile::path)
            == StateFile::default_location().as_ref().map(StateFile::path);
        let mut model = Self {
            client,
            state_file,
            screen: Screen::Repos,
            repo: None,
            back: Screen::Messages,
            filters: ListFilters::default(),
            detail_id: None,
            repos: Load::Idle,
            inbox: Load::Idle,
            inboxes: None,
            all_in_flight: false,
            list: Load::Idle,
            detail: Load::Idle,
            action: Load::Idle,
            acted: None,
            refusal: None,
            drafts: HashMap::new(),
            confirming: None,
            save_error: None,
            theme: remembered.theme,
            next_seq: 0,
            seqs: Seqs::default(),
            jobs: Vec::new(),
            inbox_after_repos: false,
            preparer,
            setup: Load::Idle,
            opening: false,
            remembered: remembered.repo.clone(),
            init_remote: String::new(),
            init_create: false,
            init: Load::Idle,
            menu: None,
            vigia: vigia_dir
                .as_ref()
                .map(VigiaDir::load_settings)
                .unwrap_or_default(),
            vigia_dir,
            autostart: if real {
                crate::autostart::sync
            } else {
                no_autostart
            },
            launcher: if real {
                crate::autostart::launch
            } else {
                no_launch
            },
            vigia_error: None,
            update: UpdateState::None,
            installer: Arc::new(updater::Real),
            current: updater::current().to_owned(),
            focused: true,
            last_refresh: Instant::now(),
            last_vigia_read: Instant::now(),
            focus_pending: false,
        };
        model.refresh_update();
        if model.preparer.is_some() {
            model.screen = Screen::Prep;
            model.repo = remembered.repo;
            model.opening = true;
            model.ask(Request::Prepare);
            return model;
        }
        model.ask(Request::Repos);
        match remembered.repo {
            Some(repo) => {
                // gvsd takes a file lock per call (up to 30 s): the Buzón is asked once `repo list` is back,
                // not at the same time, so the two calls never queue on the lock.
                model.repo = Some(repo);
                model.screen = Screen::Inbox;
                model.inbox = Load::Loading;
                model.inbox_after_repos = true;
            }
            None => model.go(Screen::Repos),
        }
        model
    }

    pub fn screen(&self) -> Screen {
        self.screen
    }

    /// The checks of the start, if the app runs them.
    pub fn setup(&self) -> &Load<Report> {
        &self.setup
    }

    /// Whether something necessary is missing: a ✗ of the checks, or `repo list` failing (the Repo de datos).
    pub fn needs_setup(&self) -> bool {
        self.setup.ready().is_some_and(Report::missing) || matches!(self.repos, Load::Failed(_))
    }

    /// Whether `repo list` failed because the program of `gvsd` could not start: its help, not the form of `init`.
    pub fn program_missing(&self) -> bool {
        matches!(self.repos, Load::Failed(CallError::NotStarted { .. }))
    }

    /// «Volver a comprobar»: the checks again, then `repo list`; the copy and the launchers are redone only if
    /// missing or of another version (gvsd-setup).
    pub fn recheck(&mut self) {
        if self.preparer.is_some() && !self.setup.is_loading() {
            self.ask(Request::Prepare);
        } else if self.preparer.is_none() && !self.repos.is_loading() {
            self.ask(Request::Repos);
        }
    }

    pub fn init_remote(&self) -> &str {
        &self.init_remote
    }

    pub fn set_init_remote(&mut self, text: String) {
        self.init_remote = text;
    }

    pub fn init_create(&self) -> bool {
        self.init_create
    }

    pub fn toggle_init_create(&mut self) {
        self.init_create = !self.init_create;
    }

    pub fn init(&self) -> &Load<Init> {
        &self.init
    }

    /// `gvsd init --data <remote> [--create]` with the form, unless one runs or the remote is empty.
    pub fn run_init(&mut self) {
        let data = self.init_remote.trim().to_owned();
        if data.is_empty() || self.init.is_loading() {
            return;
        }
        let create = self.init_create;
        self.ask(Request::Init { data, create });
    }

    /// What «Añadir al menú» gave.
    pub fn menu(&self) -> Option<&Result<std::path::PathBuf, String>> {
        self.menu.as_ref()
    }

    /// «Añadir al menú»: writes the `.desktop` of the AppImage (a small file: on the spot).
    pub fn add_to_menu(&mut self) {
        if let Some(preparer) = &self.preparer {
            self.menu = Some(preparer.add_to_menu());
        }
    }

    pub fn repo(&self) -> Option<&str> {
        self.repo.as_deref()
    }

    pub fn filters(&self) -> &ListFilters {
        &self.filters
    }

    pub fn repos(&self) -> &Load<Repos> {
        &self.repos
    }

    pub fn inbox(&self) -> &Load<Inbox> {
        &self.inbox
    }

    pub fn list(&self) -> &Load<MessageList> {
        &self.list
    }

    pub fn detail(&self) -> &Load<Message> {
        &self.detail
    }

    /// The answer of the last action, if it was on the message of the detail: an action on another message
    /// never shows over this one.
    pub fn action(&self) -> Option<&Load<WriteAnswer>> {
        let here = self.acted.as_ref().map(|(id, _)| id) == self.detail_id.as_ref();
        here.then_some(&self.action)
    }

    /// Whether the action running is on the message of the detail.
    pub fn acting_here(&self) -> bool {
        self.acting() && self.action().is_some()
    }

    /// Whether an action of the person is running: no other one starts until its answer is back.
    pub fn acting(&self) -> bool {
        self.action.is_loading()
    }

    /// The actions the person can take on the message of the detail, by the Repo que actúa.
    pub fn actions(&self) -> Vec<ActionKind> {
        match (self.detail.ready(), self.repo.as_deref()) {
            (Some(message), Some(repo)) => {
                let pending = self.inbox.ready().and_then(|inbox| {
                    inbox
                        .items
                        .iter()
                        .find(|item| item.id == message.id)
                        .map(|item| &item.action)
                });
                available(message, repo, pending)
            }
            _ => Vec::new(),
        }
    }

    /// Runs `action` on the message of the detail by the Repo que actúa, unless another action is running.
    pub fn act(&mut self, action: Action) {
        self.confirming = None;
        self.refusal = None;
        if matches!(&action, Action::Object(reason) if reason.trim().is_empty()) {
            self.refusal = Some(Refusal::EmptyReason);
            return;
        }
        if self.acting() {
            return;
        }
        let (Some(repo), Some(message)) = (self.repo.clone(), self.detail.ready()) else {
            return;
        };
        let id = message.id.clone();
        self.acted = Some((id.clone(), action.clone()));
        self.ask(Request::Act { repo, id, action });
    }

    /// Why the last action was not sent, until the next action or the next message opened.
    pub fn refusal(&self) -> Option<Refusal> {
        self.refusal
    }

    /// The action of the detail waiting for its second click, if any.
    pub fn confirming(&self) -> Option<ActionKind> {
        self.confirming.map(|(kind, _)| kind)
    }

    /// Asks for the second click of `kind`, first clicked at `now`, unless an action is running; it replaces
    /// the one pending.
    pub fn confirm(&mut self, kind: ActionKind, now: Instant) {
        if !self.acting() {
            self.confirming = Some((kind, now));
        }
    }

    /// The second click of `kind` at `now`: runs `action` if `kind` is the one pending and at least
    /// [`CONFIRM_DELAY`] has passed since its first click; a quicker one is ignored and it stays pending.
    pub fn confirmed(&mut self, kind: ActionKind, action: Action, now: Instant) {
        match self.confirming {
            Some((pending, since))
                if pending == kind && now.saturating_duration_since(since) >= CONFIRM_DELAY =>
            {
                self.act(action)
            }
            _ => {}
        }
    }

    /// What the person has written for the actions of the message `id`.
    pub fn draft(&self, id: &str) -> Draft {
        self.drafts.get(id).cloned().unwrap_or_default()
    }

    /// Keeps `text` as the `field` of the draft of the message `id`.
    pub fn set_draft(&mut self, id: &str, field: DraftField, text: String) {
        let draft = self.drafts.entry(id.to_owned()).or_default();
        match field {
            DraftField::Reason => {
                draft.reason = text;
                self.refusal = None;
            }
            DraftField::Reply => draft.reply = text,
        }
    }

    pub fn save_error(&self) -> Option<&str> {
        self.save_error.as_deref()
    }

    /// The Repos known, from the last `repo list` (for the filter by Repo).
    pub fn known_repos(&self) -> Vec<String> {
        self.repos
            .ready()
            .map(|repos| repos.repos.iter().map(|repo| repo.repo.clone()).collect())
            .unwrap_or_default()
    }

    pub fn has_jobs(&self) -> bool {
        !self.jobs.is_empty()
    }

    pub fn take_jobs(&mut self) -> Vec<Job> {
        std::mem::take(&mut self.jobs)
    }

    /// Shows `screen`, loading it the first time.
    pub fn go(&mut self, screen: Screen) {
        self.opening = false;
        self.screen = screen;
        let idle = match screen {
            Screen::Prep => false,
            Screen::Repos => matches!(self.repos, Load::Idle),
            Screen::Inbox => matches!(self.inbox, Load::Idle),
            Screen::Messages => matches!(self.list, Load::Idle),
            Screen::Detail => matches!(self.detail, Load::Idle),
            Screen::Settings => false,
        };
        if idle {
            self.reload();
        }
    }

    /// Asks `gvsd` again for the view on screen, unless its call is still running: a second one would only
    /// queue on the lock of gvsd.
    pub fn reload(&mut self) {
        self.confirming = None;
        self.refresh_update();
        if self.view_loading() {
            return;
        }
        if self.screen == Screen::Inbox {
            // A manual refresh also moves the clock of the interval.
            self.last_refresh = Instant::now();
        }
        let request = match self.screen {
            Screen::Prep => {
                self.recheck();
                None
            }
            Screen::Repos => Some(Request::Repos),
            Screen::Inbox => self.repo.as_ref().map(|_| Request::Inboxes),
            Screen::Messages => Some(Request::List(self.filters.clone())),
            Screen::Detail => self.detail_id.clone().map(Request::Show),
            Screen::Settings => None,
        };
        if let Some(request) = request {
            self.ask(request);
        }
    }

    /// Whether the window should refresh the Buzón now (see [`refresh_due`]); only the Buzón on screen is refreshed.
    pub fn window_refresh_due(&self, focused: bool, now: Instant) -> bool {
        self.screen == Screen::Inbox
            && refresh_due(
                (focused && !self.focused) || self.focus_pending,
                now.saturating_duration_since(self.last_refresh),
                Duration::from_secs(u64::from(self.vigia.minutes) * 60),
                self.view_loading(),
            )
    }

    /// Whether the focus differs from the one of the last look.
    pub fn focus_changed(&self, focused: bool) -> bool {
        self.focused != focused
    }

    /// The look of the window at `now`: refreshes the Buzón if it is due (same call as the manual refresh).
    pub fn window_tick(&mut self, focused: bool, now: Instant) {
        // The frequency may have been edited by hand or by another window.
        self.reread_vigia(now);
        if self.window_refresh_due(focused, now) {
            self.reload();
            self.last_refresh = now;
            self.focus_pending = false;
        } else if self.screen == Screen::Inbox {
            // Gained while a call was running: it is served when the call ends.
            self.focus_pending |= focused && !self.focused;
        }
        if !focused {
            self.focus_pending = false;
        }
        self.focused = focused;
    }

    /// Whether the window has something to do at `now`: a refresh, a change of focus or, every
    /// [`VIGIA_REREAD`], reading `vigia.json` again (a lower frequency edited by hand must not wait for the old
    /// one).
    pub fn window_wants_tick(&self, focused: bool, now: Instant) -> bool {
        self.window_refresh_due(focused, now)
            || self.focus_changed(focused)
            || (self.vigia_dir.is_some()
                && now.saturating_duration_since(self.last_vigia_read) >= VIGIA_REREAD)
    }

    /// Reads `vigia.json` again into the settings of the window.
    fn reread_vigia(&mut self, now: Instant) {
        self.last_vigia_read = now;
        if let Some(dir) = &self.vigia_dir {
            self.vigia = dir.load_settings();
        }
    }

    /// Whether the call of the view on screen is still running.
    pub fn view_loading(&self) -> bool {
        match self.screen {
            Screen::Prep => self.setup.is_loading() || self.repos.is_loading(),
            Screen::Repos => self.repos.is_loading(),
            Screen::Inbox => self.inbox.is_loading(),
            Screen::Messages => self.list.is_loading(),
            Screen::Detail => self.detail.is_loading(),
            Screen::Settings => false,
        }
    }

    /// The state of the new version (the notice and its button).
    pub fn update(&self) -> &UpdateState {
        &self.update
    }

    /// Reads what the Vigía found; the notice shows only for a version above the installed one (`update.json`
    /// can be stale after an update). A download or a finished install is not disturbed; a failure stays while
    /// the same version is still the one found.
    pub fn refresh_update(&mut self) {
        if matches!(
            self.update,
            UpdateState::Downloading(_) | UpdateState::Done(..)
        ) {
            return;
        }
        let found = self
            .vigia_dir
            .as_ref()
            .and_then(read_update)
            .and_then(|v| newest_after(&self.current, &[v]));
        self.update = match (
            found,
            std::mem::replace(&mut self.update, UpdateState::None),
        ) {
            (Some(v), UpdateState::Failed(f, text)) if v == f => UpdateState::Failed(f, text),
            (Some(v), _) => UpdateState::Available(v),
            (None, _) => UpdateState::None,
        };
    }

    /// The button «Actualizar»: downloads and installs the version offered (again after a failure).
    pub fn start_update(&mut self) {
        if let UpdateState::Available(v) | UpdateState::Failed(v, _) = self.update {
            self.ask(Request::Update(v));
        }
    }

    /// Swaps the installer and the installed version (tests: no network).
    pub fn set_updater(&mut self, installer: Arc<dyn Installer>, current: &str) {
        self.installer = installer;
        self.current = current.to_owned();
    }

    /// The settings of the Vigía.
    pub fn vigia(&self) -> Settings {
        self.vigia
    }

    /// Why the last change of Ajustes was not saved or not registered.
    pub fn vigia_error(&self) -> Option<&str> {
        self.vigia_error.as_deref()
    }

    /// Turns the Vigía on or off.
    pub fn set_vigia_enabled(&mut self, enabled: bool) {
        self.change_vigia(|settings| settings.enabled = enabled);
    }

    /// Sets the frequency, from 1 to 60 minutes (anything else is cut to them).
    pub fn set_vigia_minutes(&mut self, minutes: i64) {
        self.change_vigia(|settings| settings.minutes = clamp_minutes(minutes));
    }

    /// Saves `settings` in `vigia.json` and follows them at login; the Vigía running reads the file again.
    /// `change` applies over the file as it is now, not over the copy of the window: a hand edit or another window
    /// is not overwritten for the field that was not touched.
    fn change_vigia(&mut self, change: impl FnOnce(&mut Settings)) {
        self.vigia_error = None;
        let Some(dir) = &self.vigia_dir else {
            change(&mut self.vigia);
            return;
        };
        self.vigia = dir.load_settings();
        let mut settings = self.vigia;
        change(&mut settings);
        if let Err(error) = dir.save_settings(settings) {
            self.vigia_error = Some(strings::vigia_settings_failed(&error));
            return;
        }
        let was_enabled = self.vigia.enabled;
        self.vigia = settings;
        if settings.enabled == was_enabled {
            return;
        }
        if let Err(error) = (self.autostart)(settings.enabled) {
            self.vigia_error = Some(strings::vigia_register_failed(&error));
        }
        // Turning it on starts it now, so the person does not wait for the next login; a failure never blocks.
        if settings.enabled
            && let Err(error) = (self.launcher)()
        {
            dir.log(&strings::autostart_failed(&error));
        }
    }

    /// The theme chosen in Ajustes.
    pub fn theme(&self) -> ThemeChoice {
        self.theme
    }

    /// Fixes the theme and remembers it: it takes effect at once.
    pub fn set_theme(&mut self, theme: ThemeChoice) {
        self.theme = theme;
        self.remember();
    }

    /// Saves the Repo and the theme; why it could not is `save_error`.
    fn remember(&mut self) {
        self.save_error = self.state_file.as_ref().and_then(|file| {
            file.save(&AppState {
                repo: self.repo.clone(),
                theme: self.theme,
            })
            .err()
            .map(|error| format!("{}: {error}", file.path().display()))
        });
    }

    /// Fixes `repo` as the Repo que actúa, remembers it and shows its Buzón.
    pub fn choose_repo(&mut self, repo: &str) {
        self.repo = Some(repo.to_owned());
        self.remember();
        self.inbox_after_repos = false;
        if self.all_in_flight {
            // It brings every Repo: the one chosen now is shown when it arrives.
            self.inbox = Load::Loading;
        } else if self.inboxes.is_some() {
            self.show_stored_inbox();
        } else {
            self.inbox = Load::Idle;
        }
        self.go(Screen::Inbox);
    }

    /// Shows the Buzón of the Repo que actúa from the answer of `inbox --all`; a Repo that does not come in it
    /// (not in the data repo) is asked alone, once.
    fn show_stored_inbox(&mut self) {
        let (Some(repo), Some(all)) = (self.repo.clone(), &self.inboxes) else {
            return;
        };
        match all.inboxes.iter().find(|inbox| inbox.repo == repo) {
            Some(inbox) => {
                // A call for the Repo left behind does not overwrite it.
                self.seqs.inbox = 0;
                self.inbox = Load::Ready(inbox.clone());
            }
            None => self.ask(Request::Inbox(repo)),
        }
    }

    /// Opens the detail of the message `id`.
    pub fn open(&mut self, id: &str) {
        self.refusal = None;
        if self.screen != Screen::Detail {
            self.back = self.screen;
        }
        self.detail_id = Some(id.to_owned());
        self.detail = Load::Idle;
        self.confirming = None;
        if !self.acting() {
            self.action = Load::Idle;
        }
        self.go(Screen::Detail);
    }

    /// The view the detail goes back to: the one it was opened from.
    pub fn back(&self) -> Screen {
        self.back
    }

    /// Leaves the detail for the view it was opened from.
    pub fn close_detail(&mut self) {
        self.confirming = None;
        self.go(self.back);
    }

    /// Changes the filters of the list and reloads it.
    pub fn set_filters(&mut self, filters: ListFilters) {
        self.filters = filters;
        self.list = Load::Idle;
        self.go(Screen::Messages);
    }

    fn ask(&mut self, request: Request) {
        self.next_seq += 1;
        let seq = self.next_seq;
        match &request {
            Request::Repos => {
                self.seqs.repos = seq;
                self.repos = Load::Loading;
            }
            Request::Inboxes => {
                self.seqs.inbox = seq;
                self.inbox = Load::Loading;
                self.inboxes = None;
                self.all_in_flight = true;
            }
            Request::Inbox(_) => {
                self.seqs.inbox = seq;
                self.all_in_flight = false;
                self.inbox = Load::Loading;
            }
            Request::List(_) => {
                self.seqs.list = seq;
                self.list = Load::Loading;
            }
            Request::Show(_) => {
                self.seqs.detail = seq;
                self.detail = Load::Loading;
            }
            Request::Act { .. } => {
                self.seqs.action = seq;
                self.action = Load::Loading;
            }
            Request::Prepare => {
                self.seqs.setup = seq;
                self.setup = Load::Loading;
            }
            Request::Init { .. } => {
                self.seqs.init = seq;
                self.init = Load::Loading;
            }
            Request::Update(version) => {
                self.seqs.update = seq;
                self.update = UpdateState::Downloading(*version);
            }
        }
        self.jobs.push(Job {
            client: self.client.clone(),
            preparer: self.preparer.clone(),
            installer: self.installer.clone(),
            seq,
            request,
        });
    }

    /// Takes the answer of a call, unless a newer call of the same view was made since.
    pub fn apply(&mut self, outcome: Outcome) {
        fn into<T>(result: Result<T, CallError>) -> Load<T> {
            match result {
                Ok(value) => Load::Ready(value),
                Err(error) => Load::Failed(error),
            }
        }
        let seq = outcome.seq;
        match outcome.answer {
            Answer::Repos(result) if seq == self.seqs.repos => {
                self.repos = into(result);
                if std::mem::take(&mut self.inbox_after_repos) && self.repo.is_some() {
                    self.ask(Request::Inboxes);
                }
                // Decided only over a finished check: while «Volver a comprobar» runs, the report of the last
                // one may hold a ✗. `opening` stays until the app does open (after `init` or a recheck too).
                if self.opening && !self.setup.is_loading() && !self.needs_setup() {
                    self.opening = false;
                    self.open_start();
                }
            }
            Answer::Prepared(preparation) if seq == self.seqs.setup => {
                let Preparation { report, client } = *preparation;
                self.client = client;
                self.setup = Load::Ready(report);
                // The views loaded meanwhile came from the provisional client: asked again from the chosen one.
                self.forget_views();
                // Asked even while an older one runs: that one went to the client before this one.
                self.ask(Request::Repos);
            }
            Answer::Init(result) if seq == self.seqs.init => {
                let done = result.is_ok();
                self.init = into(*result);
                if done {
                    // What was loaded may come from another data repo.
                    self.forget_views();
                    self.ask(Request::Repos);
                }
            }
            Answer::Updated(result) if seq == self.seqs.update => {
                if let UpdateState::Downloading(v) = self.update {
                    self.update = match result {
                        Ok(done) => UpdateState::Done(v, done),
                        Err(text) => UpdateState::Failed(v, text),
                    };
                }
            }
            Answer::Inboxes(result) if seq == self.seqs.inbox => {
                self.all_in_flight = false;
                match result {
                    Ok(all) => {
                        self.inboxes = Some(all);
                        self.show_stored_inbox();
                    }
                    // A `gvsd` older than `--all` gives the Buzón of the Repo alone.
                    Err(error) => match self.repo.clone() {
                        Some(repo) if lacks_all(&error) => self.ask(Request::Inbox(repo)),
                        _ => self.inbox = Load::Failed(error),
                    },
                }
            }
            Answer::Inbox(result) if seq == self.seqs.inbox => self.inbox = into(result),
            Answer::List(result) if seq == self.seqs.list => self.list = into(result),
            Answer::Show(result) if seq == self.seqs.detail => self.detail = into(*result),
            Answer::Act(result) if seq == self.seqs.action => {
                if result.is_ok()
                    && let Some((id, action)) = &self.acted
                    && let Some(draft) = self.drafts.get_mut(id)
                {
                    match action {
                        Action::Reject(_) | Action::Agree(_) | Action::Object(_) => {
                            draft.reason.clear()
                        }
                        Action::Reply(_) => draft.reply.clear(),
                        _ => {}
                    }
                }
                self.action = into(*result);
                self.after_action();
            }
            _ => {}
        }
    }

    /// Leaves Preparación for where the app opened in H5: the Buzón of the remembered Repo, or the Repos.
    fn open_start(&mut self) {
        match self.remembered.clone() {
            Some(repo) => {
                self.repo = Some(repo);
                self.inbox = Load::Idle;
                self.inboxes = None;
                self.go(Screen::Inbox);
            }
            None => self.go(Screen::Repos),
        }
    }

    /// After an action, succeeded or not, what it may have changed is asked again: the view on screen now,
    /// the others when they are shown (gvsd takes a lock per call: no burst of calls). Answers to calls made
    /// before the action are dropped.
    fn after_action(&mut self) {
        self.forget_views();
    }

    /// Drops the Buzón, Mensajes and the Detail (and the answers still running for them), reloading the one on
    /// screen; the others load when shown.
    fn forget_views(&mut self) {
        self.seqs.inbox = 0;
        self.seqs.list = 0;
        self.seqs.detail = 0;
        self.inbox = Load::Idle;
        self.inboxes = None;
        self.all_in_flight = false;
        self.list = Load::Idle;
        self.detail = Load::Idle;
        if matches!(
            self.screen,
            Screen::Inbox | Screen::Messages | Screen::Detail
        ) {
            self.reload();
        }
    }
}

/// Whether `gvsd` does not know `inbox --all`: it is older than the app.
fn lacks_all(error: &CallError) -> bool {
    matches!(error, CallError::Cli(cli)
        if cli.code == "usage" && cli.message.contains("unrecognized arguments: --all"))
}

#[cfg(test)]
mod tests {
    use std::sync::Mutex;

    use gvsd_client::WriteAnswer;

    use super::*;

    /// Fails every call with `ExitCode { code: <n> }`, `n` counting the calls, so each answer is told apart.
    #[derive(Default)]
    struct Fake {
        calls: Mutex<i32>,
        /// What `inboxes` answers; without it, it fails like the other calls.
        all: Option<Result<Inboxes, CallError>>,
    }

    impl Fake {
        fn next<T>(&self) -> Result<T, CallError> {
            let mut calls = self.calls.lock().expect("calls");
            *calls += 1;
            Err(CallError::ExitCode {
                code: Some(*calls),
                stderr: String::new(),
            })
        }
    }

    impl Gvsd for Fake {
        fn repo_list(&self) -> Result<Repos, CallError> {
            self.next()
        }
        fn inbox(&self, _: &str) -> Result<Inbox, CallError> {
            self.next()
        }
        fn inboxes(&self) -> Result<gvsd_client::Inboxes, CallError> {
            self.all.clone().unwrap_or_else(|| self.next())
        }
        fn list(&self, _: &ListFilters) -> Result<MessageList, CallError> {
            self.next()
        }
        fn show(&self, _: &str) -> Result<Message, CallError> {
            self.next()
        }
        fn ack(&self, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn accept(&self, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn reject(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn close(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn withdraw(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn reply(&self, _: &str, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn agree(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn object(&self, _: &str, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            self.next()
        }
        fn init(&self, _: &str, _: bool) -> Result<gvsd_client::contract::Init, CallError> {
            self.next()
        }
    }

    fn model() -> Model {
        Model::load(Arc::new(Fake::default()), None)
    }

    fn code<T>(load: &Load<T>) -> Option<i32> {
        match load {
            Load::Failed(CallError::ExitCode { code, .. }) => *code,
            _ => None,
        }
    }

    #[test]
    fn the_refresh_is_due_on_focus_or_interval_but_not_while_loading() {
        let minute = Duration::from_secs(60);
        let none = Duration::ZERO;
        assert!(refresh_due(true, none, minute, false));
        assert!(refresh_due(false, minute, minute, false));
        assert!(!refresh_due(
            false,
            minute - Duration::from_secs(1),
            minute,
            false
        ));
        assert!(!refresh_due(true, minute, minute, true));
    }

    #[test]
    fn the_window_refreshes_the_inbox_on_focus_and_every_interval() {
        let mut model = model();
        model.screen = Screen::Inbox;
        model.repo = Some("acme/gart".into());
        model.inbox = Load::Idle;
        let _ = model.take_jobs();
        let start = Instant::now();
        model.last_refresh = start;
        model.window_tick(true, start + Duration::from_secs(1));
        assert!(!model.has_jobs(), "no change of focus, no interval yet");
        model.window_tick(false, start + Duration::from_secs(2));
        assert!(!model.has_jobs());
        model.window_tick(true, start + Duration::from_secs(3));
        let jobs = model.take_jobs();
        assert_eq!(jobs.len(), 1);
        assert_eq!(jobs[0].request, Request::Inboxes);
        // Still loading: neither the focus nor the interval asks again.
        model.window_tick(false, start + Duration::from_secs(4));
        model.window_tick(true, start + Duration::from_secs(5));
        model.window_tick(true, start + Duration::from_secs(3600));
        assert!(!model.has_jobs());
        // Answered, the default five minutes count from the last refresh, with the Vigía off or on.
        model.inbox = Load::Idle;
        model.focus_pending = false;
        model.vigia.enabled = false;
        model.window_tick(true, start + Duration::from_secs(3 + 299));
        assert!(!model.has_jobs());
        model.window_tick(true, start + Duration::from_secs(3 + 300));
        assert_eq!(model.take_jobs().len(), 1);
    }

    #[test]
    fn a_focus_gained_during_a_call_refreshes_when_it_ends() {
        let mut model = model();
        model.screen = Screen::Inbox;
        model.repo = Some("acme/gart".into());
        model.inbox = Load::Idle;
        model.reload();
        let _ = model.take_jobs();
        assert!(model.view_loading());
        let start = Instant::now();
        model.last_refresh = start;
        model.window_tick(false, start + Duration::from_secs(1));
        model.window_tick(true, start + Duration::from_secs(2));
        assert!(!model.has_jobs());
        model.inbox = Load::Idle;
        model.window_tick(true, start + Duration::from_secs(3));
        assert_eq!(model.take_jobs().len(), 1, "the focus was not lost");
        model.inbox = Load::Idle;
        model.window_tick(true, start + Duration::from_secs(4));
        assert!(!model.has_jobs(), "served once");
    }

    #[test]
    fn the_interval_counts_from_a_manual_refresh_and_from_entering_the_inbox() {
        let mut model = model();
        model.repo = Some("acme/gart".into());
        let old = Instant::now() - Duration::from_secs(3600);
        model.screen = Screen::Inbox;
        model.last_refresh = old;
        model.inbox = Load::Idle;
        model.reload();
        assert!(model.last_refresh > old, "manual refresh");
        model.screen = Screen::Messages;
        model.last_refresh = old;
        model.inbox = Load::Idle;
        model.go(Screen::Inbox);
        assert!(model.last_refresh > old, "back in the Buzón, reloaded");
        model.screen = Screen::Messages;
        model.last_refresh = old;
        model.inbox = Load::Ready(Inbox {
            kind: "gvsd.inbox/1".into(),
            repo: "acme/gart".into(),
            at: String::new(),
            items: Vec::new(),
            stale: false,
            synced: None,
            ack: None,
        });
        model.go(Screen::Inbox);
        assert_eq!(
            model.last_refresh, old,
            "loaded Buzón: nothing was reloaded"
        );
    }

    #[test]
    fn the_window_reads_vigia_json_again_before_saving_and_on_each_look() {
        let dir = std::env::temp_dir().join(format!("gvsd-app-reread-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let mut model = Model::load(
            Arc::new(Fake::default()),
            Some(StateFile::new(dir.join("state.json"))),
        );
        model.autostart = |_| Ok(());
        model.launcher = || Ok(());
        std::fs::create_dir_all(&dir).expect("folder");
        std::fs::write(
            dir.join("vigia.json"),
            "{\"enabled\": true, \"minutes\": 30}\n",
        )
        .expect("hand edit");
        model.set_vigia_enabled(false);
        let text = std::fs::read_to_string(dir.join("vigia.json")).expect("saved");
        assert_eq!(text, "{\"enabled\": false, \"minutes\": 30}\n");
        std::fs::write(
            dir.join("vigia.json"),
            "{\"enabled\": false, \"minutes\": 12}\n",
        )
        .expect("hand edit");
        model.window_tick(false, Instant::now());
        assert_eq!(model.vigia().minutes, 12);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_reload_waits_for_the_call_running() {
        let mut model = model();
        assert_eq!(model.take_jobs().len(), 1);
        model.reload();
        model.reload();
        assert!(!model.has_jobs(), "no second repo list while one runs");
    }

    #[test]
    fn the_theme_is_chosen_remembered_and_kept_with_the_repo() {
        let dir = std::env::temp_dir().join(format!("gvsd-app-theme-{}", std::process::id()));
        let file = StateFile::new(dir.join("state.json"));
        let mut model = Model::load(Arc::new(Fake::default()), Some(file.clone()));
        assert_eq!(model.theme(), ThemeChoice::System);
        for choice in ThemeChoice::ALL.into_iter().rev() {
            model.set_theme(choice);
            assert_eq!(model.theme(), choice);
            assert_eq!(file.load().theme, choice);
        }
        model.set_theme(ThemeChoice::Light);
        model.choose_repo("acme/gart");
        let reopened = Model::load(Arc::new(Fake::default()), Some(file.clone()));
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(reopened.theme(), ThemeChoice::Light);
        assert_eq!(reopened.repo(), Some("acme/gart"));
    }

    #[test]
    fn the_remembered_inbox_waits_for_repo_list() {
        let dir = std::env::temp_dir().join(format!("gvsd-app-model-{}", std::process::id()));
        let file = StateFile::new(dir.join("state.json"));
        file.save(&AppState {
            repo: Some("acme/gart".into()),
            ..AppState::default()
        })
        .expect("save");
        let mut model = Model::load(Arc::new(Fake::default()), Some(file));
        let _ = std::fs::remove_dir_all(&dir);
        let jobs = model.take_jobs();
        assert_eq!(jobs.len(), 1);
        assert_eq!(jobs[0].request, Request::Repos);
        assert!(model.inbox().is_loading());
        model.reload();
        assert!(!model.has_jobs());
        let repos = jobs.into_iter().next().expect("repos").run();
        model.apply(repos);
        let jobs = model.take_jobs();
        assert_eq!(jobs.len(), 1);
        assert_eq!(jobs[0].request, Request::Inboxes);
    }

    #[test]
    fn an_old_answer_never_overwrites_a_newer_one() {
        let mut model = model();
        let first = model.take_jobs().pop().expect("first");
        model.repos = Load::Idle;
        model.reload();
        let second = model.take_jobs().pop().expect("second");
        let (old, new) = (first.run(), second.run());
        model.apply(new);
        model.apply(old);
        assert_eq!(code(model.repos()), Some(2));
    }

    /// A model with the two Buzones of the fixture (`acme/gart` and `acme/galivelop-grun`) and nothing asked.
    fn with_all(all: Result<Inboxes, CallError>) -> Model {
        let fake = Fake {
            all: Some(all),
            ..Fake::default()
        };
        let mut model = Model::load(Arc::new(fake), None);
        model.take_jobs();
        model
    }

    fn all() -> Inboxes {
        serde_json::from_str(include_str!(
            "../../gvsd-client/tests/fixtures/inboxes.json"
        ))
        .expect("the fixture reads")
    }

    /// Runs the only call pending, expected to be `request`.
    fn run_only(model: &mut Model, request: Request) {
        let mut jobs = model.take_jobs();
        assert_eq!(jobs.len(), 1);
        let job = jobs.remove(0);
        assert_eq!(job.request, request);
        model.apply(job.run());
    }

    fn shown(model: &Model) -> Option<&str> {
        model.inbox().ready().map(|inbox| inbox.repo.as_str())
    }

    #[test]
    fn another_repo_shows_from_the_answer_of_all_without_a_call() {
        let mut model = with_all(Ok(all()));
        model.choose_repo("acme/gart");
        run_only(&mut model, Request::Inboxes);
        assert_eq!(shown(&model), Some("acme/gart"));
        model.choose_repo("acme/galivelop-grun");
        assert!(!model.has_jobs());
        assert_eq!(shown(&model), Some("acme/galivelop-grun"));
        model.reload();
        run_only(&mut model, Request::Inboxes);
    }

    #[test]
    fn an_action_or_a_new_gvsd_forgets_the_stored_buzones() {
        let mut model = with_all(Ok(all()));
        model.choose_repo("acme/gart");
        run_only(&mut model, Request::Inboxes);
        model.go(Screen::Messages);
        model.take_jobs();
        model.forget_views();
        model.take_jobs();
        model.choose_repo("acme/galivelop-grun");
        assert!(model.inbox().is_loading(), "nothing from before is shown");
        let old = model.take_jobs().remove(0);
        assert_eq!(old.request, Request::Inboxes);
        let old = old.run();
        model.forget_views();
        let new = model.take_jobs().remove(0);
        model.apply(old);
        assert!(model.inbox().is_loading(), "the old answer is dropped");
        model.apply(new.run());
        assert_eq!(shown(&model), Some("acme/galivelop-grun"));
    }

    #[test]
    fn another_repo_during_the_call_waits_for_it() {
        let mut model = with_all(Ok(all()));
        model.choose_repo("acme/gart");
        let job = model.take_jobs().remove(0);
        model.choose_repo("acme/galivelop-grun");
        assert!(!model.has_jobs(), "no second call");
        assert!(model.inbox().is_loading());
        model.apply(job.run());
        assert_eq!(shown(&model), Some("acme/galivelop-grun"));
    }

    #[test]
    fn a_right_init_forgets_the_stored_buzones() {
        let mut model = with_all(Ok(all()));
        model.choose_repo("acme/gart");
        run_only(&mut model, Request::Inboxes);
        model.set_init_remote("acme/data".into());
        model.run_init();
        let job = model.take_jobs().remove(0);
        assert!(matches!(job.request, Request::Init { .. }));
        let init = serde_json::from_str(include_str!("../../gvsd-client/tests/fixtures/init.json"))
            .expect("the fixture reads");
        model.apply(Outcome {
            seq: job.seq,
            answer: Answer::Init(Box::new(Ok(init))),
        });
        model.take_jobs();
        model.choose_repo("acme/galivelop-grun");
        assert!(model.inbox().is_loading(), "nothing from before is shown");
    }

    #[test]
    fn a_late_answer_of_a_repo_asked_alone_never_covers_the_stored_one() {
        let mut model = with_all(Ok(all()));
        model.choose_repo("acme/other");
        run_only(&mut model, Request::Inboxes);
        let late = model.take_jobs().remove(0);
        assert_eq!(late.request, Request::Inbox("acme/other".into()));
        model.choose_repo("acme/gart");
        model.apply(late.run());
        assert_eq!(shown(&model), Some("acme/gart"));
    }

    #[test]
    fn a_repo_out_of_the_data_repo_is_asked_alone_once() {
        let mut model = with_all(Ok(all()));
        model.choose_repo("acme/other");
        run_only(&mut model, Request::Inboxes);
        run_only(&mut model, Request::Inbox("acme/other".into()));
        assert_eq!(code(model.inbox()), Some(1));
        assert!(!model.has_jobs(), "once");
        model.choose_repo("acme/gart");
        assert!(!model.has_jobs());
        assert_eq!(shown(&model), Some("acme/gart"));
    }

    fn refused(code: &str, message: &str) -> CallError {
        CallError::Cli(
            serde_json::from_value(serde_json::json!({"code": code, "message": message}))
                .expect("an error"),
        )
    }

    #[test]
    fn a_gvsd_without_all_is_asked_for_the_repo_and_other_errors_show() {
        let old = "unrecognized arguments: --all (usage: gvsd)";
        let mut model = with_all(Err(refused("usage", old)));
        model.choose_repo("acme/a");
        run_only(&mut model, Request::Inboxes);
        let a = model.take_jobs().remove(0);
        assert_eq!(a.request, Request::Inbox("acme/a".into()));
        // The Buzón of an older Repo is dropped.
        model.choose_repo("acme/b");
        run_only(&mut model, Request::Inboxes);
        let b = model.take_jobs().remove(0);
        assert_eq!(b.request, Request::Inbox("acme/b".into()));
        let (older, newer) = (a.run(), b.run());
        model.apply(newer);
        model.apply(older);
        assert_eq!(code(model.inbox()), Some(2));
        assert!(!model.has_jobs());

        for error in [refused("usage", "another"), refused("data_repo", old)] {
            let mut model = with_all(Err(error.clone()));
            model.choose_repo("acme/a");
            run_only(&mut model, Request::Inboxes);
            assert!(!model.has_jobs());
            assert!(matches!(model.inbox(), Load::Failed(shown) if *shown == error));
        }
    }

    #[test]
    fn a_lower_frequency_edited_by_hand_does_not_wait_for_the_old_one() {
        let dir = std::env::temp_dir().join(format!("gvsd-app-lower-{}", std::process::id()));
        std::fs::create_dir_all(&dir).expect("folder");
        let mut model = Model::load(
            Arc::new(Fake::default()),
            Some(StateFile::new(dir.join("state.json"))),
        );
        model.take_jobs();
        model.repo = Some("acme/gart".into());
        model.screen = Screen::Inbox;
        model.inbox = Load::Idle;
        let start = Instant::now();
        model.last_refresh = start;
        model.window_tick(true, start);
        std::fs::write(
            dir.join("vigia.json"),
            "{\"enabled\": true, \"minutes\": 1}\n",
        )
        .expect("hand edit");
        // The looks of the window, one a second, with nothing else happening.
        for second in 1..=61 {
            let now = start + Duration::from_secs(second);
            if model.window_wants_tick(true, now) {
                model.window_tick(true, now);
            }
        }
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(model.take_jobs().len(), 1, "after a minute, not five");
    }

    fn message(channel: Channel, status: Status) -> Message {
        Message {
            kind: "gvsd.message/1".into(),
            id: "01".into(),
            short: "P-000001".into(),
            channel,
            request_type: None,
            status,
            from: "acme/origin".into(),
            to: Some("acme/dest".into()),
            title: "t".into(),
            body: None,
            version: None,
            created: String::new(),
            updated: String::new(),
            wait: None,
            delivery: None,
            replies: Vec::new(),
            pieces: Vec::new(),
            files: Vec::new(),
            returns: Vec::new(),
            contract: None,
            draft: None,
            published: None,
            closed: None,
            consumers: Vec::new(),
            paths: Vec::new(),
            commit: None,
            deadline: None,
            repos: Vec::new(),
            reason: None,
            applied_version: None,
            events: Vec::new(),
            stale: false,
            synced: None,
        }
    }

    #[test]
    fn the_actions_follow_status_and_role() {
        use ActionKind::*;
        let request = |status| message(Channel::Request, status);
        let notice = |status| message(Channel::Notice, status);
        let proposal = |status| message(Channel::Proposal, status);
        let cases = [
            (request(Status::Open), "acme/dest", vec![Ack, Reply]),
            (request(Status::Waiting), "acme/dest", vec![Reply]),
            (
                request(Status::Seen),
                "acme/dest",
                vec![Accept, Reject, Reply],
            ),
            (request(Status::Accepted), "acme/dest", vec![Reply]),
            (request(Status::Open), "acme/origin", vec![Withdraw, Reply]),
            (
                request(Status::Delivered),
                "acme/origin",
                vec![Close, Withdraw, Reply],
            ),
            (request(Status::Closed), "acme/origin", vec![]),
            (request(Status::Rejected), "acme/dest", vec![]),
            (request(Status::Open), "acme/other", vec![]),
            (request(Status::Other("new".into())), "acme/dest", vec![]),
            (proposal(Status::Open), "acme/dest", vec![Ack, Reply]),
            (proposal(Status::Seen), "acme/dest", vec![Accept, Reply]),
            (proposal(Status::Deferred), "acme/dest", vec![Accept, Reply]),
            (proposal(Status::Accepted), "acme/dest", vec![Reply]),
            (proposal(Status::Open), "acme/origin", vec![Withdraw, Reply]),
            (
                proposal(Status::Deferred),
                "acme/origin",
                vec![Withdraw, Reply],
            ),
            (proposal(Status::Applied), "acme/origin", vec![]),
            (proposal(Status::Rejected), "acme/origin", vec![]),
            (proposal(Status::Withdrawn), "acme/dest", vec![]),
            (notice(Status::Open), "acme/dest", vec![Ack]),
            (notice(Status::Open), "acme/origin", vec![Withdraw]),
            (notice(Status::Seen), "acme/dest", vec![]),
            (
                message(Channel::Announcement, Status::Published),
                "acme/origin",
                vec![],
            ),
        ];
        for (message, repo, wanted) in cases {
            assert_eq!(
                available(&message, repo, None),
                wanted,
                "{:?} by {repo}",
                message.status
            );
        }
    }

    /// A model on the detail of an open Petición, by its Destino, with no call pending.
    fn on_detail() -> Model {
        let mut model = model();
        model.take_jobs();
        model.repo = Some("acme/dest".into());
        model.screen = Screen::Messages;
        model.open("01");
        model.take_jobs();
        model.detail = Load::Ready(message(Channel::Request, Status::Open));
        model
    }

    fn empty_list() -> MessageList {
        MessageList {
            kind: "gvsd.list/1".into(),
            at: String::new(),
            stale: false,
            synced: None,
            items: Vec::new(),
        }
    }

    #[test]
    fn a_change_offers_agree_and_object_only_to_decide() {
        use ActionKind::*;
        let change = message(Channel::Change, Status::Open);
        assert_eq!(
            available(&change, "acme/dest", Some(&PendingAction::Decide)),
            vec![Agree, Object]
        );
        assert_eq!(
            available(&change, "acme/dest", Some(&PendingAction::Ack)),
            vec![Ack],
            "the Acuse comes first, as in the other Canales"
        );
        for pending in [
            PendingAction::Deliver,
            PendingAction::Close,
            PendingAction::Adapt,
            PendingAction::Answer,
            PendingAction::Publish,
        ] {
            assert_eq!(available(&change, "acme/dest", Some(&pending)), vec![]);
        }
        assert_eq!(available(&change, "acme/dest", None), vec![]);
    }

    #[test]
    fn an_unknown_pending_action_offers_nothing_and_does_not_break_the_inbox() {
        let unknown: PendingAction = serde_json::from_value(serde_json::json!("brand-new"))
            .expect("an unknown action reads");
        let change = message(Channel::Change, Status::Open);
        assert_eq!(available(&change, "acme/dest", Some(&unknown)), vec![]);
    }

    /// A model on the detail of a change of contract the Buzón says to `decide`, with no call pending.
    fn on_decide() -> Model {
        let mut model = on_detail();
        model.detail = Load::Ready(message(Channel::Change, Status::Open));
        model.inbox = Load::Ready(Inbox {
            kind: "gvsd.inbox/1".into(),
            repo: "acme/dest".into(),
            at: String::new(),
            items: vec![
                serde_json::from_value(serde_json::json!({
                    "id": "01", "short": "C-000001", "channel": "change", "status": "open",
                    "role": "destination", "action": "decide", "from": "acme/origin",
                    "to": "acme/dest", "title": "t", "created": "", "updated": "", "replies": 0
                }))
                .expect("an item reads"),
            ],
            stale: false,
            synced: None,
            ack: None,
        });
        model
    }

    #[test]
    fn the_detail_of_a_change_to_decide_offers_agree_and_object() {
        let mut model = on_decide();
        assert_eq!(model.actions(), vec![ActionKind::Agree, ActionKind::Object]);
        model.inbox = Load::Idle;
        assert_eq!(model.actions(), vec![], "not in the Buzón, no decision");
    }

    #[test]
    fn an_objection_without_reason_is_not_sent_and_says_why() {
        for blank in ["", "   ", "\n\t"] {
            let mut model = on_decide();
            model.act(Action::Object(blank.into()));
            assert!(model.take_jobs().is_empty(), "no call for {blank:?}");
            assert!(!model.acting());
            assert_eq!(model.refusal(), Some(Refusal::EmptyReason));
        }
        let mut model = on_decide();
        model.act(Action::Object("Reads pid".into()));
        assert_eq!(model.take_jobs().len(), 1);
        assert_eq!(model.refusal(), None, "a sent action leaves no refusal");
    }

    #[test]
    fn a_failed_agree_or_object_keeps_what_the_person_wrote() {
        for action in [
            Action::Object("Reads pid".into()),
            Action::Agree(Some("Reads pid".into())),
        ] {
            let mut model = on_decide();
            model.set_draft("01", DraftField::Reason, "Reads pid".into());
            model.act(action);
            let outcome = model.take_jobs().remove(0).run();
            model.apply(outcome);
            assert!(matches!(model.action(), Some(Load::Failed(_))));
            assert_eq!(model.draft("01").reason, "Reads pid");
        }
    }

    /// A `gvsd` that accepts `agree` and `object` and nothing else.
    struct Accepting;

    impl Accepting {
        fn written() -> Result<WriteAnswer, CallError> {
            Ok(serde_json::from_str(include_str!(
                "../../gvsd-client/tests/fixtures/write-ack.json"
            ))
            .expect("the fixture reads"))
        }
    }

    impl Gvsd for Accepting {
        fn repo_list(&self) -> Result<Repos, CallError> {
            unimplemented!()
        }
        fn inbox(&self, _: &str) -> Result<Inbox, CallError> {
            Fake::default().next()
        }
        fn inboxes(&self) -> Result<gvsd_client::Inboxes, CallError> {
            Fake::default().next()
        }
        fn list(&self, _: &ListFilters) -> Result<MessageList, CallError> {
            Fake::default().next()
        }
        fn show(&self, _: &str) -> Result<Message, CallError> {
            Fake::default().next()
        }
        fn ack(&self, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            unimplemented!()
        }
        fn accept(&self, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            unimplemented!()
        }
        fn reject(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            unimplemented!()
        }
        fn close(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            unimplemented!()
        }
        fn withdraw(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            unimplemented!()
        }
        fn reply(&self, _: &str, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            unimplemented!()
        }
        fn agree(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            Self::written()
        }
        fn object(&self, _: &str, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            Self::written()
        }
        fn init(&self, _: &str, _: bool) -> Result<Init, CallError> {
            unimplemented!()
        }
    }

    /// An open breaking change whose Consumer `acme/dest` has `response`.
    fn change_answered(response: &str) -> Message {
        let mut change = message(Channel::Change, Status::Open);
        change.contract = Some(
            serde_json::from_value(serde_json::json!(
                {"current": "a/1", "next": "a/2", "breaking": true}
            ))
            .expect("a contract"),
        );
        change.consumers = vec![
            serde_json::from_value(serde_json::json!({"repo": "acme/dest", "response": response}))
                .expect("a consumer"),
        ];
        change
    }

    #[test]
    fn until_it_is_published_a_consumer_can_change_its_answer() {
        use ActionKind::*;
        for (response, wanted) in [
            ("pending", vec![Ack]),
            ("seen", vec![Agree, Object]),
            ("agreed", vec![Object]),
            ("objected", vec![Agree]),
        ] {
            assert_eq!(
                available(&change_answered(response), "acme/dest", None),
                wanted,
                "{response}, out of the Buzón"
            );
        }
        let mut published = change_answered("agreed");
        published.status = Status::Published;
        assert_eq!(available(&published, "acme/dest", None), vec![]);
        assert_eq!(
            available(&change_answered("agreed"), "acme/other", None),
            vec![]
        );
    }

    #[test]
    fn a_successful_agree_or_object_clears_the_draft() {
        for action in [Action::Object("Reads pid".into()), Action::Agree(None)] {
            let mut model = on_decide();
            model.client = Arc::new(Accepting);
            model.set_draft("01", DraftField::Reason, "Reads pid".into());
            model.act(action);
            let outcome = model.take_jobs().remove(0).run();
            model.apply(outcome);
            assert!(matches!(model.action(), Some(Load::Ready(_))));
            assert_eq!(model.draft("01").reason, "");
        }
    }

    #[test]
    fn typing_the_motivo_clears_the_refusal() {
        let mut model = on_decide();
        model.act(Action::Object(" ".into()));
        assert_eq!(model.refusal(), Some(Refusal::EmptyReason));
        model.set_draft("01", DraftField::Reason, "R".into());
        assert_eq!(model.refusal(), None);
    }

    #[test]
    fn an_action_runs_alone_and_reloads_after_its_answer() {
        let mut model = on_detail();
        model.list = Load::Ready(empty_list());
        assert_eq!(model.actions(), vec![ActionKind::Ack, ActionKind::Reply]);
        model.act(Action::Ack);
        model.act(Action::Reply("again".into()));
        let jobs = model.take_jobs();
        assert_eq!(jobs.len(), 1, "no second action while one runs");
        assert_eq!(
            jobs[0].request,
            Request::Act {
                repo: "acme/dest".into(),
                id: "01".into(),
                action: Action::Ack,
            }
        );
        assert!(model.acting());
        let outcome = jobs.into_iter().next().expect("ack").run();
        model.apply(outcome);
        assert!(!model.acting());
        assert!(matches!(model.action(), Some(Load::Failed(_))));
        let jobs = model.take_jobs();
        assert_eq!(jobs.len(), 1);
        assert_eq!(jobs[0].request, Request::Show("01".into()));
        model.close_detail();
        assert!(
            model
                .take_jobs()
                .iter()
                .any(|job| matches!(job.request, Request::List(_)))
        );
    }

    #[test]
    fn a_read_asked_before_an_action_is_dropped_after_it() {
        let mut model = on_detail();
        model.go(Screen::Inbox);
        let old = model.take_jobs().pop().expect("inbox").run();
        model.go(Screen::Detail);
        model.act(Action::Accept);
        let act = model.take_jobs().pop().expect("act").run();
        model.apply(act);
        model.apply(old);
        assert!(
            !matches!(model.inbox(), Load::Failed(_)),
            "the old Buzón is dropped"
        );
    }

    #[test]
    fn the_answer_of_an_action_shows_only_on_its_message() {
        let mut model = on_detail();
        model.act(Action::Ack);
        let act = model.take_jobs().pop().expect("act");
        assert!(model.acting_here());
        model.open("02");
        model.take_jobs();
        assert!(model.acting() && !model.acting_here());
        model.apply(act.run());
        assert!(
            model.action().is_none(),
            "the answer for 01 is not shown on 02"
        );
        model.open("01");
        assert!(matches!(model.action(), Some(Load::Idle)));
    }

    #[test]
    fn a_confirmation_waits_and_anything_else_cancels_it() {
        let mut model = on_detail();
        let now = Instant::now();
        model.confirm(ActionKind::Close, now);
        assert_eq!(model.confirming(), Some(ActionKind::Close));
        assert!(
            model.take_jobs().is_empty(),
            "the first click launches nothing"
        );
        model.confirm(ActionKind::Withdraw, now);
        assert_eq!(model.confirming(), Some(ActionKind::Withdraw));
        model.reload();
        assert_eq!(model.confirming(), None);
        model.take_jobs();
        model.confirm(ActionKind::Reject, now);
        model.open("02");
        assert_eq!(model.confirming(), None);
        model.take_jobs();
        model.detail = Load::Ready(message(Channel::Request, Status::Open));
        model.confirm(ActionKind::Close, now);
        model.close_detail();
        assert_eq!(model.confirming(), None, "leaving the detail cancels it");
        model.take_jobs();
        model.confirm(ActionKind::Close, now);
        model.act(Action::Ack);
        assert_eq!(model.confirming(), None);
        model.confirm(ActionKind::Close, now);
        assert_eq!(
            model.confirming(),
            None,
            "no confirmation while an action runs"
        );
    }

    #[test]
    fn a_second_click_too_soon_is_ignored() {
        let mut model = on_detail();
        let first = Instant::now();
        model.confirm(ActionKind::Close, first);
        model.confirmed(ActionKind::Close, Action::Close, first);
        model.confirmed(
            ActionKind::Close,
            Action::Close,
            first + CONFIRM_DELAY - Duration::from_millis(1),
        );
        assert!(
            model.take_jobs().is_empty(),
            "a double tap launches nothing"
        );
        assert_eq!(model.confirming(), Some(ActionKind::Close), "still pending");
        model.confirmed(
            ActionKind::Withdraw,
            Action::Withdraw,
            first + CONFIRM_DELAY,
        );
        assert!(model.take_jobs().is_empty(), "only the pending action goes");
        model.confirmed(ActionKind::Close, Action::Close, first + CONFIRM_DELAY);
        let jobs = model.take_jobs();
        assert_eq!(jobs.len(), 1);
        assert_eq!(
            jobs[0].request,
            Request::Act {
                repo: "acme/dest".into(),
                id: "01".into(),
                action: Action::Close,
            }
        );
        assert_eq!(model.confirming(), None);
    }

    /// A preparation with `missing` (a ✗) or all ✓, over a [`Fake`] client.
    struct Prep {
        missing: bool,
    }

    impl crate::setup::Prepare for Prep {
        fn prepare(&self) -> Preparation {
            let mark = if self.missing {
                crate::setup::Mark::Fail
            } else {
                crate::setup::Mark::Ok
            };
            Preparation {
                report: Report {
                    rows: vec![crate::setup::Row {
                        name: "git",
                        mark,
                        text: String::new(),
                        how: None,
                    }],
                    appimage: false,
                },
                client: Arc::new(Answers),
            }
        }
        fn add_to_menu(&self) -> Result<std::path::PathBuf, String> {
            Err(String::new())
        }
    }

    /// Answers `repo list` with no Repos and `init` with a fixed answer.
    struct Answers;

    impl Gvsd for Answers {
        fn repo_list(&self) -> Result<Repos, CallError> {
            Result::Ok(
                serde_json::from_str(r#"{"kind": "gvsd.repos/1", "stale": false, "repos": []}"#)
                    .expect("repos"),
            )
        }
        fn inbox(&self, _: &str) -> Result<Inbox, CallError> {
            Fake::default().next()
        }
        fn inboxes(&self) -> Result<gvsd_client::Inboxes, CallError> {
            Fake::default().next()
        }
        fn list(&self, _: &ListFilters) -> Result<MessageList, CallError> {
            Fake::default().next()
        }
        fn show(&self, _: &str) -> Result<Message, CallError> {
            Fake::default().next()
        }
        fn ack(&self, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn accept(&self, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn reject(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn close(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn withdraw(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn reply(&self, _: &str, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn agree(&self, _: &str, _: &str, _: Option<&str>) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn object(&self, _: &str, _: &str, _: &str) -> Result<WriteAnswer, CallError> {
            Fake::default().next()
        }
        fn init(&self, _: &str, _: bool) -> Result<Init, CallError> {
            Fake::default().next()
        }
    }

    /// Runs the jobs queued until none is left.
    fn settle(model: &mut Model) {
        while model.has_jobs() {
            for job in model.take_jobs() {
                let outcome = job.run();
                model.apply(outcome);
            }
        }
    }

    #[test]
    fn it_opens_in_preparacion_while_something_necessary_is_missing() {
        let mut model = Model::load_prepared(
            Arc::new(Fake::default()),
            None,
            Arc::new(Prep { missing: true }),
        );
        assert_eq!(model.screen(), Screen::Prep);
        settle(&mut model);
        assert!(model.needs_setup());
        assert_eq!(model.screen(), Screen::Prep);

        let mut model = Model::load_prepared(
            Arc::new(Fake::default()),
            None,
            Arc::new(Prep { missing: false }),
        );
        settle(&mut model);
        assert!(
            !model.needs_setup(),
            "the client of the preparation answers repo list"
        );
        assert_eq!(model.screen(), Screen::Repos);
    }

    /// Missing something on the first preparation only: fixed before «Volver a comprobar».
    #[derive(Default)]
    struct FixedLater {
        calls: Mutex<u32>,
    }

    impl crate::setup::Prepare for FixedLater {
        fn prepare(&self) -> Preparation {
            let mut calls = self.calls.lock().expect("calls");
            *calls += 1;
            Prep {
                missing: *calls == 1,
            }
            .prepare()
        }
        fn add_to_menu(&self) -> Result<std::path::PathBuf, String> {
            Err(String::new())
        }
    }

    #[test]
    fn a_program_that_does_not_start_is_told_apart() {
        let mut model = Model::load(Arc::new(Fake::default()), None);
        settle(&mut model);
        assert!(
            !model.program_missing(),
            "another failure: the form of init"
        );
        model.repos = Load::Failed(CallError::NotStarted {
            program: "gvsd".into(),
            error: "not found".into(),
        });
        assert!(model.program_missing());
    }

    /// All ✓, over a client failing `repo list` (no Repo de datos).
    struct NoData;

    impl crate::setup::Prepare for NoData {
        fn prepare(&self) -> Preparation {
            Preparation {
                client: Arc::new(Fake::default()),
                ..Prep { missing: false }.prepare()
            }
        }
        fn add_to_menu(&self) -> Result<std::path::PathBuf, String> {
            Err(String::new())
        }
    }

    #[test]
    fn a_recheck_running_does_not_open_over_a_cross() {
        let mut model = Model::load_prepared(
            Arc::new(Fake::default()),
            None,
            Arc::new(Prep { missing: true }),
        );
        for job in model.take_jobs() {
            model.apply(job.run());
        }
        let repos = model.take_jobs();
        assert_eq!(repos.len(), 1);
        model.recheck();
        assert!(model.setup().is_loading());
        for job in repos {
            model.apply(job.run());
        }
        assert_eq!(
            model.screen(),
            Screen::Prep,
            "repo list answering during a recheck does not open"
        );
        settle(&mut model);
        assert_eq!(model.screen(), Screen::Prep);
    }

    #[test]
    fn fixed_from_preparacion_the_app_opens() {
        let mut model = Model::load_prepared(
            Arc::new(Fake::default()),
            None,
            Arc::new(FixedLater::default()),
        );
        settle(&mut model);
        assert_eq!(model.screen(), Screen::Prep);
        model.recheck();
        settle(&mut model);
        assert_eq!(
            model.screen(),
            Screen::Repos,
            "opens once nothing is missing"
        );
    }

    #[test]
    fn the_chosen_gvsd_reloads_the_view_on_screen() {
        let mut model = Model::load_prepared(
            Arc::new(Fake::default()),
            None,
            Arc::new(Prep { missing: false }),
        );
        model.go(Screen::Messages);
        let mut jobs = model.take_jobs();
        // The provisional answer of Mensajes first, then the preparation.
        jobs.reverse();
        assert!(matches!(jobs[0].request, Request::List(_)));
        for job in jobs {
            model.apply(job.run());
        }
        let requests: Vec<Request> = model
            .take_jobs()
            .into_iter()
            .map(|job| job.request)
            .collect();
        assert!(
            requests
                .iter()
                .any(|request| matches!(request, Request::List(_))),
            "Mensajes asked again from the chosen gvsd: {requests:?}"
        );
        assert!(model.list.is_loading());
    }

    #[test]
    fn a_failing_repo_list_keeps_preparacion_and_the_form_runs_init() {
        let mut model = Model::load_prepared(Arc::new(Fake::default()), None, Arc::new(NoData));
        settle(&mut model);
        assert!(model.needs_setup());
        assert_eq!(model.screen(), Screen::Prep);
        model.run_init();
        assert!(!model.has_jobs(), "no init without a remote");
        model.set_init_remote(" acme/data ".into());
        model.toggle_init_create();
        model.run_init();
        let jobs = model.take_jobs();
        assert_eq!(
            jobs.iter()
                .map(|job| job.request.clone())
                .collect::<Vec<_>>(),
            [Request::Init {
                data: "acme/data".into(),
                create: true
            }]
        );
    }

    #[test]
    fn ajustes_save_the_vigia_and_follow_it_at_login() {
        use std::sync::atomic::{AtomicI32, Ordering};
        static LAST: AtomicI32 = AtomicI32::new(-1);
        fn record(enabled: bool) -> Result<(), String> {
            LAST.store(i32::from(enabled), Ordering::SeqCst);
            Ok(())
        }
        let dir = std::env::temp_dir().join(format!("gvsd-app-ajustes-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let mut model = Model::load(
            Arc::new(Fake::default()),
            Some(StateFile::new(dir.join("state.json"))),
        );
        static LAUNCHES: AtomicI32 = AtomicI32::new(0);
        fn launch() -> Result<(), String> {
            LAUNCHES.fetch_add(1, Ordering::SeqCst);
            Ok(())
        }
        model.autostart = record;
        model.launcher = launch;
        // Already on by default: moving the frequency neither syncs nor launches.
        model.set_vigia_minutes(500);
        assert_eq!(model.vigia().minutes, 60);
        assert_eq!(LAST.load(Ordering::SeqCst), -1);
        assert_eq!(LAUNCHES.load(Ordering::SeqCst), 0);
        model.set_vigia_enabled(false);
        assert_eq!(LAST.load(Ordering::SeqCst), 0);
        assert_eq!(LAUNCHES.load(Ordering::SeqCst), 0);
        model.set_vigia_enabled(true);
        assert_eq!(LAST.load(Ordering::SeqCst), 1);
        assert_eq!(LAUNCHES.load(Ordering::SeqCst), 1);
        model.set_vigia_minutes(7);
        assert_eq!(LAUNCHES.load(Ordering::SeqCst), 1);
        model.set_vigia_enabled(false);
        model.set_vigia_minutes(-4);
        assert_eq!(model.vigia().minutes, 1);
        let text = std::fs::read_to_string(dir.join("vigia.json")).expect("saved");
        assert_eq!(text, "{\"enabled\": false, \"minutes\": 1}\n");
        assert!(model.vigia_error().is_none());
        let _ = std::fs::remove_dir_all(&dir);
    }

    struct FakeInstaller(Result<Installed, String>);

    impl Installer for FakeInstaller {
        fn install(&self, _: Version) -> Result<Installed, String> {
            self.0.clone()
        }
    }

    fn with_update(
        name: &str,
        newest: &str,
        current: &str,
        result: Result<Installed, String>,
    ) -> Model {
        let dir = std::env::temp_dir().join(format!("gvsd-upd-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(
            dir.join("update.json"),
            format!("{{\"checked\": null, \"newest\": \"{newest}\", \"notified\": null}}"),
        )
        .unwrap();
        let mut model = Model::load(
            Arc::new(Fake::default()),
            Some(StateFile::new(dir.join("state.json"))),
        );
        model.set_updater(Arc::new(FakeInstaller(result)), current);
        model.refresh_update();
        model
    }

    fn run_update_jobs(model: &mut Model) {
        for job in model.take_jobs() {
            if matches!(job.request, Request::Update(_)) {
                let outcome = job.run();
                model.apply(outcome);
            }
        }
    }

    #[test]
    fn the_notice_shows_only_for_a_higher_version() {
        let m = with_update("hi", "0.4.0", "0.3.0", Ok(Installed::Opened));
        assert_eq!(m.update(), &UpdateState::Available(Version(0, 4, 0)));
        let m = with_update("same", "0.3.0", "0.3.0", Ok(Installed::Opened));
        assert_eq!(m.update(), &UpdateState::None);
        let m = with_update("old", "0.2.0", "0.3.0", Ok(Installed::Opened));
        assert_eq!(m.update(), &UpdateState::None);
    }

    #[test]
    fn the_button_downloads_then_finishes() {
        let mut m = with_update("ok", "0.4.0", "0.3.0", Ok(Installed::Opened));
        m.start_update();
        assert_eq!(m.update(), &UpdateState::Downloading(Version(0, 4, 0)));
        m.refresh_update();
        assert_eq!(m.update(), &UpdateState::Downloading(Version(0, 4, 0)));
        run_update_jobs(&mut m);
        assert_eq!(
            m.update(),
            &UpdateState::Done(Version(0, 4, 0), Installed::Opened)
        );
    }

    #[test]
    fn a_failure_is_shown_and_the_button_tries_again() {
        let mut m = with_update("bad", "0.4.0", "0.3.0", Err("SHA-256 mismatch".into()));
        m.start_update();
        run_update_jobs(&mut m);
        let failed = UpdateState::Failed(Version(0, 4, 0), "SHA-256 mismatch".into());
        assert_eq!(m.update(), &failed);
        m.refresh_update();
        assert_eq!(m.update(), &failed);
        m.start_update();
        assert_eq!(m.update(), &UpdateState::Downloading(Version(0, 4, 0)));
    }
}
