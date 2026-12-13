//! The tokens of the brand (`docs/marca.md`): the only place with colour values. Two themes, dark and light;
//! each colour says where it comes from (Portal, GVTerm via the ADE, or this app).
use freya::engine::prelude::{ClipOp, Paint, PaintStyle, PathBuilder, SkRect};
use freya::prelude::{
    Color, Fill, FillRenderContext, Platform, PreferredTheme, RenderCallback, RenderTarget, State,
    TextStyleExt, try_consume_context,
};

use crate::model::Model;

/// A colour of the brand, as its red, green and blue.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Rgb(pub u8, pub u8, pub u8);

impl Rgb {
    /// The colour for Freya.
    pub const fn color(self) -> Color {
        Color::from_rgb(self.0, self.1, self.2)
    }

    /// The relative luminance of WCAG 2.
    pub fn luminance(self) -> f64 {
        let channel = |value: u8| {
            let c = f64::from(value) / 255.;
            if c <= 0.04045 {
                c / 12.92
            } else {
                ((c + 0.055) / 1.055).powf(2.4)
            }
        };
        0.2126 * channel(self.0) + 0.7152 * channel(self.1) + 0.0722 * channel(self.2)
    }
}

/// The contrast ratio of WCAG 2 between two colours (1 to 21).
pub fn contrast(a: Rgb, b: Rgb) -> f64 {
    let (la, lb) = (a.luminance(), b.luminance());
    (la.max(lb) + 0.05) / (la.min(lb) + 0.05)
}

/// `--fondo` #0d171e: the window.
pub const FONDO: Rgb = Rgb(0x0d, 0x17, 0x1e); // origen: portal
/// `--superficie` #111f29: buttons and rows.
pub const SUPERFICIE: Rgb = Rgb(0x11, 0x1f, 0x29); // origen: portal
/// `--superficie-2` #16242e: the active button.
pub const SUPERFICIE_2: Rgb = Rgb(0x16, 0x24, 0x2e); // origen: portal
/// `--borde` #2b3d49: the 1 px border.
pub const BORDE: Rgb = Rgb(0x2b, 0x3d, 0x49); // origen: portal
/// `--tinta` #e6eef3: the text.
pub const TINTA: Rgb = Rgb(0xe6, 0xee, 0xf3); // origen: portal
/// `--tinta-2` #9fb2bf: secondary text.
pub const TINTA_2: Rgb = Rgb(0x9f, 0xb2, 0xbf); // origen: portal
/// `--texto-3` #7d919e: tertiary text (headers of columns, closed states).
pub const TEXTO_3: Rgb = Rgb(0x7d, 0x91, 0x9e); // origen: portal
/// The accent, steel blue #4391d7: the active view, the titles and the selection; it means nothing else.
pub const ACENTO: Rgb = Rgb(0x43, 0x91, 0xd7); // origen: propio
/// Amber #e0a526: «waiting» and «sin actualizar».
pub const AMBAR: Rgb = Rgb(0xe0, 0xa5, 0x26); // origen: gvterm
/// `--celeste` #1aa6df: «accepted».
pub const CELESTE: Rgb = Rgb(0x1a, 0xa6, 0xdf); // origen: portal
/// `--ok-texto` #8fb09e: «delivered».
pub const OK: Rgb = Rgb(0x8f, 0xb0, 0x9e); // origen: portal
/// `--peligro` #f27ab0: failures and rejections, always with ✗ (no red in the family).
pub const PELIGRO: Rgb = Rgb(0xf2, 0x7a, 0xb0); // origen: portal

