# Task: Respect `ctx.color=False` and `NO_COLOR` in `ClickException.show`

Update `ClickException.show(self, file=None)` (`src/click/exceptions.py`) to suppress ANSI escape codes when color output is disabled.

## Behavioral Contract
- Determine `color`:
  - If `os.environ.get("NO_COLOR", "") != ""` (non-empty), force `color = False`.
  - Otherwise, if `getattr(self, "ctx", None)` is not `None`, use `self.ctx.color`.
  - Otherwise `color = None`.
- Pass `color=color` to `echo(..., file=file, color=color)` so ANSI codes are stripped when disabled.
