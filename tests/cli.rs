use std::process::Command;

#[test]
fn shows_version() {
    let output = Command::new(env!("CARGO_BIN_EXE_rust-template"))
        .output()
        .expect("run the built binary");
    assert!(output.status.success());
    assert_eq!(
        String::from_utf8_lossy(&output.stdout).trim(),
        rust_template::version()
    );
}
