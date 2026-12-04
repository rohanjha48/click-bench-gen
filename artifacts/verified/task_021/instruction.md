# Task: Consistent `=` Handling for Short Options in `_match_short_opt` (`parser.py`)

Fix `=` handling in `OptionParser._match_short_opt` (`src/click/parser.py`) to match long-option `--opt=val` semantics.

## Bug Behavior & Contract
- Previously:
  - Passing `-o=hello` for a short value option `-o` set the value to `"=hello"` instead of `"hello"`.
  - Passing `-v=true` for a short flag `-v` (with `takes_value=False`) raised `NoSuchOption("-=")` instead of `BadOptionUsage`.
- Fix `_match_short_opt`:
  - When `option.takes_value` and `i < len(arg)`: if `arg[i] == "="`, inject `arg[i + 1:]` as the value (instead of keeping the `"="`).
  - When `not option.takes_value` and `i < len(arg)` and `arg[i] == "="`: raise `BadOptionUsage(opt, f"Option {opt!r} does not take a value.")` and break cleanly.