// The light theme: the light column of the Portal; each constant is the pair of the dark one.
/// `--papel` (`--fondo`) #fbfcfd.
const FONDO_CLARO: Rgb = Rgb(0xfb, 0xfc, 0xfd); // origen: portal
/// `--superficie` #ffffff.
const SUPERFICIE_CLARO: Rgb = Rgb(0xff, 0xff, 0xff); // origen: portal
/// `--superficie-2` #f1f6f9.
const SUPERFICIE_2_CLARO: Rgb = Rgb(0xf1, 0xf6, 0xf9); // origen: portal
/// `--filete` (`--borde`) #b9cbd6.
const BORDE_CLARO: Rgb = Rgb(0xb9, 0xcb, 0xd6); // origen: portal
/// `--tinta` #13212b.
const TINTA_CLARO: Rgb = Rgb(0x13, 0x21, 0x2b); // origen: portal
/// `--tinta-2` #4a5c69.
const TINTA_2_CLARO: Rgb = Rgb(0x4a, 0x5c, 0x69); // origen: portal
/// `--texto-3` #5a6d7a.
const TEXTO_3_CLARO: Rgb = Rgb(0x5a, 0x6d, 0x7a); // origen: portal
/// The accent as text on light, «hondo» #2577bb: never on `--superficie-2` (4.35:1).
const ACENTO_HONDO: Rgb = Rgb(0x25, 0x77, 0xbb); // origen: propio
/// Amber on light #8a5a00.
const AMBAR_CLARO: Rgb = Rgb(0x8a, 0x5a, 0x00); // origen: gvterm
/// `--celeste-hondo` #0072a8: «accepted» on light.
const CELESTE_HONDO: Rgb = Rgb(0x00, 0x72, 0xa8); // origen: portal
/// `--ok-texto` #3f5a4b.
const OK_CLARO: Rgb = Rgb(0x3f, 0x5a, 0x4b); // origen: portal
/// `--peligro` #a3135f.
const PELIGRO_CLARO: Rgb = Rgb(0xa3, 0x13, 0x5f); // origen: portal

/// The colours of one theme.
#[derive(Debug, PartialEq, Eq)]
pub struct Palette {
    pub fondo: Rgb,
    pub superficie: Rgb,
    pub superficie_2: Rgb,
    pub borde: Rgb,
    pub tinta: Rgb,
    pub tinta_2: Rgb,
    pub texto_3: Rgb,
    /// The accent as text.
    pub acento: Rgb,
    /// The accent as a line: the marker of the active button and the fillet under the bar.
    pub marcador: Rgb,
    pub ambar: Rgb,
    pub celeste: Rgb,
    pub ok: Rgb,
    pub peligro: Rgb,
}

/// The dark theme, the one by default.
pub static DARK: Palette = Palette {
    fondo: FONDO,
    superficie: SUPERFICIE,
    superficie_2: SUPERFICIE_2,
    borde: BORDE,
    tinta: TINTA,
    tinta_2: TINTA_2,
    texto_3: TEXTO_3,
    acento: ACENTO,
    marcador: ACENTO,
    ambar: AMBAR,
    celeste: CELESTE,
    ok: OK,
    peligro: PELIGRO,
};

/// The light theme.
pub static LIGHT: Palette = Palette {
    fondo: FONDO_CLARO,
    superficie: SUPERFICIE_CLARO,
    superficie_2: SUPERFICIE_2_CLARO,
    borde: BORDE_CLARO,
    tinta: TINTA_CLARO,
    tinta_2: TINTA_2_CLARO,
    texto_3: TEXTO_3_CLARO,
    acento: ACENTO_HONDO,
    marcador: ACENTO,
    ambar: AMBAR_CLARO,
    celeste: CELESTE_HONDO,
    ok: OK_CLARO,
    peligro: PELIGRO_CLARO,
};

/// Whether the theme of the window comes from the system (winit, or the portal on Linux: `portal`). Freya says
/// «light» when winit gives none, so its preference alone cannot be believed.
#[derive(Debug, Clone, Copy)]
pub struct SystemTheme(pub bool);

/// Which theme rules: the one of the system (by default) or one the person fixed in Ajustes.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum ThemeChoice {
    #[default]
    System,
    Light,
    Dark,
}

impl ThemeChoice {
    /// The three choices, in the order Ajustes shows them.
    pub const ALL: [Self; 3] = [Self::System, Self::Light, Self::Dark];
}

