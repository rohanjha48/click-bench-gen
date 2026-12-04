# Task: Open-Ended Range Clamping & Step Alignment in `click.IntRange`

Extend `click.IntRange` (`src/click/types.py`) with an optional `step: int = 1` parameter and strict boundary clamping.

## Behavioral Contract
- Passing `step <= 0` must raise `ValueError`.
- When `clamp=True` and `min_open=True` or `max_open=True`, `_clamp` must shift the clamped value inward by `dir * step` (e.g., `bound + 1` when `step=1` and `dir=1`, `bound - 1` when `dir=-1`) so open bounds are never returned as clamped values.
- If `min is not None` and `max is not None` and clamping across an open bound would cross the opposite bound (making `clamped > max` or `clamped < min`), fail with `BadParameter`.
- When `step > 1` and `min is not None`, values where `(rv - min) % step != 0` must fail with `BadParameter`.
- Include `"step"` in `IntRange.to_info_dict()`.
