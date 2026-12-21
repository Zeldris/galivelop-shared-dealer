//! The monogram of the menu entry and of the window (docs/marca.md, R2).

#[test]
fn the_window_has_the_monogram_and_the_app_id_of_the_desktop_file() {
    let config = format!("{:?}", gvsd_app::window());
    assert!(config.contains("icon: Some("), "{config}");
    assert!(config.contains("app_id: Some(\"gvsd-app\")"), "{config}");
}

#[cfg(unix)]
#[test]
fn the_menu_entry_names_a_stable_copy_of_the_monogram() {
    let home = std::env::temp_dir().join(format!("gvsd-app-menu-{}", std::process::id()));
    let home_text = home.display().to_string();
    let env = |name: &str| match name {
        "HOME" => Some(home_text.clone()),
        "APPIMAGE" => Some("/opt/GVSD-linux.AppImage".to_string()),
        _ => None,
    };
    let entry = gvsd_app::setup::add_to_menu(&env).expect("menu entry");
    let text = std::fs::read_to_string(entry).expect("entry");
    let icon = home.join(".local/share/icons/hicolor/256x256/apps/gvsd-app.png");
    let copied = std::fs::read(&icon);
    let _ = std::fs::remove_dir_all(&home);
    let line = format!("Icon={}", icon.display());
    assert!(text.lines().any(|l| l == line), "{line} in {text}");
    assert_eq!(
        copied.expect("the icon of Icon="),
        include_bytes!("../assets/icono-256.png")
    );
}