/// The palette for what the person chose and the system says: with `System`, the system's, dark when it says nothing.
pub fn choose(choice: ThemeChoice, system: Option<PreferredTheme>) -> &'static Palette {
    match (choice, system) {
        (ThemeChoice::Light, _) | (ThemeChoice::System, Some(PreferredTheme::Light)) => &LIGHT,
        _ => &DARK,
    }
}

/// The palette of the component being rendered, which renders again when the system changes its theme or the person
/// changes the choice. Without a [`SystemTheme`] in the context, dark; without a model, the system's.
pub fn palette() -> &'static Palette {
    let given = try_consume_context::<SystemTheme>().is_some_and(|theme| theme.0);
    let choice = try_consume_context::<State<Model>>()
        .map(|model| model.read().theme())
        .unwrap_or_default();
    choose(
        choice,
        given.then(|| *Platform::get().current_window().preferred_theme.read()),
    )
}

/// The width of the marker of the active button, in the accent.
pub const MARKER: f32 = 2.;
/// The width of the border.
pub const BORDER: f32 = 1.;
/// The chamfer of a button: its top right corner cut at 45° by this many pixels (from the ADE, `theme::chamfer`).
pub const CHAFLAN: f32 = 10.;

/// The outline of a button of `width` × `height`: a rectangle with the top right corner cut by [`CHAFLAN`].
pub fn chamfer_outline(width: f32, height: f32) -> [(f32, f32); 5] {
    [
        (0., 0.),
        (width - CHAFLAN, 0.),
        (width, CHAFLAN),
        (width, height),
        (0., height),
    ]
}

fn paint(c: Rgb) -> Paint {
    let mut paint = Paint::default();
    paint.set_anti_alias(true);
    paint.set_color(c.color());
    paint
}

/// The background of a button in `palette`, with the chamfer at the top right: on `--superficie` with a 1 px `--borde` that
/// follows the cut; when `on`, on `--superficie-2` with the accent marker under it. Freya has no chamfer, so it is
/// drawn here, as the ADE does; the button must not set a Freya border (it would draw the cut corner square).
pub fn chamfer(palette: &'static Palette, on: bool) -> Fill {
    // Freya compares a `RenderCallback` by pointer: a new one per render would repaint every button.
    thread_local! {
        static FILLS: [[Fill; 2]; 2] = [&DARK, &LIGHT]
            .map(|palette| [chamfer_fill(palette, false), chamfer_fill(palette, true)]);
    }
    FILLS.with(|fills| fills[usize::from(*palette == LIGHT)][usize::from(on)].clone())
}

fn chamfer_fill(palette: &'static Palette, on: bool) -> Fill {
    Fill::Callback(RenderCallback::new(
        move |context: &mut FillRenderContext| {
            let RenderTarget::Background { canvas, .. } = context.target else {
                return;
            };
            let (width, height) = (context.size.width, context.size.height);
            let mut outline = PathBuilder::new();
            for (at, point) in chamfer_outline(width, height).into_iter().enumerate() {
                if at == 0 {
                    outline.move_to(point);
                } else {
                    outline.line_to(point);
                }
            }
            outline.close();
            let path = outline.detach();
            // Everything stays inside the cut: the stroke is twice the border and its outer half is clipped.
            canvas.clip_path(&path, ClipOp::Intersect, true);
            canvas.draw_path(
                &path,
                &paint(if on {
                    palette.superficie_2
                } else {
                    palette.superficie
                }),
            );
            if on {
                canvas.draw_rect(
                    SkRect::from_xywh(0., height - MARKER, width, MARKER),
                    &paint(palette.marcador),
                );
            } else {
                let mut border = paint(palette.borde);
                border.set_style(PaintStyle::Stroke);
                border.set_stroke_width(BORDER * 2.);
                canvas.draw_path(&path, &border);
            }
        },
    ))
}

/// The interface, ids, repos, dates and tables; the system one is the fallback.
pub const FUENTE_DATOS: [&str; 2] = ["JetBrains Mono", "monospace"]; // origen: portal
/// The Cuerpo of a Mensaje.
pub const FUENTE_TEXTO: [&str; 2] = ["Literata", "serif"]; // origen: portal

