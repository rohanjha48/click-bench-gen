# Task: Missing-Key Guard & Default Fallback in `click.pass_meta_key`

Enhance `click.decorators.pass_meta_key` (`src/click/decorators.py`) using Click's `FC` / callable typing conventions (without undefined `F` TypeVars).

## Behavioral Contract
- Add optional `required: bool = True` and `default: t.Any = None` keyword arguments to `pass_meta_key(key, *, doc_description=None, required=True, default=None)`.
- When `key` is missing from `ctx.meta`:
  - If `required=True` (default), raise `RuntimeError` with a clear message naming `key` (instead of a raw `KeyError`).
  - If `required=False`, pass `default` as the first argument to the wrapped function.
- When `key` is present in `ctx.meta`, pass `ctx.meta[key]` even if its value is `None` or `False`.
