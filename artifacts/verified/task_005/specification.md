# Feature Request: Context.begin_db_transaction() with Teardown Commit

## Problem Statement
Subcommands sharing a mock DB session on `ctx.obj` need automatic commit/rollback and connection teardown when the Click context closes.

## Requirements
1. Add `Context.begin_db_transaction(self) -> t.Dict[str, t.Any]` in `src/click/core.py`.
2. Raise `UsageError` if `ctx.obj["db"]` is missing.
3. Initialize `"pending": []` and `"committed": []` on `db`, and register a `call_on_close` teardown handler that flushes `"pending"` into `"committed"` and marks `"connected": False`.
