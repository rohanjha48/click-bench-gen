# Feature: Mutually Exclusive Options Support

## Context & Motivation
CLI users frequently need options that cannot be used together (e.g. `--json` vs `--plain`, or `--dry-run` vs `--force`). Currently, developers must manually check `ctx.params` inside command callbacks.

## Requirements
1. Add an optional `mutually_exclusive` parameter to `click.Option` (`src/click/core.py`).
   - Signature in `Option.__init__`: `mutually_exclusive: Optional[Sequence[str]] = None`
   - Store as `self.mutually_exclusive = list(mutually_exclusive or [])`
2. In `Parameter.handle_parse_result`, after resolving and exposing the value:
   - Check if `getattr(self, "mutually_exclusive", None)` has entries and `value` is truthy:
   - If any conflicting option name in `self.mutually_exclusive` is already in `ctx.params` with a truthy value:
     Raise `click.UsageError(f"Option '{self.name}' is mutually exclusive with '{conflict}'.")`.
3. Ensure backward compatibility: when `mutually_exclusive` is omitted or empty, behavior remains completely unchanged.
