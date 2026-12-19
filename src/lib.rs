//! Minimal fixture for checking the Rust pipeline.

/// Returns the release version embedded by the binary build, if available.
#[must_use]
pub fn version() -> &'static str {
    option_env!("RELEASE_VERSION").unwrap_or(env!("CARGO_PKG_VERSION"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_is_present() {
        assert_ne!(version(), "");
    }
}
