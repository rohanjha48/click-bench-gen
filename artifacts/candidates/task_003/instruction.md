# Task: Unambiguous Prefix Matching in `click.Choice.convert`

Extend `click.Choice` (`src/click/types.py`) with an optional `prefix_match: bool = False` parameter.

## Behavioral Contract
- When `prefix_match=False` (default), exact choice matching behavior is unchanged.
- When `prefix_match=True` and input does not match a choice exactly:
  - Apply `ctx.token_normalize_func` (if set) and `case_sensitive` folding before prefix comparison.
  - Non-empty inputs matching **exactly one** choice prefix resolve to the original canonical choice string.
  - Inputs matching **multiple** choices fail with `BadParameter` reporting an ambiguous prefix and listing the matching candidates.
  - Empty inputs or inputs matching zero choices fail with `BadParameter`.
- Expose `prefix_match` in `Choice.to_info_dict()`.
