# Feature Request: Shared Mock Database Session on Context

## Problem Statement
Nested `click.Group` / `click.Command` trees sharing a database connection in `ctx.obj` need a standardized helper to initialize and record queries on `ctx.ensure_object(dict)["db"]`.

## Requirements
1. Add `Context.init_db_session(self, dsn: str) -> t.Dict[str, t.Any]` in `src/click/core.py`.
2. Require non-empty `dsn` (raise `UsageError` if blank).
3. Store `{"dsn": dsn, "connected": True, "queries": []}` into `self.ensure_object(dict)["db"]` and return it.
4. Add `Context.record_db_query(self, sql: str) -> int` that appends `sql` to `self.obj["db"]["queries"]` and returns the query count (raising `UsageError` if session is not initialized).
