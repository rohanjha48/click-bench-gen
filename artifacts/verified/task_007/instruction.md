# Task: Suppress Hidden Options in `ShellComplete.get_completions`

Update `ShellComplete.get_completions` (`src/click/shell_completion.py`) so hidden options are excluded unless the user explicitly types a `--` prefix.

## Behavioral Contract
- When `incomplete` does not start with `"--"`:
  - Filter out any `CompletionItem` whose `type == "hidden"` or whose `value` corresponds to an option on the resolved command with `hidden=True`.
- When `incomplete` starts with `"--"` (length >= 2):
  - Include hidden options matching the `--` prefix normally so explicit long-option discovery still works.
