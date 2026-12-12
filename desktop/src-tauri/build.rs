fn main() {
    if std::env::var("CARGO_CFG_TARGET_OS").unwrap() == "macos" {
        println!("cargo:rerun-if-changed=src/wifi.m");
        println!("cargo:rerun-if-changed=src/exit.m");
        cc::Build::new()
            .file("src/exit.m")
            .file("src/wifi.m")
            .flag("-fobjc-arc")
            .compile("wifi");
        println!("cargo:rustc-link-lib=framework=CoreWLAN");
        println!("cargo:rustc-link-lib=framework=CoreLocation");
        println!("cargo:rustc-link-lib=framework=Foundation");
    }
    tauri_build::build()
}
