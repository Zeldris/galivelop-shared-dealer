//! The model of the interface, without Freya: what each view shows and the calls to `gvsd` it waits for.
//!
//! No domain logic: every value comes from `gvsd --json` as it is. The calls are [`Job`]s that run off the UI
//! thread; their [`Outcome`] comes back through [`Model::apply`]. Each view keeps a sequence number, so an answer
//! to an older call (a reload pressed twice) never overwrites a newer one.
use std::sync::Arc;

use gvsd_client::{CallError, Gvsd, Inbox, ListFilters, Message, MessageList, Repos};

use crate::state::{AppState, StateFile};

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
    Repos,
    Inbox,
    Messages,
    Detail,
}

/// A call to `gvsd`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Request {
    Repos,
    Inbox(String),
    List(ListFilters),
    Show(String),
}

/// A call to run off the UI thread.
pub struct Job {
    client: SharedGvsd,
    seq: u64,
    pub request: Request,
}

impl Job {
    /// Runs the call (blocks: it is meant for `blocking::unblock`).
    pub fn run(self) -> Outcome {
        let answer = match &self.request {
            Request::Repos => Answer::Repos(self.client.repo_list()),
            Request::Inbox(repo) => Answer::Inbox(self.client.inbox(repo)),
            Request::List(filters) => Answer::List(self.client.list(filters)),
            Request::Show(id) => Answer::Show(Box::new(self.client.show(id))),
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
    Inbox(Result<Inbox, CallError>),
    List(Result<MessageList, CallError>),
    Show(Box<Result<Message, CallError>>),
}

/// The sequence number of the last call of each view.
#[derive(Default)]
struct Seqs {
    repos: u64,
    inbox: u64,
    list: u64,
    detail: u64,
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
    list: Load<MessageList>,
    detail: Load<Message>,
    /// Why the last choice of Repo could not be remembered.
    save_error: Option<String>,
    next_seq: u64,
    seqs: Seqs,
    jobs: Vec<Job>,
    /// The Buzón of the remembered Repo waits for `repo list` before it is asked.
    inbox_after_repos: bool,
}

impl Model {
    /// The model over `client`, with the Repo remembered in `state_file`: its Buzón, or the Repos without one.
    pub fn load(client: SharedGvsd, state_file: Option<StateFile>) -> Self {
        let remembered = state_file.as_ref().map(StateFile::load).unwrap_or_default();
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
            list: Load::Idle,
            detail: Load::Idle,
            save_error: None,
            next_seq: 0,
            seqs: Seqs::default(),
            jobs: Vec::new(),
            inbox_after_repos: false,
        };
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
        self.screen = screen;
        let idle = match screen {
            Screen::Repos => matches!(self.repos, Load::Idle),
            Screen::Inbox => matches!(self.inbox, Load::Idle),
            Screen::Messages => matches!(self.list, Load::Idle),
            Screen::Detail => matches!(self.detail, Load::Idle),
        };
        if idle {
            self.reload();
        }
    }

    /// Asks `gvsd` again for the view on screen, unless its call is still running: a second one would only
    /// queue on the lock of gvsd.
    pub fn reload(&mut self) {
        if self.view_loading() {
            return;
        }
        let request = match self.screen {
            Screen::Repos => Some(Request::Repos),
            Screen::Inbox => self.repo.clone().map(Request::Inbox),
            Screen::Messages => Some(Request::List(self.filters.clone())),
            Screen::Detail => self.detail_id.clone().map(Request::Show),
        };
        if let Some(request) = request {
            self.ask(request);
        }
    }

    /// Whether the call of the view on screen is still running.
    pub fn view_loading(&self) -> bool {
        match self.screen {
            Screen::Repos => self.repos.is_loading(),
            Screen::Inbox => self.inbox.is_loading(),
            Screen::Messages => self.list.is_loading(),
            Screen::Detail => self.detail.is_loading(),
        }
    }

    /// Fixes `repo` as the Repo que actúa, remembers it and shows its Buzón.
    pub fn choose_repo(&mut self, repo: &str) {
        self.repo = Some(repo.to_owned());
        self.save_error = self.state_file.as_ref().and_then(|file| {
            file.save(&AppState {
                repo: Some(repo.to_owned()),
            })
            .err()
            .map(|error| format!("{}: {error}", file.path().display()))
        });
        self.inbox_after_repos = false;
        self.inbox = Load::Idle;
        self.go(Screen::Inbox);
    }

    /// Opens the detail of the message `id`.
    pub fn open(&mut self, id: &str) {
        if self.screen != Screen::Detail {
            self.back = self.screen;
        }
        self.detail_id = Some(id.to_owned());
        self.detail = Load::Idle;
        self.go(Screen::Detail);
    }

    /// Leaves the detail for the view it was opened from.
    pub fn close_detail(&mut self) {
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
            Request::Inbox(_) => {
                self.seqs.inbox = seq;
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
        }
        self.jobs.push(Job {
            client: self.client.clone(),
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
                if std::mem::take(&mut self.inbox_after_repos)
                    && let Some(repo) = self.repo.clone()
                {
                    self.ask(Request::Inbox(repo));
                }
            }
            Answer::Inbox(result) if seq == self.seqs.inbox => self.inbox = into(result),
            Answer::List(result) if seq == self.seqs.list => self.list = into(result),
            Answer::Show(result) if seq == self.seqs.detail => self.detail = into(*result),
            _ => {}
        }
    }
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
    fn a_reload_waits_for_the_call_running() {
        let mut model = model();
        assert_eq!(model.take_jobs().len(), 1);
        model.reload();
        model.reload();
        assert!(!model.has_jobs(), "no second repo list while one runs");
    }

    #[test]
    fn the_remembered_inbox_waits_for_repo_list() {
        let dir = std::env::temp_dir().join(format!("gvsd-app-model-{}", std::process::id()));
        let file = StateFile::new(dir.join("state.json"));
        file.save(&AppState {
            repo: Some("acme/gart".into()),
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
        assert_eq!(jobs[0].request, Request::Inbox("acme/gart".into()));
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

    #[test]
    fn the_inbox_of_an_older_repo_is_dropped() {
        let mut model = model();
        model.take_jobs();
        model.choose_repo("acme/a");
        let a = model.take_jobs().pop().expect("a");
        model.choose_repo("acme/b");
        let b = model.take_jobs().pop().expect("b");
        assert_eq!(b.request, Request::Inbox("acme/b".into()));
        let (old, new) = (a.run(), b.run());
        model.apply(new);
        model.apply(old);
        assert_eq!(code(model.inbox()), Some(2));
    }
}
