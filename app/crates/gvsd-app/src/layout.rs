//! Sizes of the interface, from the size of the window (`Size::flex` fails in Freya 0.5.4: nothing here uses it).

/// The window opens at the size of the Deck, and stays usable down to the minimum (docs/marca.md).
pub const WINDOW_SIZE: (f64, f64) = (1280., 800.);
pub const WINDOW_MIN_SIZE: (f64, f64) = (960., 600.);
/// One line of the Buzón, the list or the Repos, and every button: the touch target of 44 px.
pub const ROW_HEIGHT: f32 = 44.;
/// The bar of tabs and the reload button.
pub const BAR_HEIGHT: f32 = ROW_HEIGHT + 12.;
/// The heading of a view (its title, «sin actualizar», «cargando»); in the Detalle, beside the back button.
pub const HEADING_HEIGHT: f32 = ROW_HEIGHT;
/// The row of the filters of the list.
pub const FILTERS_HEIGHT: f32 = ROW_HEIGHT + 12.;
/// The space around the content.
pub const PADDING: f32 = 12.;
pub const SPACING: f32 = 8.;
pub const TEXT: f32 = 14.;
pub const TEXT_SMALL: f32 = 12.;
pub const TEXT_TITLE: f32 = 18.;
/// The smallest width the columns are computed for.
const MIN_WIDTH: f32 = 480.;

/// The height left for the scrolling content of a view, under the bar, its heading and `extra`.
pub fn content_height(window_height: f32, extra: f32) -> f32 {
    (window_height - BAR_HEIGHT - HEADING_HEIGHT - extra - 2. * PADDING).max(ROW_HEIGHT)
}

/// The width of the content of a view.
pub fn content_width(window_width: f32) -> f32 {
    (window_width.max(MIN_WIDTH) - 2. * PADDING).max(0.)
}

/// `name` cut in the middle to what fits in `width` at `TEXT` in a monospace font (about 0.6 em a character): the
/// Repos of one owner share their start and same-named ones their end, so both ends stay.
pub fn elide_middle(name: &str, width: f32) -> String {
    let fits = (width / (0.6 * TEXT)) as usize;
    let length = name.chars().count();
    if length <= fits {
        return name.to_owned();
    }
    let kept = fits.saturating_sub(1);
    let head: String = name.chars().take(kept / 2).collect();
    let tail: String = name.chars().skip(length - (kept - kept / 2)).collect();
    format!("{head}\u{2026}{tail}")
}

/// The widths of the columns of a line of the Buzón or the list, in the order of `shares` (fractions of the line).
pub fn columns<const N: usize>(window_width: f32, shares: [f32; N]) -> [f32; N] {
    share_out(content_width(window_width), shares)
}

fn share_out<const N: usize>(width: f32, shares: [f32; N]) -> [f32; N] {
    let total: f32 = shares.iter().sum();
    let room = width - SPACING * (N.saturating_sub(1)) as f32;
    shares.map(|share| (room * share / total).max(0.))
}

/// The Id column: a short id (`P-xva4sd`, 8 characters) whole, in a monospace font at `TEXT` (about 0.6 em a
/// character), with room to spare.
pub const ID_WIDTH: f32 = 6. * TEXT;
// Eight characters at 0.6 em fit, with a fifth to spare.
const _: () = assert!(ID_WIDTH >= 8. * 0.6 * TEXT * 1.2);

/// The Id column, fixed, and the others sharing what is left of the line by `shares`.
pub fn id_and_columns<const N: usize>(window_width: f32, shares: [f32; N]) -> (f32, [f32; N]) {
    let rest = content_width(window_width) - ID_WIDTH - SPACING;
    (ID_WIDTH, share_out(rest.max(0.), shares))
}

/// Columns of a line of the Buzón after the Id: Canal, Origen, título, estado, acción pendiente.
pub const INBOX_SHARES: [f32; 5] = [1.4, 1.2, 4., 1.5, 1.2];
/// Columns of a line of the list after the Id: Canal, Origen, Destino, título, estado.
pub const LIST_SHARES: [f32; 5] = [1.4, 1.2, 1.2, 4., 1.5];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_columns_fill_the_line_and_keep_their_shares() {
        let widths = columns(1000., [1., 3.]);
        assert!((widths[0] + widths[1] + SPACING - content_width(1000.)).abs() < 0.01);
        assert!((widths[1] - 3. * widths[0]).abs() < 0.01);
    }

    #[test]
    fn the_id_keeps_its_width_and_the_rest_fills_the_line() {
        for width in [WINDOW_MIN_SIZE.0 as f32, WINDOW_SIZE.0 as f32] {
            let (id, rest) = id_and_columns(width, LIST_SHARES);
            assert_eq!(id, ID_WIDTH);
            let used = id + rest.iter().sum::<f32>() + SPACING * rest.len() as f32;
            assert!(
                (used - content_width(width)).abs() < 0.01,
                "{width}: {used}"
            );
        }
    }

    #[test]
    fn a_tiny_window_still_leaves_one_row() {
        assert_eq!(content_height(10., 0.), ROW_HEIGHT);
    }
}
