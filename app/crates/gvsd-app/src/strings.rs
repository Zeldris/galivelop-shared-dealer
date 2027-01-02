//! Every text the person reads (Q-41: Spanish only for now, kept here to translate later).
//!
//! The values that come from `gvsd` (status, Canal, events, ids) are shown as the CLI writes them.

use gvsd_client::contract::Channel;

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

/// When the choice of Repo or of theme could not be saved.
pub fn not_remembered(error: &str) -> String {
    format!("No se pudo recordar lo elegido (Repo o tema): {error}")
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
pub const PIECES: &str = "Piezas";
pub const DELIVERY: &str = "Entrega";
pub const RETURNS: &str = "Devoluciones";
pub const WAIT: &str = "Espera de versión";
pub const WAIT_MESSAGE: &str = "Espera de mensaje";
/// A wait of a shape this app does not know.
pub const WAIT_OTHER: &str = "Espera";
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
pub const ACT_AGREE: &str = "Conforme";
pub const ACT_OBJECT: &str = "Objetar";
/// The field of the motivo of a Conformidad (optional) or an Objeción (required).
pub const OBJECTION_FIELD: &str = "Motivo (obligatorio para Objetar)";
/// Why an Objeción with no motivo is not sent.
pub const OBJECTION_NEEDS_REASON: &str = "Escribe el motivo de la Objeción para poder objetar.";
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

// The detail of a Consulta and of a Propuesta (v0.7).
pub const ANSWER: &str = "Respuesta";
pub const SCOPE: &str = "Alcance";
pub const PROPOSAL: &str = "Propuesta";

/// The scope of a Consulta: its paths, the commit they are read at and the deadline.
pub fn scope(paths: &[String], commit: Option<&str>, deadline: Option<&str>) -> Vec<String> {
    let mut lines = Vec::new();
    if !paths.is_empty() {
        lines.push(format!("Rutas: {}", paths.join(", ")));
    }
    if let Some(commit) = commit {
        lines.push(format!("Commit {commit}"));
    }
    if let Some(deadline) = deadline {
        lines.push(format!("Plazo {deadline}"));
    }
    lines
}

/// What a Propuesta says besides its body: the repos it touches, its commit, the reason it was rejected or
/// deferred and the version that applied it.
pub fn proposal(
    repos: &[String],
    commit: Option<&str>,
    reason: Option<&str>,
    applied_version: Option<&str>,
) -> Vec<String> {
    let mut lines = Vec::new();
    if !repos.is_empty() {
        lines.push(format!("Repos afectados: {}", repos.join(", ")));
    }
    if let Some(commit) = commit {
        lines.push(format!("Commit {commit}"));
    }
    if let Some(reason) = reason {
        lines.push(format!("Motivo: {reason}"));
    }
    if let Some(version) = applied_version {
        lines.push(format!("Aplicada en la versión {version}"));
    }
    lines
}

// The detail of a change of contract (v0.6).
pub const CONTRACT: &str = "Contrato";
pub const CONSUMERS: &str = "Consumidores";

/// The two identifiers of the contract and whether the change breaks it.
pub fn contract_change(current: &str, next: &str, breaking: bool) -> String {
    let breaks = if breaking { "rompe" } else { "no rompe" };
    format!("{current} → {next} · {breaks}")
}

/// The commit of the draft of the new contract and its schema.
pub fn draft(commit: &str, schema: &str) -> String {
    format!("Borrador: commit {commit} · esquema {schema}")
}

/// The publication: when, and as a commit or a version.
pub fn published(commit: Option<&str>, version: Option<&str>, at: &str) -> String {
    let what = delivery(commit, version, None);
    if what.is_empty() {
        format!("Publicado {at}")
    } else {
        format!("Publicado {at} · {what}")
    }
}

/// The Consumers that had not answered, or objected, when it was published.
pub fn published_without(repos: &[String]) -> String {
    format!("Sin responder al publicar: {}", repos.join(", "))
}
pub fn published_despite(repos: &[String]) -> String {
    format!("Con Objeción al publicar: {}", repos.join(", "))
}
pub fn published_reason(reason: &str) -> String {
    format!("Motivo de publicar: {reason}")
}

pub fn closed(at: &str, reason: &str) -> String {
    format!("Cerrado {at}: {reason}")
}

/// A Consumer: its Repo and its response as the CLI writes it.
pub fn consumer(repo: &str) -> String {
    repo.to_owned()
}
pub fn consumer_reason(reason: &str) -> String {
    format!("Motivo: {reason}")
}
pub fn objection_answered(answered: bool) -> &'static str {
    if answered {
        "Objeción contestada por el Dueño"
    } else {
        "Objeción sin contestar"
    }
}
/// How a Consumer adapted: by commit, by version or by dropping the contract. They exclude each other: the CLI
/// writes `dropped` or one target (`gvsd/cli.py`, `adapt`: `{"dropped": True}` or `change.target`).
pub fn adapted(commit: Option<&str>, version: Option<&str>, dropped: bool, at: &str) -> String {
    let how = if dropped {
        "dejó de usarlo".to_owned()
    } else {
        match (commit, version) {
            (None, None) => String::new(),
            _ => delivery(commit, version, None),
        }
    };
    if how.is_empty() {
        format!("Adaptado {at}")
    } else {
        format!("Adaptado {at} · {how}")
    }
}

