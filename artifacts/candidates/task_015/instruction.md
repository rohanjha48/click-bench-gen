# Task: Result Callback Aggregation & Filter Guard in `Group.invoke`

Enhance `_process_result` inside `Group.invoke` (`src/click/core.py`).

## Behavioral Contract
- When `self.chain` is `True` and `self._result_callback is not None`:
  - If `ctx.meta.get("click.filter_none_results")` is truthy and `value` is a `list`, filter out `None` elements before passing `value` to `self._result_callback`.
  - Record `ctx.meta["click.last_result_count"] = len(value)` when `isinstance(value, list)`, or `1` for single non-`None` subcommand returns (`0` for `None`).
- Preserve standard `result_callback` invocation and return value.
