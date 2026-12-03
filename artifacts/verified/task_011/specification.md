# Feature Request: HintedUsageError Subclassing UsageError

## Problem Statement
`UsageError` lacks a first-class `hint` field for actionable remediation guidance styled separately from the error banner.

## Requirements
1. Add `HintedUsageError(UsageError)` in `src/click/exceptions.py`.
2. Accept `(self, message: str, hint: t.Optional[str] = None, ctx: t.Optional["Context"] = None)`.
3. Override `show(self, file: t.Optional[t.IO[t.Any]] = None) -> None` to print usage (`ctx.get_usage()`), red `Error: <message>`, and yellow `Hint: <hint>` when `hint` is provided, respecting `ctx.color`.