/// A Pieza: its key and what it is.
pub fn piece(key: &str, description: &str) -> String {
    format!("{key} · {description}")
}

/// What a Pieza says of its look: format, measures and path, each only if it has it. `None` when it has none.
pub fn piece_details(
    format: Option<&str>,
    width: Option<u64>,
    height: Option<u64>,
    path: Option<&str>,
) -> Option<String> {
    let measures = match (width, height) {
        (Some(width), Some(height)) => Some(format!("{width} × {height} px")),
        (Some(width), None) => Some(format!("ancho {width} px")),
        (None, Some(height)) => Some(format!("alto {height} px")),
        (None, None) => None,
    };
    let parts: Vec<String> = [
        format.map(|format| format!("formato {format}")),
        measures,
        path.map(|path| format!("ruta {path}")),
    ]
    .into_iter()
    .flatten()
    .collect();
    (!parts.is_empty()).then(|| parts.join(" · "))
}

/// How many files the current Entrega has.
pub fn files_count(count: usize) -> String {
    match count {
        1 => "1 archivo".to_owned(),
        count => format!("{count} archivos"),
    }
}

/// A size in bytes in readable units (1 KB = 1024 B), with a decimal comma and no decimal when it is whole.
pub fn size(bytes: u64) -> String {
    const UNITS: [&str; 4] = ["KB", "MB", "GB", "TB"];
    if bytes < 1024 {
        return format!("{bytes} B");
    }
    let mut value = bytes as f64 / 1024.;
    let mut unit = 0;
    // Rounded to a tenth, 1023,96 KB is 1024 KB: it has to read as the next unit.
    while (value * 10.).round() >= 10240. && unit + 1 < UNITS.len() {
        value /= 1024.;
        unit += 1;
    }
    let tenths = (value * 10.).round() as u64;
    if tenths.is_multiple_of(10) {
        format!("{} {}", tenths / 10, UNITS[unit])
    } else {
        format!("{},{} {}", tenths / 10, tenths % 10, UNITS[unit])
    }
}

/// What a file of the Entrega says under its path: size, its Pieza and whether it is a Candidata.
pub fn file_details(bytes: u64, piece: Option<&str>, candidate: bool) -> String {
    let mut text = size(bytes);
    if let Some(piece) = piece {
        text.push_str(&format!(" · Pieza {piece}"));
    }
    if candidate {
        text.push_str(" · Candidata");
    }
    text
}

/// Who gave an Entrega back and when, like the head of a reply of the Hilo.
pub fn giving_back(repo: &str, actor: &str, at: &str) -> String {
    format!("{repo} · {actor} · {at}")
}

pub fn wait(repo: &str, version: &str, met: bool) -> String {
    format!("{repo} ≥ {version}: {}", wait_state(met, false))
}

/// A message wait; `short` is `None` when the reader cannot see the message waited for.
pub fn message_wait(short: Option<&str>, met: bool, fell: bool) -> String {
    let message = short.unwrap_or("Un mensaje que no puedes ver");
    format!("{message}: {}", wait_state(met, fell))
}

pub fn other_wait(met: bool, fell: bool) -> String {
    format!("Condición {}", wait_state(met, fell))
}

fn wait_state(met: bool, fell: bool) -> &'static str {
    match (fell, met) {
        (true, _) => "caída",
        (false, true) => "cumplida",
        (false, false) => "pendiente",
    }
}

