//! The tokens of the brand (`docs/marca.md`): the only place with colour values. Dark theme only in v0.1
//! (`MARCA-1`); each colour says where it comes from (Portal, GVTerm via the ADE, or this app).
use freya::engine::prelude::{ClipOp, Paint, PaintStyle, PathBuilder, SkRect};
use freya::prelude::{Color, Fill, FillRenderContext, RenderCallback, RenderTarget, TextStyleExt};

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

/// The background of a button, with the chamfer at the top right: on `--superficie` with a 1 px `--borde` that
/// follows the cut; when `on`, on `--superficie-2` with the accent marker under it. Freya has no chamfer, so it is
/// drawn here, as the ADE does; the button must not set a Freya border (it would draw the cut corner square).
pub fn chamfer(on: bool) -> Fill {
    // Freya compares a `RenderCallback` by pointer: a new one per render would repaint every button.
    thread_local! {
        static FILLS: [Fill; 2] = [chamfer_fill(false), chamfer_fill(true)];
    }
    FILLS.with(|fills| fills[usize::from(on)].clone())
}

fn chamfer_fill(on: bool) -> Fill {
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
            canvas.draw_path(&path, &paint(if on { SUPERFICIE_2 } else { SUPERFICIE }));
            if on {
                canvas.draw_rect(
                    SkRect::from_xywh(0., height - MARKER, width, MARKER),
                    &paint(ACENTO),
                );
            } else {
                let mut border = paint(BORDE);
                border.set_style(PaintStyle::Stroke);
                border.set_stroke_width(BORDER * 2.);
                canvas.draw_path(&path, &border);
            }
        },
    ))
}

/// The interface, ids, repos, dates and tables; asked by name, with the system one as fallback (`MARCA-2`).
pub const FUENTE_DATOS: [&str; 2] = ["JetBrains Mono", "monospace"]; // origen: portal
/// The Cuerpo of a Mensaje.
pub const FUENTE_TEXTO: [&str; 2] = ["Literata", "serif"]; // origen: portal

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
