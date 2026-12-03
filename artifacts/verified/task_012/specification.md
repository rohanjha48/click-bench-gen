# Feature Request: DiagnosticClickException for Structured Colored Diagnostics

## Problem Statement
Validation pipelines need a `ClickException` subclass supporting `code`, `field`, `hint`, and `severity` (`"error"` or `"warning"`).

## Requirements
1. Add `DiagnosticClickException(ClickException)` in `src/click/exceptions.py`.
2. Validate `severity in {"error", "warning"}` (default `"error"`), setting `exit_code = 1` for `"error"` and `2` for `"warning"`.
3. Override `format_message()` to include `[<code>]` and optional `(field=<field>)`.
4. Override `show(file=...)` using `click.style` (`fg="red"` for error, `fg="yellow"` for warning) and `echo(..., color=...)` respecting `ctx.color`.