/// Who wrote an event: the person's email (if the event has one) and how.
pub fn actor(kind: &str, via: &str, email: Option<&str>) -> String {
    match email {
        Some(email) => format!("{email} · {kind} ({via})"),
        None => format!("{kind} ({via})"),
    }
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

// Preparación (h6-instalador.md §Vista Preparación).
pub const TAB_PREP: &str = "Preparación";
pub const RECHECK: &str = "Volver a comprobar";
pub const CHECKING: &str = "Comprobando…";
pub const CHECK_PYTHON: &str = "Python 3.10 o más";
pub const CHECK_GIT: &str = "git";
pub const CHECK_CLI: &str = "CLI copiada";
pub const CHECK_PATH: &str = "gvsd en el PATH";
pub const CHECK_DATA: &str = "Repo de datos";

/// A check as it shows: its name and what was found.
pub fn check(name: &str, text: &str) -> String {
    format!("{name}: {text}")
}
/// How to fix a check.
pub fn how(text: &str) -> String {
    format!("Cómo arreglarlo: {text}")
}

pub fn python_found(version: &str, executable: &str) -> String {
    format!("Python {version} ({executable})")
}
pub fn python_too_old(version: &str) -> String {
    format!("Python {version}: hace falta 3.10 o más")
}
pub const PYTHON_MISSING: &str = "no se encuentra";
/// How to install Python on Windows or Linux.
pub fn python_how(windows: bool) -> &'static str {
    if windows {
        "«winget install Python.Python.3.13» o el instalador de python.org, y vuelve a abrir la app"
    } else {
        "instálalo con el gestor de paquetes del sistema y vuelve a comprobar"
    }
}
pub const GIT_MISSING: &str = "no se encuentra";
pub fn git_how(windows: bool) -> &'static str {
    if windows {
        "«winget install Git.Git» y vuelve a abrir la app"
    } else {
        "instálalo con el gestor de paquetes del sistema y vuelve a comprobar"
    }
}

pub fn uses_bin(bin: &str) -> String {
    format!("usa GVSD_BIN: {bin}")
}
pub fn bin_missing(bin: &str) -> String {
    format!("GVSD_BIN apunta a «{bin}», que no se encuentra")
}
pub fn cli_copied(dir: &str) -> String {
    format!("en {dir}")
}
pub fn cli_leftovers(warnings: &[String]) -> String {
    format!(
        "no se pudieron borrar restos de otras versiones:\n{}",
        warnings.join("\n")
    )
}
pub const NO_BUNDLED_CLI: &str = "este binario no lleva la CLI";
pub fn cli_failed(error: &str) -> String {
    format!("no se pudo copiar: {error}")
}
pub fn uses_path_gvsd(path: &str) -> String {
    format!("la app usa el gvsd del PATH: {path}")
}

pub const LAUNCHER_OK: &str = "el lanzador de la app es el primero del PATH";
pub fn ahead_on_path(path: &str) -> String {
    format!("otro lanzador de la app va antes en el PATH: {path}")
}
pub const SHADOWED_HOW: &str =
    "los agentes usan ese; quítalo o pon la carpeta de este delante en el PATH";
pub fn foreign(path: &str, version: Option<&str>) -> String {
    match version {
        Some(version) => {
            format!("hay otro gvsd ({version}) en {path}: la app no lo toca ni lo usa")
        }
        None => format!("hay otro gvsd en {path}: la app no lo toca ni lo usa"),
    }
}
pub const FOREIGN_HOW: &str = "los agentes usan ese; quítalo si quieres que usen el de la app";
pub fn not_on_path(dir: &str) -> String {
    format!("la carpeta {dir} no está en el PATH")
}
pub fn add_to_path(line: &str) -> String {
    format!("añade a tu ~/.bashrc la línea «{line}» y abre una terminal nueva")
}
pub const NEW_TERMINALS: &str = "la carpeta se ha añadido al PATH del usuario: solo la ven las terminales que abras a partir de ahora";
pub fn user_path_failed(error: &str) -> String {
    format!("no se pudo añadir al PATH del usuario: {error}")
}
pub fn launcher_failed(error: &str) -> String {
    format!("no se pudo escribir el lanzador: {error}")
}
pub const NO_LAUNCHER: &str = "sin lanzador: no hay copia de la CLI";

