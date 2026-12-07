//! The views: Repos, Buzón, Mensajes and Detalle. They only show what `gvsd --json` gave (in the model).
use freya::prelude::*;
use gvsd_client::contract::{Channel, EventEntry, Status};
use gvsd_client::{CallError, Inbox, ListFilters, Message, MessageList, Repos};

use crate::layout::{self, ROW_HEIGHT, SPACING, TEXT, TEXT_SMALL, TEXT_TITLE};
use crate::model::{Action, ActionKind, DraftField, Load, Model, Screen};
use crate::strings;

const INK: (u8, u8, u8) = (230, 230, 230);
const INK_DIM: (u8, u8, u8) = (160, 160, 160);
const INK_WARN: (u8, u8, u8) = (240, 180, 80);
const INK_ERROR: (u8, u8, u8) = (240, 110, 110);
const SURFACE: (u8, u8, u8) = (50, 52, 58);
const SURFACE_ON: (u8, u8, u8) = (80, 90, 120);

fn rgb((r, g, b): (u8, u8, u8)) -> Color {
    Color::from_rgb(r, g, b)
}

/// One line of text, cut with an ellipsis.
fn line(text: impl Into<String>, size: f32, ink: (u8, u8, u8)) -> Label {
    label()
        .text(text.into())
        .max_lines(1)
        .text_overflow(TextOverflow::Ellipsis)
        .font_size(size)
        .color(rgb(ink))
}

/// Text that wraps.
fn para(text: impl Into<String>, size: f32, ink: (u8, u8, u8)) -> Label {
    label()
        .text(text.into())
        .width(Size::fill())
        .font_size(size)
        .color(rgb(ink))
}

/// A button reading `text`, named `name` for assistive technology (and the tests).
fn button(text: impl Into<String>, on: bool, on_press: impl FnMut() + 'static) -> Rect {
    let text = text.into();
    let mut on_press = on_press;
    rect()
        .a11y_focusable(true)
        .a11y_role(AccessibilityRole::Button)
        .a11y_alt(text.clone())
        .height(Size::px(ROW_HEIGHT))
        .padding((0., 12.))
        .center()
        .background(rgb(if on { SURFACE_ON } else { SURFACE }))
        .on_press(move |_| on_press())
        .child(line(text, TEXT, INK))
}

fn window_size() -> (f32, f32) {
    let size = *Platform::get().current_window().root_size.read();
    (size.width, size.height)
}

/// The bar: the tabs, the Repo que actúa and the reload button.
#[derive(PartialEq)]
pub struct Bar;

impl Component for Bar {
    fn render(&self) -> impl IntoElement {
        let mut model = use_consume::<State<Model>>();
        let screen = model.read().screen();
        let acting = model
            .read()
            .repo()
            .map_or_else(|| strings::NO_REPO.to_owned(), strings::acting);
        let tab = move |text: &'static str, target: Screen| {
            let on = screen == target || (screen == Screen::Detail && target == Screen::Messages);
            button(text, on, move || model.write().go(target))
        };
        rect()
            .width(Size::fill())
            .height(Size::px(layout::BAR_HEIGHT))
            .horizontal()
            .cross_align(Alignment::Center)
            .padding((0., layout::PADDING))
            .spacing(SPACING)
            .child(tab(strings::TAB_REPOS, Screen::Repos))
            .child(tab(strings::TAB_INBOX, Screen::Inbox))
            .child(tab(strings::TAB_MESSAGES, Screen::Messages))
            .child(button(strings::RELOAD, false, move || {
                model.write().reload()
            }))
            .child(line(acting, TEXT_SMALL, INK_DIM))
    }
}

/// The heading of a view: its title, «sin actualizar» when `stale` and «cargando» while it loads.
fn heading(title: String, stale: bool, loading: bool) -> Rect {
    rect()
        .width(Size::fill())
        .height(Size::px(layout::HEADING_HEIGHT))
        .horizontal()
        .cross_align(Alignment::Center)
        .spacing(SPACING * 2.)
        .child(line(title, TEXT_TITLE, INK))
        .maybe_child(stale.then(|| line(strings::STALE, TEXT, INK_WARN)))
        .maybe_child(loading.then(|| line(strings::LOADING, TEXT, INK_DIM)))
}

