//! The empty window, headless.
use freya::prelude::*;
use freya_testing::prelude::*;
use gvsd_app::strings;

fn shows(runner: &TestingRunner, text: &str) -> bool {
    !runner
        .find_many(|_, element| {
            Label::try_downcast(element)
                .filter(|label| label.text == text)
                .map(|_| ())
        })
        .is_empty()
}

#[test]
fn shows_that_no_repo_is_chosen() {
    let mut runner = launch_test(gvsd_app::app);
    runner.sync_and_update();
    assert!(shows(&runner, strings::NO_REPO));
}