// The Repo de datos.
pub const DATA_OK: &str = "responde";
pub const DATA_HOW: &str = "indica su remoto abajo y pulsa «Preparar el Repo de datos»";
pub const REMOTE_FIELD: &str = "Remoto (owner/nombre, URL o ruta)";
pub const CREATE: &str = "Crearlo si no existe";
pub const CREATE_ON: &str = "✓ Crearlo si no existe";
pub const INIT: &str = "Preparar el Repo de datos";
pub const INITIALIZING: &str = "Preparando el Repo de datos…";
pub fn init_done(data: &str, clone: &str, branch: &str) -> String {
    format!("Repo de datos listo: {data} → {clone} (rama {branch})")
}
pub fn init_flags(created: bool, stored: bool, private: Option<bool>) -> String {
    let created = if created {
        "marcado ahora"
    } else {
        "ya estaba marcado"
    };
    let stored = if stored {
        "remoto guardado"
    } else {
        "remoto no guardado"
    };
    let private = match private {
        Some(true) => "privado",
        Some(false) => "público",
        None => "privacidad sin comprobar",
    };
    format!("{created} · {stored} · {private}")
}

// «Añadir al menú» (AppImage).
pub const ADD_TO_MENU: &str = "Añadir al menú";
pub fn menu_added(file: &str) -> String {
    format!("Añadida al menú: {file}. Si mueves la AppImage, vuelve a pulsarlo.")
}
pub fn menu_failed(error: &str) -> String {
    format!("No se pudo añadir al menú: {error}")
}
pub const NOT_APPIMAGE: &str = "la app no corre como AppImage";

// Notificación of the Vigía (Q-85).

/// The title of the Notificación for `count` news in the Buzón of any Repo.
pub fn notification_title(count: usize) -> String {
    match count {
        1 => "Novedad en el Buzón".to_string(),
        n => format!("{n} novedades en el Buzón"),
    }
}

/// The name of a Canal, as the Notificación says it; an unknown one is named as the wire says it.
pub fn channel_name(channel: &Channel) -> String {
    match channel {
        Channel::Request => "Petición".to_string(),
        Channel::Notice => "Aviso".to_string(),
        Channel::Announcement => "Anuncio".to_string(),
        Channel::Change => "Cambio de contrato".to_string(),
        Channel::Proposal => "Propuesta".to_string(),
        Channel::Other(other) => other.clone(),
    }
}

/// A line of the Notificación: the Canal, the Origen and the title of a message.
pub fn notification_line(channel: &Channel, from: &str, title: &str) -> String {
    format!("{} de {from}: {title}", channel_name(channel))
}

/// The last line of the Notificación when there are more messages than lines.
pub fn notification_more(count: usize) -> String {
    format!("y {count} más")
}

// The log of the Vigía (`vigia.log` in the folder of the app).
pub fn vigia_started(pid: u32, minutes: u32) -> String {
    format!("Vigía en marcha (pid {pid}, cada {minutes} min)")
}
pub const VIGIA_OFF: &str = "Vigía parado: apagado en Ajustes";
pub const VIGIA_SIGNAL: &str = "Vigía parado: el sistema pidió terminar";
pub const VIGIA_REPLACED: &str = "Vigía parado: lo sustituye otro más nuevo";
pub const VIGIA_NO_FOLDER: &str = "Vigía parado: el sistema no da carpeta de configuración";
pub fn vigia_lock_failed(error: &str) -> String {
    format!("Vigía parado: no se pudo tomar el cerrojo: {error}")
}
pub fn vigia_inboxes_failed(error: &str) -> String {
    format!("No se pudieron leer los Buzones: {error}")
}
pub fn vigia_gvsd_outdated(error: &str) -> String {
    format!("hay que actualizar gvsd, este no conoce `inbox --all`: {error}")
}
pub fn vigia_notified(title: &str, body: &str) -> String {
    format!("Notificación: {title} · {}", body.replace('\n', " · "))
}
pub fn vigia_notify_failed(error: &str) -> String {
    format!("No se pudo enseñar la Notificación: {error}")
}
pub fn update_check_failed(error: &str) -> String {
    format!("No se pudo comprobar si hay versión nueva: {error}")
}
pub fn update_title(version: &str) -> String {
    format!("Versión {version} disponible")
}
pub const UPDATE_BODY: &str = "Abre la app y pulsa Actualizar para instalarla.";
pub fn vigia_save_failed(error: &str) -> String {
    format!("No se pudo guardar lo notificado: {error}")
}

// The registration of the Vigía at login (`autostart.rs`); only logged, never shown.
pub fn autostart_failed(error: &str) -> String {
    format!("No se pudo registrar el Vigía al iniciar sesión: {error}")
}

