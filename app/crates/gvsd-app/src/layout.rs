//! Sizes of the interface, from the size of the window (`Size::flex` fails in Freya 0.5.4: nothing here uses it).

/// The bar of tabs and the reload button.
pub const BAR_HEIGHT: f32 = 48.;
/// The heading of a view (its title, «sin actualizar», «cargando»).
pub const HEADING_HEIGHT: f32 = 40.;
/// The row of the filters of the list.
pub const FILTERS_HEIGHT: f32 = 48.;
/// One line of the Buzón, the list or the Repos.
pub const ROW_HEIGHT: f32 = 36.;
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

/// The widths of the columns of a line of the Buzón or the list, in the order of `shares` (fractions of the line).
pub fn columns<const N: usize>(window_width: f32, shares: [f32; N]) -> [f32; N] {
    let total: f32 = shares.iter().sum();
    let room = content_width(window_width) - SPACING * (N.saturating_sub(1)) as f32;
    shares.map(|share| (room * share / total).max(0.))
}

/// Columns of a line of the Buzón: Id, Canal, Origen, título, estado, acción pendiente.
pub const INBOX_SHARES: [f32; 6] = [1., 1., 2., 4., 1., 1.2];
/// Columns of a line of the list: Id, Canal, Origen, Destino, título, estado.
pub const LIST_SHARES: [f32; 6] = [1., 1., 2., 2., 4., 1.];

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
    fn a_tiny_window_still_leaves_one_row() {
        assert_eq!(content_height(10., 0.), ROW_HEIGHT);
    }
}