/// A failed call: its code, its message and, if any, its reason (or the end of stderr).
fn error_box(error: &CallError) -> Rect {
    let message = match error {
        CallError::Cli(cli) => cli.message.clone(),
        other => other.to_string(),
    };
    let reason = match error {
        CallError::Cli(cli) => cli.reason.clone(),
        _ => None,
    };
    rect()
        .width(Size::fill())
        .spacing(4.)
        .child(line(strings::error_code(error.code()), TEXT, INK_ERROR))
        .child(para(message, TEXT, INK))
        .maybe_child(reason.map(|reason| para(strings::error_reason(&reason), TEXT, INK)))
        .maybe_child(
            error
                .stderr()
                .filter(|text| !text.trim().is_empty())
                .map(|text| para(strings::error_stderr(text), TEXT_SMALL, INK_DIM)),
        )
}

/// The body of a view by the state of its call: the error, the content or nothing yet.
fn body<T>(load: &Load<T>, content: impl FnOnce(&T) -> Rect) -> Rect {
    match load {
        Load::Ready(value) => content(value),
        Load::Failed(error) => error_box(error),
        Load::Idle | Load::Loading => rect(),
    }
}

fn scroll(height: f32, child: Rect) -> ScrollView {
    ScrollView::new()
        .width(Size::fill())
        .height(Size::px(height))
        .child(child)
}

/// A clickable line of cells of the given widths.
fn row(cells: Vec<(String, f32)>, name: String, on_press: impl FnMut() + 'static) -> Rect {
    let mut on_press = on_press;
    cells.into_iter().fold(
        rect()
            .a11y_focusable(true)
            .a11y_role(AccessibilityRole::Button)
            .a11y_alt(name)
            .width(Size::fill())
            .height(Size::px(ROW_HEIGHT))
            .horizontal()
            .cross_align(Alignment::Center)
            .spacing(SPACING)
            .background(rgb(SURFACE))
            .on_press(move |_| on_press()),
        |row, (text, width)| row.child(line(text, TEXT, INK).width(Size::px(width))),
    )
}

