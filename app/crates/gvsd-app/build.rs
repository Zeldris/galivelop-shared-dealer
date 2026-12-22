//! Embeds the monogram in the Windows executable (docs/marca.md, R2).

fn main() {
    println!("cargo::rerun-if-changed=build.rs");
    println!("cargo::rerun-if-changed=assets/icono.ico");
    #[cfg(windows)]
    winresource::WindowsResource::new()
        .set_icon("assets/icono.ico")
        .compile()
        .expect("the icon resource of gvsd-app.exe");
}
