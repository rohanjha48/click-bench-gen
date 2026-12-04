# Task: Enhance `join_options` in `src/click/formatting.py`

Extend `join_options(options, dedupe: bool = False)` in `src/click/formatting.py`.

## Behavioral Contract
- If `options` is empty (`[]` or `()`), return `("", False)` immediately.
- When `dedupe=True`:
  - Strip leading/trailing whitespace from each option string and raise `ValueError` if any entry is blank.
  - Deduplicate normalized options while preserving first-seen order within the same prefix-length group.
- Sort options by `len(split_opt(opt)[0])` and set `any_prefix_is_slash = True` when any kept option starts with `"/"`.
