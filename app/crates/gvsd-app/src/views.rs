//! The views: Repos, Buzón, Mensajes and Detalle. They only show what `gvsd --json` gave (in the model).
use std::time::Instant;

use freya::prelude::*;
use gvsd_client::contract::{
    Channel, ConsumerResponse, ConsumerState, DeliveredFile, EventEntry, Piece, RequestType,
    Status, Wait,
};
use gvsd_client::{CallError, Inbox, ListFilters, Message, MessageList, Repos};

use crate::layout::{self, ROW_HEIGHT, SPACING, TEXT, TEXT_SMALL, TEXT_TITLE};
use crate::model::{Action, ActionKind, DraftField, Load, Model, Screen, UpdateState};
use crate::setup::{Mark, Row};
use crate::strings;
use crate::tokens::{self, Palette, Rgb, ThemeChoice, palette};
use crate::updater::Installed;

/// The icon of «sin actualizar» (in amber).
pub const MARK_STALE: &str = "▲";
/// The icon of a failure (in `--peligro`).
pub const MARK_ERROR: &str = "✗";

/// `text` after its icon `mark`, as it shows.
pub fn marked(mark: &str, text: &str) -> String {
    format!("{mark} {text}")
}

/// The icon and the colour of a status (docs/marca.md §Estados): never the colour alone, the text goes with it.
/// A status of a newer CLI shows as it came, with a neutral icon.
pub fn status_mark(status: &Status, colours: &Palette) -> (&'static str, Rgb) {
    match status {
        Status::Open => ("○", colours.tinta_2),
        Status::Seen => ("◐", colours.tinta_2),
        Status::Waiting => ("▲", colours.ambar),
        Status::Accepted => ("●", colours.celeste),
        Status::Delivered => ("✓", colours.ok),
        Status::Closed => ("✓", colours.texto_3),
        Status::Rejected => ("✗", colours.peligro),
        Status::Withdrawn => ("–", colours.texto_3),
        Status::Published => ("◆", colours.tinta_2),
        Status::Deferred => ("▲", colours.ambar),
        Status::Applied => ("✓", colours.ok),
        Status::Other(_) => ("·", colours.tinta_2),
    }
}

/// A status as it shows: its icon and the value of the CLI, and its colour.
pub fn status_text(status: &Status, colours: &Palette) -> (String, Rgb) {
    let (mark, ink) = status_mark(status, colours);
    (marked(mark, status.as_str()), ink)
}

/// The short name of the Repo `name`: its `short` in the Repos loaded, else `name` whole. The default short name is
/// the CLI's to give: copying it here would show two unregistered Repos of the same name alike.
pub fn repo_short(name: &str, repos: Option<&Repos>) -> String {
    if let Some(repo) = repos.and_then(|repos| repos.repos.iter().find(|repo| repo.repo == name)) {
        return repo.short.clone();
    }
    name.to_owned()
}

/// One line of text, cut with an ellipsis.
fn line(text: impl Into<String>, size: f32, ink: Rgb) -> Label {
    label()
        .text(text.into())
        .max_lines(1)
        .text_overflow(TextOverflow::Ellipsis)
        .font_size(size)
        .color(ink.color())
}

/// Text that wraps.
fn para(text: impl Into<String>, size: f32, ink: Rgb) -> Label {
    label()
        .text(text.into())
        .width(Size::fill())
        .font_size(size)
        .color(ink.color())
}

/// A button reading `text`, named `name` for assistive technology (and the tests).
fn button(text: impl Into<String>, on: bool, on_press: impl FnMut() + 'static) -> Rect {
    let text = text.into();
    let mut on_press = on_press;
    let button = rect()
        .a11y_focusable(true)
        .a11y_role(AccessibilityRole::Button)
        .a11y_alt(text.clone())
        .height(Size::px(ROW_HEIGHT))
        .padding((0., 12.))
        .center();
    button
        .background(tokens::chamfer(palette(), on))
        .on_press(move |_| on_press())
        .child(line(text, TEXT, palette().tinta))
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
        let origin = model.read().back();
        let acting = model
            .read()
            .repo()
            .map_or_else(|| strings::NO_REPO.to_owned(), strings::acting);
        let tab = move |text: &'static str, target: Screen| {
            let on = screen == target || (screen == Screen::Detail && target == origin);
            button(text, on, move || model.write().go(target))
        };
        let tabs = rect()
            .width(Size::fill())
            .height(Size::px(layout::BAR_HEIGHT - tokens::BORDER))
            .horizontal()
            .cross_align(Alignment::Center)
            .padding((0., layout::PADDING))
            .spacing(SPACING)
            .child(tab(strings::TAB_PREP, Screen::Prep))
            .child(tab(strings::TAB_REPOS, Screen::Repos))
            .child(tab(strings::TAB_INBOX, Screen::Inbox))
            .child(tab(strings::TAB_MESSAGES, Screen::Messages))
            .child(tab(strings::TAB_SETTINGS, Screen::Settings))
            .child(button(strings::RELOAD, false, move || {
                model.write().reload()
            }))
            .child(line(acting, TEXT_SMALL, palette().tinta_2));
        // The accent fillet under the bar (docs/marca.md §Acento), inside its height.
        let fillet = rect()
            .width(Size::fill())
            .height(Size::px(tokens::BORDER))
            .background(palette().marcador.color());
        rect().width(Size::fill()).child(tabs).child(fillet)
    }
}

