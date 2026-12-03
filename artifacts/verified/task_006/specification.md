# Feature Request: Custom pass_db_session Decorator in decorators.py

## Problem Statement
Subcommands that consume the shared mock DB session on `ctx.obj["db"]` need a dedicated `@click.pass_db_session(write=False)` decorator that injects the session and enforces read-only guards across nested groups.

## Requirements
1. Add `pass_db_session(write: bool = False)` in `src/click/decorators.py` using `@pass_context` / `update_wrapper`.
2. Look up `ctx.obj.get("db")` (raising `UsageError` if missing).
3. If `write=True` and `db.get("read_only", False)` is `True`, raise `UsageError("Write operation denied on read-only DB session.", ctx)`.
4. Pass `db` as the first positional argument to the wrapped command callback.
