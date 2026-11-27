# Feature: Scoped Context Metadata Manager (Context.scoped)

## Requirements
1. Add context manager method `Context.scoped(self, **kwargs: Any)` to `src/click/core.py`.
2. Temporarily updates `ctx.meta` with `kwargs` during the `with` block, and restores original values on exit.
