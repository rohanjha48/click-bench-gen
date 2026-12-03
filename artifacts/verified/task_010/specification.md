# Feature: HelpFormatter Boxed Text Banner Formatter (write_box)

## Requirements
1. Add method `write_box(self, text: str, title: Optional[str] = None) -> None` to `HelpFormatter` in `src/click/formatting.py`.
2. Format:
   - Calculate maximum line length of `text.splitlines()`.
   - Wrap with border:
     - Top border: `+---...---+` (or `+- [ Title ] ---+` if title is provided)
     - Side borders: `| line |`
     - Bottom border: `+---...---+`
3. Write rendered box to buffer via `self.write(box_str)`.