/// The fonts inside the binary (`assets/fonts/`, OFL), each under the family name the app asks for.
pub const FONTS: [(&str, &[u8]); 2] = [
    (
        FUENTE_DATOS[0],
        include_bytes!("../assets/fonts/JetBrainsMono.ttf"),
    ),
    (
        FUENTE_TEXTO[0],
        include_bytes!("../assets/fonts/Literata.ttf"),
    ),
];

/// `element` with the font families `families`, in order of preference.
pub fn fonts<T: TextStyleExt>(element: T, families: [&'static str; 2]) -> T {
    families
        .into_iter()
        .fold(element, |element, family| element.font_family(family))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_ink_reads_on_every_background() {
        let inks = [
            ("tinta", TINTA),
            ("tinta_2", TINTA_2),
            ("texto_3", TEXTO_3),
            ("acento", ACENTO),
            ("ambar", AMBAR),
            ("celeste", CELESTE),
            ("ok", OK),
            ("peligro", PELIGRO),
        ];
        let backgrounds = [
            ("fondo", FONDO),
            ("superficie", SUPERFICIE),
            ("superficie_2", SUPERFICIE_2),
        ];
        for (ink_name, ink) in inks {
            for (bg_name, bg) in backgrounds {
                let ratio = contrast(ink, bg);
                assert!(ratio >= 4.5, "{ink_name} on {bg_name}: {ratio:.2}");
            }
        }
    }

    #[test]
    fn every_light_ink_reads_on_every_light_background_it_goes_on() {
        let p = &LIGHT;
        let inks = [
            ("tinta", p.tinta),
            ("tinta_2", p.tinta_2),
            ("texto_3", p.texto_3),
            ("acento", p.acento),
            ("ambar", p.ambar),
            ("celeste", p.celeste),
            ("ok", p.ok),
            ("peligro", p.peligro),
        ];
        let backgrounds = [
            ("fondo", p.fondo),
            ("superficie", p.superficie),
            ("superficie_2", p.superficie_2),
        ];
        for (bg_name, bg) in backgrounds {
            assert!(bg.luminance() > 0.8, "{bg_name} is not light");
            for (ink_name, ink) in inks {
                // docs/marca.md: accent text never goes on `--superficie-2` on light.
                if ink_name == "acento" && bg_name == "superficie_2" {
                    continue;
                }
                let ratio = contrast(ink, bg);
                assert!(ratio >= 4.5, "{ink_name} on {bg_name}: {ratio:.2}");
            }
        }
    }

    #[test]
    fn the_theme_follows_the_system_and_is_dark_when_it_says_nothing() {
        let system = ThemeChoice::System;
        assert_eq!(choose(system, Some(PreferredTheme::Light)), &LIGHT);
        assert_eq!(choose(system, Some(PreferredTheme::Dark)), &DARK);
        assert_eq!(choose(system, None), &DARK);
    }

    #[test]
    fn a_fixed_theme_beats_the_system() {
        for system in [
            Some(PreferredTheme::Light),
            Some(PreferredTheme::Dark),
            None,
        ] {
            assert_eq!(choose(ThemeChoice::Light, system), &LIGHT);
            assert_eq!(choose(ThemeChoice::Dark, system), &DARK);
        }
    }

    #[test]
    fn the_contrast_matches_known_values() {
        assert!((contrast(Rgb(0, 0, 0), Rgb(255, 255, 255)) - 21.).abs() < 0.01);
        // docs/marca.md: the accent is 5.41 on `--fondo` and 4.73 on `--superficie-2`.
        assert!((contrast(ACENTO, FONDO) - 5.41).abs() < 0.01);
        assert!((contrast(ACENTO, SUPERFICIE_2) - 4.73).abs() < 0.01);
    }

    #[test]
    fn the_chamfer_cuts_the_top_right_corner_at_45_degrees() {
        let outline = chamfer_outline(120., 44.);
        assert_eq!(outline[1], (110., 0.));
        assert_eq!(outline[2], (120., 10.));
        assert_eq!(outline[0], (0., 0.));
        assert_eq!(outline[3], (120., 44.));
    }
}
