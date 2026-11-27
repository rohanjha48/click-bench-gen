# Feature: HelpFormatter Key-Value Grid Formatter (write_grid)

## Requirements
1. Add `write_grid(self, rows: Sequence[Tuple[str, str]], col_spacing: int = 4) -> None` to `HelpFormatter`.
2. Format columns evenly based on maximum left-column width, with current indentation.
