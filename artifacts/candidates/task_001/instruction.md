# Task: Implement `DurationParamType` in `click.types`

Add `DurationParamType(ParamType)` to `src/click/types.py` (with `name = "duration"`).

## Behavioral Contract
- Accept numeric `int`/`float` inputs directly (must be `>= 0`, returned as `float`).
- Parse string durations with optional whitespace and suffix units: `ms` (0.001s), `s` (1s), `m` (60s), `h` (3600s), `d` (86400s), or bare numeric strings (interpreted as seconds), returning `float` seconds.
- Reject empty strings, negative durations, and unknown units via `self.fail(..., param, ctx)` (`BadParameter`).