/// The notice of a new version, under the bar on every view: the version and the button «Actualizar».
#[derive(PartialEq)]
pub struct UpdateNotice;

impl Component for UpdateNotice {
    fn render(&self) -> impl IntoElement {
        let mut model = use_consume::<State<Model>>();
        let state = model.read().update().clone();
        let (text, ink, button_text) = match &state {
            UpdateState::None => return rect().into_element(),
            UpdateState::Available(v) => (
                strings::update_available(&v.to_string()),
                palette().acento,
                Some(strings::UPDATE_BUTTON),
            ),
            UpdateState::Downloading(_) => (
                strings::UPDATE_DOWNLOADING.to_owned(),
                palette().tinta_2,
                None,
            ),
            UpdateState::Failed(v, error) => (
                marked(
                    MARK_ERROR,
                    &format!(
                        "{} {}",
                        strings::update_available(&v.to_string()),
                        strings::update_failed(error)
                    ),
                ),
                palette().peligro,
                Some(strings::UPDATE_RETRY),
            ),
            UpdateState::Done(_, Installed::Restarting) => {
                (strings::UPDATE_RESTARTING.to_owned(), palette().ok, None)
            }
            UpdateState::Done(_, Installed::Opened) => {
                (strings::UPDATE_OPENED.to_owned(), palette().ok, None)
            }
        };
        rect()
            .width(Size::fill())
            .horizontal()
            .cross_align(Alignment::Center)
            .padding((layout::PADDING / 2., layout::PADDING))
            .spacing(SPACING)
            .background(palette().superficie.color())
            .child(para(text, TEXT_SMALL, ink))
            .maybe_child(
                button_text.map(|t| button(t, false, move || model.write().start_update())),
            )
            .into_element()
    }
}

/// The notice that the Repo or the theme could not be saved, under the bar on every view (`choose_repo` leaves the
/// Repos for the Buzón, so it cannot live there).
#[derive(PartialEq)]
pub struct SaveNotice;

