# Task: Ambiguous Long-Option Prefix & `--no-` Collision Detection in `_OptionParser._match_long_opt`

Enhance `_OptionParser._match_long_opt` (`src/click/parser.py`).

## Behavioral Contract
- When `opt` is not an exact key in `self._long_opt`:
  - Check if `self.ctx is not None` and `self.ctx.meta.get("click.allow_long_prefix")` is truthy:
    - Find all keys in `self._long_opt` starting with `opt`.
    - If **exactly one** key matches, resolve `opt` to that unique key and continue option processing.
    - If **multiple** keys match (e.g., `--no-` matching both `--no-cache` and `--no-color`), raise `NoSuchOption(opt, possibilities=sorted(prefix_matches), ctx=self.ctx)`.
  - Otherwise fall back to standard `get_close_matches` + `NoSuchOption`.
