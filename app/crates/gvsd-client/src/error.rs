//! The error the CLI prints with `--json` when a command fails: `{"error": {"code", "message", "reason"?}}`.
use serde::Deserialize;

/// The whole answer of a failed command.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ErrorAnswer {
    pub error: CliError,
}

/// What failed: a stable `code`, a `message` for the person and, for some codes, the `reason` behind it.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct CliError {
    pub code: String,
    pub message: String,
    #[serde(default)]
    pub reason: Option<String>,
}

impl ErrorAnswer {
    /// Reads the answer from the CLI's standard output.
    pub fn parse(text: &str) -> Result<Self, serde_json::Error> {
        serde_json::from_str(text)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_an_error_with_its_reason() {
        let answer = ErrorAnswer::parse(
            r#"{"error":{"code":"not_allowed","message":"No","reason":"closed"}}"#,
        )
        .expect("a valid error");
        assert_eq!(answer.error.code, "not_allowed");
        assert_eq!(answer.error.message, "No");
        assert_eq!(answer.error.reason.as_deref(), Some("closed"));
    }

    #[test]
    fn reads_an_error_without_reason() {
        let answer = ErrorAnswer::parse(r#"{"error":{"code":"usage","message":"Bad"}}"#)
            .expect("a valid error");
        assert_eq!(answer.error.reason, None);
    }

    #[test]
    fn rejects_an_answer_without_code() {
        let failed = ErrorAnswer::parse(r#"{"error":{"message":"Bad"}}"#).expect_err("no code");
        assert!(
            failed.to_string().contains("missing field `code`"),
            "{failed}"
        );
    }
}