impl Component for SaveNotice {
    fn render(&self) -> impl IntoElement {
        let model = use_consume::<State<Model>>();
        let read = model.read();
        rect()
            .width(Size::fill())
            .maybe_child(read.save_error().map(|error| {
                para(
                    marked(MARK_ERROR, &strings::not_remembered(error)),
                    TEXT,
                    palette().peligro,
                )
            }))
            .into_element()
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
        .child(line(title, TEXT_TITLE, palette().acento))
        .maybe_child(stale.then(|| line(marked(MARK_STALE, strings::STALE), TEXT, palette().ambar)))
        .maybe_child(loading.then(|| line(strings::LOADING, TEXT, palette().tinta_2)))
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
        .child(line(
            marked(MARK_ERROR, &strings::error_code(error.code())),
            TEXT,
            palette().peligro,
        ))
        .child(para(message, TEXT, palette().tinta))
        .maybe_child(
            reason.map(|reason| para(strings::error_reason(&reason), TEXT, palette().tinta)),
        )
        .maybe_child(
            error
                .stderr()
                .filter(|text| !text.trim().is_empty())
                .map(|text| para(strings::error_stderr(text), TEXT_SMALL, palette().tinta_2)),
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

/// A clickable line of cells of the given widths and colours.
fn row(cells: Vec<(String, f32, Rgb)>, name: String, on_press: impl FnMut() + 'static) -> Rect {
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
            .background(palette().superficie.color())
            .on_press(move |_| on_press()),
        |row, (text, width, ink)| row.child(line(text, TEXT, ink).width(Size::px(width))),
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
        |row, (text, width)| {
            row.child(line(text, TEXT_SMALL, palette().texto_3).width(Size::px(width)))
        },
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
                list = list.child(line(strings::EMPTY, TEXT, palette().tinta_2));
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
                    palette().tinta_2,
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
            .child(scroll(layout::content_height(height, 0.), content))
    }
}

/// Ajustes: the Vigía, on or off and how often it looks.
#[derive(PartialEq)]
pub struct SettingsView;

impl Component for SettingsView {
    fn render(&self) -> impl IntoElement {
        let model = use_consume::<State<Model>>();
        let read = model.read();
        let settings = read.vigia();
        let (mut on, mut less, mut more) = (model, model, model);
        let switch = button(
            if settings.enabled {
                strings::VIGIA_ON_LABEL
            } else {
                strings::VIGIA_OFF_LABEL
            },
            settings.enabled,
            move || on.write().set_vigia_enabled(!settings.enabled),
        );
        let minutes = i64::from(settings.minutes);
        let every = rect()
            .horizontal()
            .cross_align(Alignment::Center)
            .spacing(SPACING)
            .child(line(strings::VIGIA_EVERY, TEXT, palette().tinta))
            .child(
                button(strings::VIGIA_LESS, false, move || {
                    less.write().set_vigia_minutes(minutes - 1)
                })
                .a11y_alt(strings::VIGIA_LESS_ALT),
            )
            .child(line(
                strings::vigia_minutes(settings.minutes),
                TEXT,
                palette().tinta,
            ))
            .child(
                button(strings::VIGIA_MORE, false, move || {
                    more.write().set_vigia_minutes(minutes + 1)
                })
                .a11y_alt(strings::VIGIA_MORE_ALT),
            );
        let mut themes = rect()
            .horizontal()
            .cross_align(Alignment::Center)
            .spacing(SPACING);
        for choice in ThemeChoice::ALL {
            let mut model = model;
            themes = themes.child(button(
                match choice {
                    ThemeChoice::System => strings::THEME_SYSTEM,
                    ThemeChoice::Light => strings::THEME_LIGHT,
                    ThemeChoice::Dark => strings::THEME_DARK,
                },
                read.theme() == choice,
                move || model.write().set_theme(choice),
            ));
        }
        rect()
            .width(Size::fill())
            .spacing(SPACING)
            .child(heading(strings::TAB_SETTINGS.to_owned(), false, false))
            .child(line(strings::THEME_TITLE, TEXT_TITLE, palette().tinta))
            .child(themes)
            .child(line(strings::VIGIA_TITLE, TEXT_TITLE, palette().tinta))
            .child(para(strings::VIGIA_HELP, TEXT, palette().tinta_2))
            .child(switch)
            .child(every)
            .maybe_child(
                read.vigia_error()
                    .map(|error| para(marked(MARK_ERROR, error), TEXT, palette().peligro)),
            )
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
        let (short, [channel, from, title, status, action]) =
            layout::id_and_columns(width, layout::INBOX_SHARES);
        let repos = read.repos().ready();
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
                list = list.child(line(strings::EMPTY, TEXT, palette().tinta_2));
            }
            for item in &inbox.items {
                let id = item.id.clone();
                let mut model = model;
                let (status_shown, status_ink) = status_text(&item.status, palette());
                list = list.child(row(
                    vec![
                        (item.short.clone(), short, palette().tinta),
                        (item.channel.as_str().to_owned(), channel, palette().tinta),
                        (
                            layout::elide_middle(&repo_short(&item.from, repos), from),
                            from,
                            palette().tinta,
                        ),
                        (item.title.clone(), title, palette().tinta),
                        (status_shown, status, status_ink),
                        (item.action.as_str().to_owned(), action, palette().tinta),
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
    Channel::VALUES
        .iter()
        .map(|value| (*value).to_owned())
        .collect()
}

fn status_values() -> Vec<String> {
    Status::VALUES
        .iter()
        .map(|value| (*value).to_owned())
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
        let (short, [channel, from, to, title, status]) =
            layout::id_and_columns(width, layout::LIST_SHARES);
        let loaded = read.repos().ready();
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
                lines = lines.child(line(strings::EMPTY, TEXT, palette().tinta_2));
            }
            for item in &list.items {
                let id = item.id.clone();
                let mut model = model;
                let (status_shown, status_ink) = status_text(&item.status, palette());
                let to_shown = item
                    .to
                    .as_deref()
                    .map(|name| layout::elide_middle(&repo_short(name, loaded), to))
                    .unwrap_or_default();
                lines = lines.child(row(
                    vec![
                        (item.short.clone(), short, palette().tinta),
                        (item.channel.as_str().to_owned(), channel, palette().tinta),
                        (
                            layout::elide_middle(&repo_short(&item.from, loaded), from),
                            from,
                            palette().tinta,
                        ),
                        (to_shown, to, palette().tinta),
                        (item.title.clone(), title, palette().tinta),
                        (status_shown, status, status_ink),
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
    line(title, TEXT_TITLE, palette().acento)
}

/// A Pieza asked for: its key and description, and under them, small, what it has of format, measures and path.
fn piece_block(piece: &Piece) -> Rect {
    rect()
        .width(Size::fill())
        .child(para(
            strings::piece(&piece.key, &piece.description),
            TEXT,
            palette().tinta,
        ))
        .maybe_child(
            strings::piece_details(
                piece.format.as_deref(),
                piece.width,
                piece.height,
                piece.path.as_deref(),
            )
            .map(|details| para(details, TEXT_SMALL, palette().tinta_2)),
        )
}

/// A file of the Entrega: its path, which wraps, and under it, small, its size, its Pieza and whether it is a
/// Candidata.
fn file_block(file: &DeliveredFile) -> Rect {
    rect()
        .width(Size::fill())
        .child(para(file.path.clone(), TEXT, palette().tinta))
        .child(para(
            strings::file_details(file.size, file.piece.as_deref(), file.candidate),
            TEXT_SMALL,
            palette().tinta_2,
        ))
}

/// The icon and colour of what a Consumer answered: never the colour alone (docs/marca.md §Estados); a value of a
/// newer CLI shows as it came, with a neutral icon.
pub fn response_mark(response: &ConsumerResponse, colours: &Palette) -> (&'static str, Rgb) {
    match response {
        ConsumerResponse::Pending => ("○", colours.tinta_2),
        ConsumerResponse::Seen => ("◐", colours.tinta_2),
        ConsumerResponse::Agreed => ("✓", colours.ok),
        ConsumerResponse::Objected => ("✗", colours.peligro),
        _ => ("·", colours.tinta_2),
    }
}

/// A Consumer of a change of contract: its Repo and response, and under them, small, its motivo, whether its
/// Objeción was answered and how it adapted.
fn consumer_block(consumer: &ConsumerState) -> Rect {
    let (mark, ink) = response_mark(&consumer.response, palette());
    let mut block = rect()
        .width(Size::fill())
        .child(para(
            format!(
                "{} · {}",
                strings::consumer(&consumer.repo),
                marked(mark, consumer.response.as_str())
            ),
            TEXT,
            ink,
        ))
        .maybe_child(consumer.reason.as_ref().map(|reason| {
            para(
                strings::consumer_reason(reason),
                TEXT_SMALL,
                palette().tinta_2,
            )
        }))
        .maybe_child(consumer.answered.map(|answered| {
            para(
                strings::objection_answered(answered),
                TEXT_SMALL,
                palette().tinta_2,
            )
        }));
    if let Some(adapted) = &consumer.adapted {
        block = block.child(para(
            strings::adapted(
                adapted.commit.as_deref(),
                adapted.version.as_deref(),
                adapted.dropped,
                &adapted.at,
            ),
            TEXT_SMALL,
            palette().tinta_2,
        ));
    }
    block
}

/// The contract, draft, publication and closure of a change of contract, and its Consumers.
fn change_section(message: &Message, mut content: Rect) -> Rect {
    if message.contract.is_some()
        || message.draft.is_some()
        || message.published.is_some()
        || message.closed.is_some()
    {
        content = content.child(section(strings::CONTRACT));
        if let Some(contract) = &message.contract {
            content = content.child(para(
                strings::contract_change(&contract.current, &contract.next, contract.breaking),
                TEXT,
                palette().tinta,
            ));
        }
        if let Some(draft) = &message.draft {
            content = content.child(para(
                strings::draft(&draft.commit, &draft.schema),
                TEXT,
                palette().tinta,
            ));
        }
        if let Some(published) = &message.published {
            content = content.child(para(
                strings::published(
                    published.commit.as_deref(),
                    published.version.as_deref(),
                    &published.at,
                ),
                TEXT,
                palette().tinta,
            ));
            if !published.without.is_empty() {
                content = content.child(para(
                    strings::published_without(&published.without),
                    TEXT_SMALL,
                    palette().tinta_2,
                ));
            }
            if !published.despite.is_empty() {
                content = content.child(para(
                    strings::published_despite(&published.despite),
                    TEXT_SMALL,
                    palette().tinta_2,
                ));
            }
            if let Some(reason) = &published.reason {
                content = content.child(para(
                    strings::published_reason(reason),
                    TEXT_SMALL,
                    palette().tinta_2,
                ));
            }
        }
        if let Some(closed) = &message.closed {
            content = content.child(para(
                strings::closed(&closed.at, &closed.reason),
                TEXT,
                palette().tinta,
            ));
        }
    }
    if !message.consumers.is_empty() {
        content = content.child(section(strings::CONSUMERS));
        for consumer in &message.consumers {
            content = content.child(consumer_block(consumer));
        }
    }
    content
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
        words.push(strings::actor(
            actor.kind.as_str(),
            &actor.via,
            actor.email.as_deref(),
        ));
    }
    let outcome = if event.applied {
        strings::APPLIED.to_owned()
    } else {
        strings::ignored(event.reason.as_deref())
    };
    rect()
        .width(Size::fill())
        .child(line(words.join(" · "), TEXT, palette().tinta))
        .child(line(
            outcome,
            TEXT_SMALL,
            if event.applied {
                palette().tinta_2
            } else {
                palette().ambar
            },
        ))
        .maybe_child(
            event
                .text
                .as_ref()
                .map(|text| para(text.clone(), TEXT_SMALL, palette().tinta_2)),
        )
}

/// The content of the detail of `message`, with the actions `kinds` of the person right under the header.
fn detail_content(message: &Message, actions: Vec<ActionKind>) -> Rect {
    let mut header = rect().width(Size::fill()).spacing(4.).child(line(
        format!("{} · {}", message.short, message.title),
        TEXT_TITLE,
        palette().acento,
    ));
    let mut kinds = vec![message.channel.as_str().to_owned()];
    if let Some(kind) = &message.request_type {
        kinds.push(kind.as_str().to_owned());
    }
    let (status_shown, status_ink) = status_text(&message.status, palette());
    header = header
        .child(
            rect()
                .horizontal()
                .spacing(SPACING)
                .child(line(kinds.join(" · "), TEXT, palette().tinta))
                .child(line(status_shown, TEXT, status_ink)),
        )
        .child(line(
            strings::route(&message.from, message.to.as_deref()),
            TEXT,
            palette().tinta,
        ))
        .child(line(
            strings::dates(&message.created, &message.updated),
            TEXT_SMALL,
            palette().tinta_2,
        ))
        .maybe_child(
            message
                .version
                .as_ref()
                .map(|version| line(strings::version(version), TEXT, palette().tinta)),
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
        .child(tokens::fonts(
            para(
                message
                    .body
                    .clone()
                    .unwrap_or_else(|| strings::NO_BODY.to_owned()),
                TEXT,
                palette().tinta,
            ),
            tokens::FUENTE_TEXTO,
        ));
    content = change_section(message, content);
    content = consulta_section(message, content);
    content = proposal_section(message, content);
    if !message.pieces.is_empty() {
        content = content.child(section(strings::PIECES));
        for piece in &message.pieces {
            content = content.child(piece_block(piece));
        }
    }
    if message.delivery.is_some() || !message.files.is_empty() {
        content = content.child(section(strings::DELIVERY));
        if let Some(delivery) = &message.delivery {
            content = content.child(line(
                strings::delivery(
                    delivery.commit.as_deref(),
                    delivery.version.as_deref(),
                    delivery.file.as_deref(),
                ),
                TEXT,
                palette().tinta,
            ));
        }
        if !message.files.is_empty() {
            content = content.child(line(
                strings::files_count(message.files.len()),
                TEXT_SMALL,
                palette().tinta_2,
            ));
            for file in &message.files {
                content = content.child(file_block(file));
            }
        }
    }
    if !message.returns.is_empty() {
        content = content.child(section(strings::RETURNS));
        for given_back in &message.returns {
            content = content.child(
                rect()
                    .width(Size::fill())
                    .child(line(
                        strings::giving_back(
                            &given_back.repo,
                            given_back.actor.as_str(),
                            &given_back.at,
                        ),
                        TEXT_SMALL,
                        palette().tinta_2,
                    ))
                    .child(para(given_back.reason.clone(), TEXT, palette().tinta)),
            );
        }
    }
    if let Some(wait) = &message.wait {
        let (title, text) = wait_texts(wait);
        content = content
            .child(section(title))
            .child(line(text, TEXT, palette().tinta));
    }
    content = content.child(section(strings::THREAD));
    if message.replies.is_empty() {
        content = content.child(line(strings::NO_THREAD, TEXT, palette().tinta_2));
    }
    for reply in &message.replies {
        content = content.child(
            rect()
                .width(Size::fill())
                .child(line(
                    format!("{} · {} · {}", reply.repo, reply.actor.as_str(), reply.at),
                    TEXT_SMALL,
                    palette().tinta_2,
                ))
                .child(para(reply.text.clone(), TEXT, palette().tinta)),
        );
    }
    content = content.child(section(strings::EVENTS));
    for event in &message.events {
        content = content.child(event_line(event));
    }
    content
}

/// The section title and the line of a wait, of either kind.
fn wait_texts(wait: &Wait) -> (&'static str, String) {
    match (&wait.message, &wait.repo, &wait.version) {
        (Some(_), ..) => (
            strings::WAIT_MESSAGE,
            strings::message_wait(wait.short.as_deref(), wait.met, wait.fell),
        ),
        (None, Some(repo), Some(version)) => {
            (strings::WAIT, strings::wait(repo, version, wait.met))
        }
        _ => (
            strings::WAIT_OTHER,
            strings::other_wait(wait.met, wait.fell),
        ),
    }
}

/// The scope of a Consulta (paths, commit, deadline), above its answer.
fn consulta_section(message: &Message, mut content: Rect) -> Rect {
    if message.request_type != Some(RequestType::Consulta) {
        return content;
    }
    let lines = strings::scope(
        &message.paths,
        message.commit.as_deref(),
        message.deadline.as_deref(),
    );
    if !lines.is_empty() {
        content = content.child(section(strings::SCOPE));
        for text in lines {
            content = content.child(line(text, TEXT, palette().tinta));
        }
    }
    if let Some(answer) = message.delivery.as_ref().and_then(|d| d.answer.as_ref()) {
        content = content.child(section(strings::ANSWER)).child(tokens::fonts(
            para(answer.clone(), TEXT, palette().tinta),
            tokens::FUENTE_TEXTO,
        ));
    }
    content
}

/// What a Propuesta carries: repos, commit, reason and the version that applied it.
fn proposal_section(message: &Message, mut content: Rect) -> Rect {
    if message.channel != Channel::Proposal {
        return content;
    }
    let lines = strings::proposal(
        &message.repos,
        message.commit.as_deref(),
        message.reason.as_deref(),
        message.applied_version.as_deref(),
    );
    if !lines.is_empty() {
        content = content.child(section(strings::PROPOSAL));
        for text in lines {
            content = content.child(line(text, TEXT, palette().tinta));
        }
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
        let mut buttons = rect()
            .horizontal()
            .cross_align(Alignment::Center)
            .spacing(SPACING);
        let mut fields = rect().spacing(4.);
        for &kind in &self.kinds {
            let (text, action, ready) = match kind {
                ActionKind::Ack => (strings::ACT_ACK, Action::Ack, true),
                ActionKind::Accept => (strings::ACT_ACCEPT, Action::Accept, true),
                ActionKind::Reject => {
                    let reason = draft.reason.trim().to_owned();
                    (
                        strings::ACT_REJECT,
                        Action::Reject((!reason.is_empty()).then_some(reason)),
                        true,
                    )
                }
                ActionKind::Close => (strings::ACT_CLOSE, Action::Close, true),
                ActionKind::Withdraw => (strings::ACT_WITHDRAW, Action::Withdraw, true),
                ActionKind::Agree => {
                    // The field is the motivo of the Objeción: a Conformidad never takes it.
                    (strings::ACT_AGREE, Action::Agree(None), true)
                }
                // A blank motivo is refused by the model, which says why: the button stays enabled.
                ActionKind::Object => (
                    strings::ACT_OBJECT,
                    Action::Object(draft.reason.trim().to_owned()),
                    true,
                ),
                ActionKind::Reply => {
                    let said = draft.reply.clone();
                    let written = !said.trim().is_empty();
                    (strings::ACT_REPLY, Action::Reply(said), written)
                }
            };
            let enabled = idle && ready;
            let mut model = model;
            // The actions that ask for it go with a second click: the first one turns the button into
            // «¿Seguro?», which takes a click only after `CONFIRM_DELAY` (Q-44).
            buttons = buttons.child(if !kind.needs_confirmation() {
                action_button(text, enabled, move || model.write().act(action.clone()))
            } else if confirming == Some(kind) {
                action_button(strings::CONFIRM, enabled, move || {
                    model
                        .write()
                        .confirmed(kind, action.clone(), Instant::now())
                })
            } else {
                action_button(text, enabled, move || {
                    model.write().confirm(kind, Instant::now())
                })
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
                ActionKind::Object => {
                    fields = fields.child(field(
                        strings::OBJECTION_FIELD,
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
            .maybe_child(model.read().refusal().map(|_| {
                line(
                    marked(MARK_ERROR, strings::OBJECTION_NEEDS_REASON),
                    TEXT,
                    palette().peligro,
                )
            }))
            .maybe_child(
                model
                    .read()
                    .acting_here()
                    .then(|| line(strings::ACTING, TEXT, palette().tinta_2)),
            )
    }
}

/// The answer of the last action: what it did, or its error with code and motivo.
fn action_answer(model: &Model) -> Option<Rect> {
    match model.action()? {
        Load::Ready(answer) => Some(rect().child(line(
            strings::action_done(answer.event.as_str(), answer.status.as_str()),
            TEXT,
            palette().tinta,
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
            .child(scroll(
                layout::content_height(height, 0.),
                rect()
                    .width(Size::fill())
                    .spacing(SPACING)
                    .maybe_child(answer)
                    .child(body(load, |message| detail_content(message, kinds))),
            ))
    }
}

/// The icon of a check that is fine (in `--ok-texto`).
pub const MARK_OK: &str = "✓";

/// The icon and the colour of a check of Preparación: ✓, ✗ or ▲ as the states of docs/marca.md.
pub fn check_mark(mark: Mark) -> (&'static str, Rgb) {
    match mark {
        Mark::Ok => (MARK_OK, palette().ok),
        Mark::Fail => (MARK_ERROR, palette().peligro),
        Mark::Warn => (MARK_STALE, palette().ambar),
        Mark::Pending => ("·", palette().tinta_2),
    }
}

/// A check: its icon, name and what was found and, if it is not ✓, how to fix it.
fn check_row(row: &Row) -> Rect {
    let (mark, ink) = check_mark(row.mark);
    rect()
        .width(Size::fill())
        .spacing(2.)
        .child(para(
            marked(mark, &strings::check(row.name, &row.text)),
            TEXT,
            ink,
        ))
        .maybe_child(
            row.how
                .as_deref()
                .filter(|_| row.mark != Mark::Ok)
                .map(|how| para(strings::how(how), TEXT_SMALL, palette().tinta_2)),
        )
}

/// Preparación: each check of the start with its state and how to fix it, and the form of the Repo de datos.
#[derive(PartialEq)]
pub struct PrepView;

impl Component for PrepView {
    fn render(&self) -> impl IntoElement {
        let mut model = use_consume::<State<Model>>();
        let mut remote = use_state({
            let text = model.read().init_remote().to_owned();
            move || text
        });
        let read = model.read();
        let (_, height) = window_size();
        let mut list = rect().width(Size::fill()).spacing(SPACING);
        match read.setup() {
            Load::Ready(report) => {
                for row in &report.rows {
                    list = list.child(check_row(row));
                }
            }
            Load::Idle => {}
            Load::Loading | Load::Failed(_) => {
                list = list.child(line(strings::CHECKING, TEXT, palette().tinta_2));
            }
        }
        let data = match read.repos() {
            Load::Ready(_) => Row {
                name: strings::CHECK_DATA,
                mark: Mark::Ok,
                text: strings::DATA_OK.into(),
                how: None,
            },
            Load::Failed(error) => Row {
                name: strings::CHECK_DATA,
                mark: Mark::Fail,
                text: strings::error_code(error.code()),
                how: Some(strings::DATA_HOW.into()),
            },
            Load::Idle | Load::Loading => Row {
                name: strings::CHECK_DATA,
                mark: Mark::Pending,
                text: strings::CHECKING.into(),
                how: None,
            },
        };
        list = list.child(check_row(&data));
        if let Load::Failed(error) = read.repos() {
            list = list.child(error_box(error));
        }
        if read.program_missing() {
            // Without the program, `init` cannot run either: how to install it instead of the form.
            list = list.child(para(strings::MISSING_HOW, TEXT, palette().tinta));
        } else if matches!(read.repos(), Load::Failed(_)) || !matches!(read.init(), Load::Idle) {
            let value = WritableSetter::new(remote, move |text: String| {
                remote.set(text.clone());
                model.write().set_init_remote(text);
            });
            let running = read.init().is_loading();
            let create = read.init_create();
            let can_init = !running && !read.init_remote().trim().is_empty();
            let init = button(strings::INIT, false, move || model.write().run_init());
            list = list.child(
                rect()
                    .horizontal()
                    .cross_align(Alignment::Center)
                    .spacing(SPACING)
                    .child(
                        Input::new(value)
                            .placeholder(strings::REMOTE_FIELD)
                            .width(Size::px(420.)),
                    )
                    .child(
                        button(
                            if create {
                                strings::CREATE_ON
                            } else {
                                strings::CREATE
                            },
                            create,
                            move || model.write().toggle_init_create(),
                        )
                        .a11y_alt(strings::CREATE),
                    )
                    .child(if can_init { init } else { init.opacity(0.5) }),
            );
        }
        match read.init() {
            Load::Loading => {
                list = list.child(line(strings::INITIALIZING, TEXT, palette().tinta_2))
            }
            Load::Ready(init) => {
                list = list
                    .child(para(
                        marked(
                            MARK_OK,
                            &strings::init_done(&init.data, &init.clone, &init.branch),
                        ),
                        TEXT,
                        palette().ok,
                    ))
                    .child(line(
                        strings::init_flags(init.created, init.stored, init.private),
                        TEXT_SMALL,
                        palette().tinta_2,
                    ))
            }
            Load::Failed(error) => list = list.child(error_box(error)),
            Load::Idle => {}
        }
        let appimage = read.setup().ready().is_some_and(|report| report.appimage);
        if appimage {
            list = list.child(button(strings::ADD_TO_MENU, false, move || {
                model.write().add_to_menu()
            }));
        }
        list = list.maybe_child(read.menu().map(|menu| match menu {
            Ok(file) => para(
                strings::menu_added(&file.display().to_string()),
                TEXT_SMALL,
                palette().ok,
            ),
            Err(error) => para(strings::menu_failed(error), TEXT_SMALL, palette().peligro),
        }));
        let checking = read.setup().is_loading() || read.repos().is_loading();
        rect()
            .width(Size::fill())
            .child(heading(strings::TAB_PREP.to_owned(), false, checking))
            .child(button(strings::RECHECK, false, move || {
                model.write().recheck()
            }))
            .child(scroll(
                layout::content_height(height, layout::ROW_HEIGHT),
                list,
            ))
    }
}

/// The screen when the `gvsd` binary is not found.
pub fn missing(program: &str) -> Rect {
    let screen = rect()
        .expanded()
        .padding(layout::PADDING * 2.)
        .spacing(SPACING * 2.)
        .background(palette().fondo.color())
        .color(palette().tinta.color());
    tokens::fonts(screen, tokens::FUENTE_DATOS)
        .child(line(
            marked(MARK_ERROR, strings::MISSING_TITLE),
            TEXT_TITLE,
            palette().peligro,
        ))
        .child(para(
            strings::missing_program(program),
            TEXT,
            palette().tinta,
        ))
        .child(para(strings::MISSING_HOW, TEXT, palette().tinta))
}

#[cfg(test)]
mod tests {
    use gvsd_client::contract::Repo;

    use super::*;
    use crate::tokens::{AMBAR, CELESTE, DARK, OK, PELIGRO, TEXTO_3, TINTA_2};

    #[test]
    fn every_status_has_its_icon_and_colour() {
        let cases = [
            (Status::Open, "○", TINTA_2),
            (Status::Seen, "◐", TINTA_2),
            (Status::Waiting, "▲", AMBAR),
            (Status::Accepted, "●", CELESTE),
            (Status::Delivered, "✓", OK),
            (Status::Closed, "✓", TEXTO_3),
            (Status::Rejected, "✗", PELIGRO),
            (Status::Withdrawn, "–", TEXTO_3),
            (Status::Published, "◆", TINTA_2),
            (Status::Deferred, "▲", AMBAR),
            (Status::Applied, "✓", OK),
            (Status::Other("parked".into()), "·", TINTA_2),
        ];
        // Every variant of the contract is covered: a new one fails to build the match of `status_mark`.
        assert_eq!(status_values().len(), cases.len() - 1);
        for (status, mark, ink) in cases {
            assert_eq!(status_mark(&status, &DARK), (mark, ink), "{status}");
            // The text is the value of the CLI as it is (Q-43), after the icon.
            assert_eq!(
                status_text(&status, &DARK).0,
                format!("{mark} {}", status.as_str())
            );
        }
    }

    #[test]
    fn the_filters_offer_every_value_of_the_contract() {
        assert_eq!(
            channel_values(),
            ["request", "notice", "announcement", "change", "proposal"]
        );
        assert_eq!(status_values().len(), Status::VALUES.len());
        assert!(status_values().contains(&"published".to_owned()));
        assert!(status_values().contains(&"deferred".to_owned()));
        assert!(status_values().contains(&"applied".to_owned()));
    }

    #[test]
    fn a_repo_shows_by_its_short_name() {
        let repos = Repos {
            kind: "gvsd.repos/1".into(),
            repos: vec![Repo {
                kind: "gvsd.repo/1".into(),
                repo: "zeldris/galivelop-artifacts".into(),
                short: "gart".into(),
                added: String::new(),
                subscriptions: Vec::new(),
            }],
            stale: false,
            synced: None,
        };
        assert_eq!(
            repo_short("zeldris/galivelop-artifacts", Some(&repos)),
            "gart"
        );
    }
}