fn header_row(cells: Vec<(&'static str, f32)>) -> Rect {
    cells.into_iter().fold(
        rect()
            .width(Size::fill())
            .height(Size::px(ROW_HEIGHT))
            .horizontal()
            .cross_align(Alignment::Center)
            .spacing(SPACING),
        |row, (text, width)| row.child(line(text, TEXT_SMALL, INK_DIM).width(Size::px(width))),
    )
}

/// Repos: the Repos of `repo list`; choosing one fixes the Repo que actúa.
#[derive(PartialEq)]
pub struct ReposView;

impl Component for ReposView {
    fn render(&self) -> impl IntoElement {
        let model = use_consume::<State<Model>>();
        let read = model.read();
        let load = read.repos();
        let stale = load.ready().is_some_and(|repos| repos.stale);
        let (_, height) = window_size();
        let chosen = read.repo().map(str::to_owned);
        let content = body(load, |repos: &Repos| {
            let mut list = rect().width(Size::fill()).spacing(4.);
            if repos.repos.is_empty() {
                list = list.child(line(strings::EMPTY, TEXT, INK_DIM));
            }
            for repo in &repos.repos {
                let name = repo.repo.clone();
                let mut model = model;
                let on = chosen.as_deref() == Some(name.as_str());
                list = list.child(
                    button(name.clone(), on, move || model.write().choose_repo(&name))
                        .a11y_alt(strings::choose_repo(&repo.repo)),
                );
                list = list.child(line(
                    strings::subscriptions(&repo.subscriptions),
                    TEXT_SMALL,
                    INK_DIM,
                ));
            }
            list
        });
        rect()
            .width(Size::fill())
            .child(heading(
                strings::TAB_REPOS.to_owned(),
                stale,
                load.is_loading(),
            ))
            .maybe_child(
                read.save_error()
                    .map(|error| para(strings::not_remembered(error), TEXT, INK_ERROR)),
            )
            .child(scroll(layout::content_height(height, 0.), content))
    }
}

/// Buzón of the Repo que actúa: one item per line.
#[derive(PartialEq)]
pub struct InboxView;

impl Component for InboxView {
    fn render(&self) -> impl IntoElement {
        let model = use_consume::<State<Model>>();
        let read = model.read();
        let Some(repo) = read.repo().map(str::to_owned) else {
            return rect().child(heading(strings::NO_REPO.to_owned(), false, false));
        };
        let load = read.inbox();
        let stale = load.ready().is_some_and(|inbox| inbox.stale);
        let (width, height) = window_size();
        let [short, channel, from, title, status, action] =
            layout::columns(width, layout::INBOX_SHARES);
        let content = body(load, |inbox: &Inbox| {
            let mut list = rect()
                .width(Size::fill())
                .spacing(4.)
                .child(header_row(vec![
                    (strings::COL_SHORT, short),
                    (strings::COL_CHANNEL, channel),
                    (strings::COL_FROM, from),
                    (strings::COL_TITLE, title),
                    (strings::COL_STATUS, status),
                    (strings::COL_ACTION, action),
                ]));
            if inbox.items.is_empty() {
                list = list.child(line(strings::EMPTY, TEXT, INK_DIM));
            }
            for item in &inbox.items {
                let id = item.id.clone();
                let mut model = model;
                list = list.child(row(
                    vec![
                        (item.short.clone(), short),
                        (item.channel.as_str().to_owned(), channel),
                        (item.from.clone(), from),
                        (item.title.clone(), title),
                        (item.status.as_str().to_owned(), status),
                        (item.action.as_str().to_owned(), action),
                    ],
                    strings::open_message(&item.short),
                    move || model.write().open(&id),
                ));
            }
            list
        });
        rect()
            .width(Size::fill())
            .child(heading(strings::inbox_of(&repo), stale, load.is_loading()))
            .child(scroll(layout::content_height(height, 0.), content))
    }
}

/// The next value of a filter that cycles through `values` and «todos».
fn next_of(current: &Option<String>, values: &[String]) -> Option<String> {
    let at = current
        .as_ref()
        .and_then(|value| values.iter().position(|known| known == value));
    match at {
        None if current.is_none() => values.first().cloned(),
        None => None,
        Some(at) => values.get(at + 1).cloned(),
    }
}

fn shown(value: &Option<String>) -> &str {
    value.as_deref().unwrap_or(strings::FILTER_ANY)
}

/// The values a filter offers: the names of the schemas, as the CLI writes them.
fn channel_values() -> Vec<String> {
    [Channel::Request, Channel::Notice, Channel::Announcement]
        .iter()
        .map(|value| value.as_str().to_owned())
        .collect()
}

fn status_values() -> Vec<String> {
    [
        Status::Open,
        Status::Waiting,
        Status::Seen,
        Status::Accepted,
        Status::Delivered,
        Status::Closed,
        Status::Rejected,
        Status::Withdrawn,
        Status::Published,
    ]
    .iter()
    .map(|value| value.as_str().to_owned())
    .collect()
}

/// Mensajes: `list` with filters by Canal, estado and Repo, and the closed ones on demand.
#[derive(PartialEq)]
pub struct MessagesView;

impl Component for MessagesView {
    fn render(&self) -> impl IntoElement {
        let model = use_consume::<State<Model>>();
        let read = model.read();
        let load = read.list();
        let stale = load.ready().is_some_and(|list| list.stale);
        let (width, height) = window_size();
        let filters = read.filters().clone();
        let repos = read.known_repos();
        let chip = |text: String, change: Box<dyn Fn(&mut ListFilters)>, on: bool| {
            let mut model = model;
            let filters = filters.clone();
            button(text, on, move || {
                let mut next = filters.clone();
                change(&mut next);
                model.write().set_filters(next);
            })
        };
        let channels = channel_values();
        let statuses = status_values();
        let (from_repos, to_repos) = (repos.clone(), repos);
        let bar = rect()
            .width(Size::fill())
            .height(Size::px(layout::FILTERS_HEIGHT))
            .horizontal()
            .cross_align(Alignment::Center)
            .spacing(SPACING)
            .child(chip(
                strings::filter_channel(shown(&filters.channel)),
                Box::new(move |f| f.channel = next_of(&f.channel, &channels)),
                filters.channel.is_some(),
            ))
            .child(chip(
                strings::filter_status(shown(&filters.status)),
                Box::new(move |f| f.status = next_of(&f.status, &statuses)),
                filters.status.is_some(),
            ))
            .child(chip(
                strings::filter_from(shown(&filters.from)),
                Box::new(move |f| f.from = next_of(&f.from, &from_repos)),
                filters.from.is_some(),
            ))
            .child(chip(
                strings::filter_to(shown(&filters.to)),
                Box::new(move |f| f.to = next_of(&f.to, &to_repos)),
                filters.to.is_some(),
            ))
            .child(chip(
                (if filters.all {
                    strings::HIDE_CLOSED
                } else {
                    strings::SHOW_CLOSED
                })
                .to_owned(),
                Box::new(|f| f.all = !f.all),
                filters.all,
            ));
        let [short, channel, from, to, title, status] = layout::columns(width, layout::LIST_SHARES);
        let content = body(load, |list: &MessageList| {
            let mut lines = rect()
                .width(Size::fill())
                .spacing(4.)
                .child(header_row(vec![
                    (strings::COL_SHORT, short),
                    (strings::COL_CHANNEL, channel),
                    (strings::COL_FROM, from),
                    (strings::COL_TO, to),
                    (strings::COL_TITLE, title),
                    (strings::COL_STATUS, status),
                ]));
            if list.items.is_empty() {
                lines = lines.child(line(strings::EMPTY, TEXT, INK_DIM));
            }
            for item in &list.items {
                let id = item.id.clone();
                let mut model = model;
                lines = lines.child(row(
                    vec![
                        (item.short.clone(), short),
                        (item.channel.as_str().to_owned(), channel),
                        (item.from.clone(), from),
                        (item.to.clone().unwrap_or_default(), to),
                        (item.title.clone(), title),
                        (item.status.as_str().to_owned(), status),
                    ],
                    strings::open_message(&item.short),
                    move || model.write().open(&id),
                ));
            }
            lines
        });
        rect()
            .width(Size::fill())
            .child(heading(
                strings::TAB_MESSAGES.to_owned(),
                stale,
                load.is_loading(),
            ))
            .child(bar)
            .child(scroll(
                layout::content_height(height, layout::FILTERS_HEIGHT),
                content,
            ))
    }
}

fn section(title: &'static str) -> Label {
    line(title, TEXT_TITLE, INK)
}

fn event_line(event: &EventEntry) -> Rect {
    let mut words: Vec<String> = Vec::new();
    if let Some(name) = &event.event {
        words.push(name.as_str().to_owned());
    }
    if let Some(at) = &event.at {
        words.push(at.clone());
    }
    if let Some(repo) = &event.repo {
        words.push(repo.clone());
    }
    if let Some(actor) = &event.actor {
        words.push(format!("{} ({})", actor.kind.as_str(), actor.via));
    }
    let outcome = if event.applied {
        strings::APPLIED.to_owned()
    } else {
        strings::ignored(event.reason.as_deref())
    };
    rect()
        .width(Size::fill())
        .child(line(words.join(" · "), TEXT, INK))
        .child(line(
            outcome,
            TEXT_SMALL,
            if event.applied { INK_DIM } else { INK_WARN },
        ))
        .maybe_child(
            event
                .text
                .as_ref()
                .map(|text| para(text.clone(), TEXT_SMALL, INK_DIM)),
        )
}

/// The content of the detail of `message`, with the actions `kinds` of the person right under the header.
fn detail_content(message: &Message, actions: Vec<ActionKind>) -> Rect {
    let mut header = rect().width(Size::fill()).spacing(4.).child(line(
        format!("{} · {}", message.short, message.title),
        TEXT_TITLE,
        INK,
    ));
    let mut kinds = vec![message.channel.as_str().to_owned()];
    if let Some(kind) = &message.request_type {
        kinds.push(kind.as_str().to_owned());
    }
    kinds.push(message.status.as_str().to_owned());
    header = header
        .child(line(kinds.join(" · "), TEXT, INK))
        .child(line(
            strings::route(&message.from, message.to.as_deref()),
            TEXT,
            INK,
        ))
        .child(line(
            strings::dates(&message.created, &message.updated),
            TEXT_SMALL,
            INK_DIM,
        ))
        .maybe_child(
            message
                .version
                .as_ref()
                .map(|version| line(strings::version(version), TEXT, INK)),
        );
    let mut content = rect()
        .width(Size::fill())
        .spacing(SPACING * 1.5)
        .child(header)
        .maybe_child((!actions.is_empty()).then(|| Actions {
            id: message.id.clone(),
            kinds: actions,
        }))
        .child(section(strings::BODY))
        .child(para(
            message
                .body
                .clone()
                .unwrap_or_else(|| strings::NO_BODY.to_owned()),
            TEXT,
            INK,
        ));
    if let Some(delivery) = &message.delivery {
        content = content.child(section(strings::DELIVERY)).child(line(
            strings::delivery(
                delivery.commit.as_deref(),
                delivery.version.as_deref(),
                delivery.file.as_deref(),
            ),
            TEXT,
            INK,
        ));
    }
    if let Some(wait) = &message.wait {
        content = content.child(section(strings::WAIT)).child(line(
            strings::wait(&wait.repo, &wait.version, wait.met),
            TEXT,
            INK,
        ));
    }
    content = content.child(section(strings::THREAD));
    if message.replies.is_empty() {
        content = content.child(line(strings::NO_THREAD, TEXT, INK_DIM));
    }
    for reply in &message.replies {
        content = content.child(
            rect()
                .width(Size::fill())
                .child(line(
                    format!("{} · {} · {}", reply.repo, reply.actor.as_str(), reply.at),
                    TEXT_SMALL,
                    INK_DIM,
                ))
                .child(para(reply.text.clone(), TEXT, INK)),
        );
    }
    content = content.child(section(strings::EVENTS));
    for event in &message.events {
        content = content.child(event_line(event));
    }
    content
}

/// A button that does nothing while `enabled` is false.
fn action_button(text: &'static str, enabled: bool, on_press: impl FnMut() + 'static) -> Rect {
    let mut on_press = on_press;
    let button = button(text, false, move || {
        if enabled {
            on_press()
        }
    });
    if enabled { button } else { button.opacity(0.5) }
}

/// A text field shown from `local` and kept also as the `field` of the draft of the message `id` in the model,
/// so it survives the reload that follows an action. Its placeholder `name` is also its name for assistive
/// technology (and the tests).
fn field(
    name: &'static str,
    id: &str,
    field: DraftField,
    mut local: State<String>,
    mut model: State<Model>,
) -> Input {
    let id = id.to_owned();
    let value = WritableSetter::new(local, move |text: String| {
        local.set(text.clone());
        model.write().set_draft(&id, field, text);
    });
    Input::new(value).placeholder(name).width(Size::px(420.))
}

/// The actions of the person on the message `id` of the detail: only those of `kinds`, which fit its status
/// and the role of the Repo que actúa. Disabled while one runs; the CLI has the last word.
#[derive(PartialEq)]
struct Actions {
    id: String,
    kinds: Vec<ActionKind>,
}

impl Component for Actions {
    fn render(&self) -> impl IntoElement {
        let model = use_consume::<State<Model>>();
        let draft = model.read().draft(&self.id);
        let reason_local = use_state({
            let reason = draft.reason.clone();
            move || reason
        });
        let reply_local = use_state({
            let reply = draft.reply.clone();
            move || reply
        });
        let idle = !model.read().acting();
        let confirming = model.read().confirming();
        let act = move |action: Action| {
            let mut model = model;
            model.write().act(action)
        };
        // Rechazar, Cerrar and Retirar go with a second click: the first one turns the button into «¿Seguro?».
        let sure = move |kind: ActionKind, text: &'static str, action: Action| {
            if confirming == Some(kind) {
                action_button(strings::CONFIRM, idle, move || act(action.clone()))
            } else {
                action_button(text, idle, move || {
                    let mut model = model;
                    model.write().confirm(kind)
                })
            }
        };
        let mut buttons = rect()
            .horizontal()
            .cross_align(Alignment::Center)
            .spacing(SPACING);
        let mut fields = rect().spacing(4.);
        for kind in &self.kinds {
            buttons = buttons.child(match kind {
                ActionKind::Ack => action_button(strings::ACT_ACK, idle, move || act(Action::Ack)),
                ActionKind::Accept => {
                    action_button(strings::ACT_ACCEPT, idle, move || act(Action::Accept))
                }
                ActionKind::Reject => {
                    let reason = draft.reason.trim().to_owned();
                    sure(
                        ActionKind::Reject,
                        strings::ACT_REJECT,
                        Action::Reject((!reason.is_empty()).then_some(reason)),
                    )
                }
                ActionKind::Close => sure(ActionKind::Close, strings::ACT_CLOSE, Action::Close),
                ActionKind::Withdraw => sure(
                    ActionKind::Withdraw,
                    strings::ACT_WITHDRAW,
                    Action::Withdraw,
                ),
                ActionKind::Reply => {
                    let said = draft.reply.clone();
                    let written = !said.trim().is_empty();
                    action_button(strings::ACT_REPLY, idle && written, move || {
                        act(Action::Reply(said.clone()))
                    })
                }
            });
            match kind {
                ActionKind::Reject => {
                    fields = fields.child(field(
                        strings::REASON_FIELD,
                        &self.id,
                        DraftField::Reason,
                        reason_local,
                        model,
                    ))
                }
                ActionKind::Reply => {
                    fields = fields.child(field(
                        strings::REPLY_FIELD,
                        &self.id,
                        DraftField::Reply,
                        reply_local,
                        model,
                    ))
                }
                _ => {}
            }
        }
        rect()
            .width(Size::fill())
            .spacing(SPACING)
            .child(section(strings::ACTIONS))
            .child(fields)
            .child(buttons)
            .maybe_child(
                model
                    .read()
                    .acting_here()
                    .then(|| line(strings::ACTING, TEXT, INK_DIM)),
            )
    }
}

