# Task: Surface Environment Variable Hints in `MissingParameter.format_message`

Update `MissingParameter.format_message(self)` (`src/click/exceptions.py`).

## Behavioral Contract
- Preserve all existing formatting when `self.param` is `None` or `self.param.envvar` is `None`.
- When `self.param` has a non-empty `envvar` (either a `str` or sequence of `str`):
  - Append ` (or set <ENVVAR>)` (joining multiple envvar names with `", "`) to the formatted missing-parameter message.
