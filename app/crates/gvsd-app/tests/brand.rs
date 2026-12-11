//! The brand of docs/marca.md: colours only in `src/tokens.rs`, and no rounded corners, blur, gradients or shadows.
use std::path::{Path, PathBuf};

use freya::engine::prelude::{FontMgr, SkData};
use gvsd_app::tokens::{DARK, FONTS, FUENTE_DATOS, FUENTE_TEXTO, LIGHT, chamfer};

#[test]
fn the_chamfer_is_the_same_fill_on_every_render() {
    for palette in [&DARK, &LIGHT] {
        for on in [false, true] {
            assert_eq!(chamfer(palette, on), chamfer(palette, on), "{on}");
        }
        assert_ne!(chamfer(palette, false), chamfer(palette, true));
    }
    assert_ne!(chamfer(&DARK, false), chamfer(&LIGHT, false));
}

/// The patterns that are not allowed outside `tokens.rs`.
const FORBIDDEN: [&str; 7] = [
    "Color::from_rgb",
    "Color::from_argb",
    "Color::new",
    "corner_radius",
    "blur",
    "gradient",
    "shadow",
];

fn rust_files(dir: &Path, found: &mut Vec<PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_dir() {
            rust_files(&path, found);
        } else if path.extension().is_some_and(|ext| ext == "rs") {
            found.push(path);
        }
    }
}

/// Whether `line` has a hex colour literal: a quote, `#`, 3, 4, 6 or 8 hex digits and a quote.
fn hex_colour(line: &str) -> bool {
    line.match_indices("\"#").any(|(at, _)| {
        let rest = &line[at + 2..];
        let digits = rest.chars().take_while(char::is_ascii_hexdigit).count();
        matches!(digits, 3 | 4 | 6 | 8) && rest[digits..].starts_with('"')
    })
}

/// Whether `line` names a colour constant of Freya (`Color::WHITE`, `Color::TRANSPARENT`).
fn named_colour(line: &str) -> bool {
    line.match_indices("Color::").any(|(at, found)| {
        let mut rest = line[at + found.len()..].chars();
        matches!((rest.next(), rest.next()), (Some(a), Some(b))
            if a.is_ascii_uppercase() && (b.is_ascii_uppercase() || b == '_'))
    })
}

#[test]
fn the_named_colour_check_finds_them() {
    for name in ["WHITE", "BLACK", "TRANSPARENT", "DARK_GRAY"] {
        assert!(
            named_colour(&format!(".background(Color::{name})")),
            "{name}"
        );
    }
    assert!(!named_colour("Fill::Color(Color::from(rgb))"));
    assert!(!named_colour("Color::default()"));
    assert!(!named_colour("StatusColor::Waiting"));
}

#[test]
fn the_hex_literal_check_finds_them() {
    assert!(hex_colour(r##"let c = "#a1b2c3";"##));
    assert!(hex_colour(r##"("#fff")"##));
    assert!(!hex_colour(r##""#[test]""##));
    assert!(!hex_colour("no colour here"));
}

#[test]
fn colours_live_only_in_the_tokens() {
    let crates = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let mut files = Vec::new();
    for entry in std::fs::read_dir(&crates).expect("the crates").flatten() {
        rust_files(&entry.path().join("src"), &mut files);
        rust_files(&entry.path().join("tests"), &mut files);
    }
    let me = PathBuf::from(file!());
    let mut found = Vec::new();
    for file in &files {
        let name = file.file_name().and_then(|name| name.to_str());
        let is_me = file.ends_with(me.file_name().expect("a name"))
            && file
                .parent()
                .is_some_and(|dir| dir.ends_with("gvsd-app/tests"));
        if name == Some("tokens.rs") || is_me {
            continue;
        }
        let text = std::fs::read_to_string(file).expect("a source");
        for (number, line) in text.lines().enumerate() {
            let bad = FORBIDDEN.iter().find(|pattern| line.contains(*pattern));
            if bad.is_some() || hex_colour(line) || named_colour(line) {
                found.push(format!(
                    "{}:{}: {}",
                    file.display(),
                    number + 1,
                    line.trim()
                ));
            }
        }
    }
    assert!(files.len() > 5, "too few sources: {files:?}");
    assert!(found.is_empty(), "outside tokens.rs:\n{}", found.join("\n"));
}

/// Each embedded file is the font of the family the app asks for first (docs/marca.md, «Tipografía»).
#[test]
fn the_embedded_fonts_are_the_ones_asked_by_name() {
    let manager = FontMgr::default();
    let families: Vec<(&str, String)> = FONTS
        .iter()
        .map(|(name, data)| {
            let typeface = manager
                .new_from_data(SkData::new_copy(data), None)
                .unwrap_or_else(|| panic!("{name} is not a font"));
            (*name, typeface.family_name())
        })
        .collect();
    assert_eq!(
        families,
        [FUENTE_DATOS[0], FUENTE_TEXTO[0]].map(|name| (name, name.to_owned()))
    );
}
