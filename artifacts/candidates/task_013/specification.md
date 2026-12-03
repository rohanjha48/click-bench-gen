# Feature Request: make_normalize_callback() for Option Pre-Execution Normalization

## Problem Statement
Option callbacks frequently strip whitespace, lowercase identifiers, and reject blank strings before the command callback executes.

## Requirements
1. Add `make_normalize_callback(strip: bool = True, lower: bool = True, allow_empty: bool = False)` in `src/click/core.py`.
2. Return a `callback(ctx: Context, param: Parameter, value: t.Any) -> t.Any`.
3. Pass `None` through unchanged; for `str`, apply `strip()` and `lower()` as configured, raising `BadParameter` if empty and `not allow_empty`.
4. For `tuple`/`list`, normalize each string element and return a `tuple`.
