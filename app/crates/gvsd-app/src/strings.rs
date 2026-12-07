//! Every text the person reads (Q-41: Spanish only for now, kept here to translate later).
//!
//! The values that come from `gvsd` (status, Canal, events, ids) are shown as the CLI writes them.

/// The name of the app, the title of its window.
pub const APP_NAME: &str = "GVSDealer";

/// Shown while no Repo is chosen.
pub const NO_REPO: &str = "Sin Repo elegido";

// Navigation.
pub const TAB_REPOS: &str = "Repos";
pub const TAB_INBOX: &str = "Buzón";
pub const TAB_MESSAGES: &str = "Mensajes";
pub const RELOAD: &str = "Recargar";
pub const BACK: &str = "Volver";

// States of a view.
pub const LOADING: &str = "Cargando…";
pub const STALE: &str = "sin actualizar";
pub const EMPTY: &str = "No hay nada que enseñar";

/// The heading of the Buzón of `repo`.
pub fn inbox_of(repo: &str) -> String {
    format!("Buzón de {repo}")
}

/// The Repo que actúa, in the bar.
pub fn acting(repo: &str) -> String {
    format!("Repo que actúa: {repo}")
}

/// The name of the row of `repo` in the Repos view.
pub fn choose_repo(repo: &str) -> String {
    format!("Elegir {repo}")
}

/// The name of the row of a message, to open its detail.
pub fn open_message(short: &str) -> String {
    format!("Abrir {short}")
}

/// When the choice of Repo could not be saved.
pub fn not_remembered(error: &str) -> String {
    format!("No se pudo recordar el Repo elegido: {error}")
}

/// Subscriptions of a Repo.
pub fn subscriptions(list: &[String]) -> String {
    if list.is_empty() {
        "sin Suscripciones".to_owned()
    } else {
        format!("Suscripciones: {}", list.join(", "))
    }
}

// The columns of the Buzón and the list.
pub const COL_SHORT: &str = "Id";
pub const COL_CHANNEL: &str = "Canal";
pub const COL_FROM: &str = "Origen";
pub const COL_TO: &str = "Destino";
pub const COL_TITLE: &str = "Título";
pub const COL_STATUS: &str = "Estado";
pub const COL_ACTION: &str = "Acción pendiente";

// Filters of the list.
pub const FILTER_ANY: &str = "todos";
pub fn filter_channel(value: &str) -> String {
    format!("Canal: {value}")
}
pub fn filter_status(value: &str) -> String {
    format!("Estado: {value}")
}
pub fn filter_from(value: &str) -> String {
    format!("Origen: {value}")
}
pub fn filter_to(value: &str) -> String {
    format!("Destino: {value}")
}
pub const SHOW_CLOSED: &str = "Ver también los cerrados";
pub const HIDE_CLOSED: &str = "Ocultar los cerrados";

// The detail.
pub const BODY: &str = "Cuerpo";
pub const NO_BODY: &str = "Sin cuerpo";
pub const DELIVERY: &str = "Entrega";
pub const WAIT: &str = "Espera de versión";
pub const THREAD: &str = "Hilo";
pub const NO_THREAD: &str = "Sin mensajes en el Hilo";
pub const EVENTS: &str = "Eventos";
pub const APPLIED: &str = "aplicado";

// Actions of the person, in the detail.
pub const ACTIONS: &str = "Acciones";
pub const ACT_ACK: &str = "Dar Acuse";
pub const ACT_ACCEPT: &str = "Aceptar";
pub const ACT_REJECT: &str = "Rechazar";
pub const ACT_CLOSE: &str = "Cerrar";
pub const ACT_WITHDRAW: &str = "Retirar";
pub const ACT_REPLY: &str = "Responder";
/// The second click asked by Retirar, Rechazar and Cerrar: the button says this until it goes.
pub const CONFIRM: &str = "¿Seguro?";
/// The field of the motivo of a Rechazo (optional).
pub const REASON_FIELD: &str = "Motivo del Rechazo (opcional)";
/// The field of the text of a respuesta.
pub const REPLY_FIELD: &str = "Texto de la respuesta";
pub const ACTING: &str = "Enviando la acción…";

/// The answer of an action that went through: its event and the status after it, as the CLI writes them.
pub fn action_done(event: &str, status: &str) -> String {
    format!("Hecho: {event} → {status}")
}

pub fn ignored(reason: Option<&str>) -> String {
    match reason {
        Some(reason) => format!("ignorado: {reason}"),
        None => "ignorado".to_owned(),
    }
}

pub fn route(from: &str, to: Option<&str>) -> String {
    match to {
        Some(to) => format!("Origen {from} → Destino {to}"),
        None => format!("Origen {from}"),
    }
}

pub fn dates(created: &str, updated: &str) -> String {
    format!("Creado {created} · actualizado {updated}")
}

pub fn version(version: &str) -> String {
    format!("Versión {version}")
}

pub fn delivery(commit: Option<&str>, version: Option<&str>, file: Option<&str>) -> String {
    let parts: Vec<String> = [("commit", commit), ("versión", version), ("archivo", file)]
        .into_iter()
        .filter_map(|(name, value)| value.map(|value| format!("{name} {value}")))
        .collect();
    parts.join(" · ")
}

pub fn wait(repo: &str, version: &str, met: bool) -> String {
    let state = if met { "cumplida" } else { "pendiente" };
    format!("{repo} ≥ {version}: {state}")
}

// Errors.
pub fn error_code(code: &str) -> String {
    format!("Error {code}")
}
pub fn error_reason(reason: &str) -> String {
    format!("Motivo: {reason}")
}
pub fn error_stderr(stderr: &str) -> String {
    format!("Salida de error: {stderr}")
}

// The binary missing.
pub const MISSING_TITLE: &str = "No se encuentra gvsd";
pub fn missing_program(program: &str) -> String {
    format!("La app no encuentra el programa «{program}».")
}
pub const MISSING_HOW: &str = "Instálalo con «python3 -m pip install --user \
     git+https://github.com/Zeldris/galivelop-shared-dealer» (queda en ~/.local/bin, que tiene que estar en el PATH) y \
     vuelve a abrir la app, o indica la ruta del programa en la variable GVSD_BIN.";
