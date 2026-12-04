# Task: Multi-File Option Help Sorting & Empty-Row Guard (`formatting.py` + `core.py`)

Update both `src/click/formatting.py` (`HelpFormatter.write_dl`) and `src/click/core.py` (`Command.format_options`).

## Behavioral Contract
- In `HelpFormatter.write_dl(self, rows, col_max=30, col_spacing=2, sort_keys=False)`:
  - When `rows` is empty (`[]`), return immediately without writing anything or raising `TypeError`.
  - When `sort_keys=True`, sort a shallow copy of `rows` by `(term.lstrip("-/ ").lower(), term)` without mutating the caller's list.
- In `Command.format_options(self, ctx, formatter)`:
  - When `ctx.meta.get("click.sort_help_options")` is truthy, pass `sort_keys=True` to `formatter.write_dl(...)`; otherwise preserve insertion order.
