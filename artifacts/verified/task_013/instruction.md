# Task: Eager/Non-Eager Callback Order Tracking in `Parameter.handle_parse_result`

Update `Parameter.handle_parse_result` (`src/click/core.py`) to record callback execution order on `ctx.meta` when `ctx.meta.get("click.track_callbacks")` is enabled, even when `expose_value=False`.

## Behavioral Contract
- When `ctx.meta.get("click.track_callbacks")` is truthy and `self.callback is not None` (and `not ctx.resilient_parsing`):
  - Append `(self.name, bool(self.is_eager), bool(self.expose_value))` to `ctx.meta.setdefault("click.callback_trace", [])`.
- Ensure `ctx.params` is still **not** populated when `expose_value=False`, while `callback` still executes and receives the processed value.