/// The answer of the last action: what it did, or its error with code and motivo.
fn action_answer(model: &Model) -> Option<Rect> {
    match model.action()? {
        Load::Ready(answer) => Some(rect().child(line(
            strings::action_done(answer.event.as_str(), answer.status.as_str()),
            TEXT,
            INK,
        ))),
        Load::Failed(error) => Some(error_box(error)),
        Load::Idle | Load::Loading => None,
    }
}

/// Detalle: header, body, Entrega, Espera, Hilo and events.
#[derive(PartialEq)]
pub struct DetailView;

impl Component for DetailView {
    fn render(&self) -> impl IntoElement {
        let mut model = use_consume::<State<Model>>();
        let read = model.read();
        let load = read.detail();
        let stale = load.ready().is_some_and(|message| message.stale);
        let (_, height) = window_size();
        let title = load
            .ready()
            .map_or_else(String::new, |message| message.short.clone());
        let kinds = read.actions();
        let answer = action_answer(&read);
        rect()
            .width(Size::fill())
            .child(
                rect()
                    .horizontal()
                    .cross_align(Alignment::Center)
                    .spacing(SPACING)
                    .child(button(strings::BACK, false, move || {
                        model.write().close_detail()
                    }))
                    .child(heading(title, stale, load.is_loading())),
            )
            .maybe_child(answer)
            .child(scroll(
                layout::content_height(height, 0.),
                body(load, |message| detail_content(message, kinds)),
            ))
    }
}

/// The screen when the `gvsd` binary is not found.
pub fn missing(program: &str) -> Rect {
    rect()
        .expanded()
        .padding(layout::PADDING * 2.)
        .spacing(SPACING * 2.)
        .color(rgb(INK))
        .child(line(strings::MISSING_TITLE, TEXT_TITLE, INK_ERROR))
        .child(para(strings::missing_program(program), TEXT, INK))
        .child(para(strings::MISSING_HOW, TEXT, INK))
}
