# Task: Respect `--` End-of-Options Marker in `_resolve_incomplete`

Update `_resolve_incomplete` (`src/click/shell_completion.py`).

## Behavioral Contract
- When `"--"` is already present in `args`, do NOT split `incomplete` on `"="` or treat `incomplete == "="` as an option-value boundary; treat `incomplete` as a positional/argument value for the command.
- When `"--"` is NOT in `args`, preserve existing `=` splitting for `--opt=val` and option-name completion when `_start_of_option(ctx, incomplete)` is true.
