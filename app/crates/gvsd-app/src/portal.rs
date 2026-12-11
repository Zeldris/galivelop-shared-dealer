//! The theme of the system on Linux, where winit gives none: the `color-scheme` of the XDG desktop portal, at start
//! and while the app runs. Without a preference, a portal or D-Bus, dark.
use std::future::poll_fn;
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::task::{Poll, Waker};

use freya::prelude::*;
use mundy::{ColorScheme, Interest, Preferences};

/// The last answer of the portal, from the thread that listens to it to the window that waits for it (one only).
#[derive(Clone, Default)]
pub struct Portal(Arc<Mutex<Inbox>>);

#[derive(Default)]
struct Inbox {
    latest: Option<ColorScheme>,
    /// Whether the window has not taken `latest` yet.
    unread: bool,
    waiting: Option<Waker>,
}

impl Portal {
    /// Listens to the portal from a thread of `mundy`, so the start does not wait for it. An error there is an answer
    /// of «no preference».
    pub fn watch() -> Self {
        let portal = Self::default();
        let inbox = portal.clone();
        let subscription = Preferences::subscribe(Interest::ColorScheme, move |preferences| {
            inbox.set(preferences.color_scheme);
        });
        // Dropping it would end the listening, which lasts as long as the process.
        std::mem::forget(subscription);
        portal
    }

    /// Takes an answer of the portal and wakes the window.
    pub fn set(&self, scheme: ColorScheme) {
        let waiting = {
            let mut inbox = self.inbox();
            inbox.latest = Some(scheme);
            inbox.unread = true;
            inbox.waiting.take()
        };
        if let Some(waker) = waiting {
            waker.wake();
        }
    }

    /// The last answer, if there is one yet.
    pub fn latest(&self) -> Option<ColorScheme> {
        self.inbox().latest
    }

    /// The next answer the window has not taken.
    async fn next(&self) -> ColorScheme {
        poll_fn(|context| {
            let mut inbox = self.inbox();
            match inbox.latest {
                Some(scheme) if inbox.unread => {
                    inbox.unread = false;
                    Poll::Ready(scheme)
                }
                _ => {
                    inbox.waiting = Some(context.waker().clone());
                    Poll::Pending
                }
            }
        })
        .await
    }

    fn inbox(&self) -> MutexGuard<'_, Inbox> {
        self.0.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

/// The theme a value of the portal asks for; `None` without a preference.
pub fn portal_theme(scheme: ColorScheme) -> Option<PreferredTheme> {
    match scheme {
        ColorScheme::Light => Some(PreferredTheme::Light),
        ColorScheme::Dark => Some(PreferredTheme::Dark),
        ColorScheme::NoPreference => None,
    }
}

/// `app` with the theme of the window taken from `portal`. Freya starts it as «light» when winit gives none, so it is
/// set to dark until the portal answers. It goes inside [`crate::themed`] told that there is a theme.
pub fn followed<E: IntoElement>(
    portal: Portal,
    app: impl Fn() -> E + 'static,
) -> impl Fn() -> Element + 'static {
    move || {
        use_hook(|| {
            let portal = portal.clone();
            let mut theme = Platform::get().current_window().preferred_theme;
            theme.set(PreferredTheme::Dark);
            spawn(async move {
                loop {
                    let scheme = portal.next().await;
                    theme.set(portal_theme(scheme).unwrap_or(PreferredTheme::Dark));
                }
            });
        });
        app().into_element()
    }
}