// Ajustes: the theme and the Vigía.
pub const TAB_SETTINGS: &str = "Ajustes";
pub const THEME_TITLE: &str = "Tema";
pub const THEME_SYSTEM: &str = "Sistema";
pub const THEME_LIGHT: &str = "Claro";
pub const THEME_DARK: &str = "Oscuro";
pub const VIGIA_TITLE: &str = "Vigía";
pub const VIGIA_HELP: &str =
    "Mira tus Buzones en segundo plano y avisa con una Notificación del sistema.";
pub const VIGIA_ON_LABEL: &str = "Vigía: activado";
pub const VIGIA_OFF_LABEL: &str = "Vigía: apagado";
pub const VIGIA_EVERY: &str = "Cada";
pub const VIGIA_LESS: &str = "−";
pub const VIGIA_MORE: &str = "+";
pub const VIGIA_LESS_ALT: &str = "Mirar con menos frecuencia";
pub const VIGIA_MORE_ALT: &str = "Mirar con más frecuencia";
pub fn vigia_minutes(minutes: u32) -> String {
    format!("{minutes} min")
}
pub fn vigia_settings_failed(error: &str) -> String {
    format!("No se pudieron guardar los ajustes del Vigía: {error}")
}
pub fn vigia_register_failed(error: &str) -> String {
    format!("Guardado, pero no se pudo cambiar el inicio con la sesión: {error}")
}

// New version (VER-1).
pub const UPDATE_BUTTON: &str = "Actualizar";
pub const UPDATE_RETRY: &str = "Reintentar";
pub const UPDATE_DOWNLOADING: &str = "Descargando y comprobando la versión nueva…";
pub const UPDATE_RESTARTING: &str = "Actualizado: la app se reinicia.";
pub const UPDATE_OPENED: &str = "Descargada y comprobada: sigue el instalador del sistema.";

/// The notice of a new version.
pub fn update_available(version: &str) -> String {
    format!("Hay una versión nueva: {version}")
}

/// When the download or its check failed; nothing was changed.
pub fn update_failed(error: &str) -> String {
    format!("No se pudo actualizar (no se ha cambiado nada): {error}")
}

#[cfg(test)]
mod actor_tests {
    use super::actor;

    #[test]
    fn the_actor_shows_the_email_when_the_event_has_one() {
        assert_eq!(
            actor("human", "cli", Some("ana@example.org")),
            "ana@example.org · human (cli)"
        );
        assert_eq!(actor("agent", "gvsd-app", None), "agent (gvsd-app)");
    }
}

#[cfg(test)]
mod delivery_tests {
    use super::{file_details, files_count, piece_details, size};

    #[test]
    fn a_size_reads_in_the_unit_that_fits() {
        for (bytes, shown) in [
            (0, "0 B"),
            (1023, "1023 B"),
            (1024, "1 KB"),
            (1536, "1,5 KB"),
            (2048, "2 KB"),
            (1_048_575, "1 MB"),
            (5 * 1024 * 1024, "5 MB"),
            (3 * 1024 * 1024 * 1024 + 512 * 1024 * 1024, "3,5 GB"),
            (9_007_199_254_740_991, "8192 TB"),
        ] {
            assert_eq!(size(bytes), shown, "{bytes}");
        }
    }

    #[test]
    fn a_file_says_its_pieza_and_whether_it_is_a_candidata() {
        assert_eq!(file_details(6, None, false), "6 B");
        assert_eq!(file_details(6, Some("73"), false), "6 B · Pieza 73");
        assert_eq!(
            file_details(2048, Some("74"), true),
            "2 KB · Pieza 74 · Candidata"
        );
    }

    #[test]
    fn the_files_are_counted_in_singular_and_plural() {
        assert_eq!(files_count(1), "1 archivo");
        assert_eq!(files_count(2), "2 archivos");
        assert_eq!(files_count(93), "93 archivos");
    }

    #[test]
    fn a_pieza_shows_only_what_it_has() {
        assert_eq!(piece_details(None, None, None, None), None);
        assert_eq!(
            piece_details(Some("png"), Some(512), Some(512), Some("a/b.png")).as_deref(),
            Some("formato png · 512 × 512 px · ruta a/b.png")
        );
        assert_eq!(
            piece_details(None, Some(1920), None, None).as_deref(),
            Some("ancho 1920 px")
        );
        assert_eq!(
            piece_details(None, None, Some(600), None).as_deref(),
            Some("alto 600 px")
        );
        assert_eq!(
            piece_details(None, None, None, Some("x")).as_deref(),
            Some("ruta x")
        );
    }
}
