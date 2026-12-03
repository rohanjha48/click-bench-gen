# Feature Request: CodedClickException in exceptions.py

## Problem Statement
Structured CLI tools need a `ClickException` subclass that prefixes error codes in `format_message()` and styles output with `click.style(..., fg="red")` while respecting `ctx.color`.

## Requirements
1. Add `CodedClickException(ClickException)` in `src/click/exceptions.py`.
2. Accept `(self, message: str, code: str = "E001", ctx: t.Optional["Context"] = None)`.
3. Override `format_message(self) -> str` to return `f"[{self.code}] {self.message}"`.
4. Override `show(self, file: t.Optional[t.IO[t.Any]] = None) -> None` to emit `Error: ` + `format_message()` styled with `fg="red"` when `color` is enabled on `self.ctx`.
