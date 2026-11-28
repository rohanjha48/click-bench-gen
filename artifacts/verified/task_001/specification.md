# Feature: Mutually Exclusive Options (`mutually_exclusive`)

`click.Option` currently has no built-in way to reject conflicting options at parse time without manual checks in `ctx.params`.

## Requirements
1. Add `mutually_exclusive: Optional[Sequence[str]] = None` to `Option.__init__` in `src/click/core.py`.
   - Store `self.mutually_exclusive = list(mutually_exclusive or [])`.
2. In `Parameter.handle_parse_result`, after binding `ctx.params[self.name]`:
   - When `self.mutually_exclusive` is non-empty and `value` is truthy, check every `conflict` in `self.mutually_exclusive`.
   - If `ctx.params.get(conflict)` is truthy, raise `click.UsageError(f"Option '{self.name}' is mutually exclusive with '{conflict}'.")`.
3. Edge cases:
   - Passing `mutually_exclusive=None` or `[]` leaves parsing behavior unchanged.
