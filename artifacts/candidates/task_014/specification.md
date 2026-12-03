# Feature Request: make_mutual_exclusion_callback() for Option Validation

## Problem Statement
Commands need an eager or standard `callback=` factory to prevent conflicting options in `ctx.params` from reaching the command body.

## Requirements
1. Add `make_mutual_exclusion_callback(conflicts: t.Sequence[str])` in `src/click/core.py`.
2. Return `callback(ctx: Context, param: Parameter, value: t.Any) -> t.Any`.
3. When `value` is truthy/non-`None`, inspect `ctx.params` for any name in `conflicts` whose value is not `None` and not `False`, and raise `BadParameter(f"Cannot be used together with {other!r}.", ctx=ctx, param=param)`.
