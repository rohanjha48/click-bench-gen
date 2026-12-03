# Feature Request: make_preflight_abort_callback() with Resilient Parsing Guard

## Problem Statement
Pre-execution validation callbacks that abort or reject dangerous parameter combinations must skip checks during `ctx.resilient_parsing` (shell completion) and abort cleanly before command execution.

## Requirements
1. Add `make_preflight_abort_callback(predicate: t.Callable[[Context, t.Any], bool], abort_on_fail: bool = False, message: str = "Pre-execution check failed.")` in `src/click/core.py`.
2. Return `value` immediately if `ctx.resilient_parsing` is `True` or `value is None`.
3. Evaluate `predicate(ctx, value)`. If `False`:
   - Call `ctx.abort()` when `abort_on_fail=True`.
   - Raise `BadParameter(message, ctx=ctx, param=param)` when `abort_on_fail=False`.
