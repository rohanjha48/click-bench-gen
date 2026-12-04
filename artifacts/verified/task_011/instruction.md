# Task: Multi-Paragraph Definition Wrapping in `HelpFormatter.write_dl`

Update `HelpFormatter.write_dl` (`src/click/formatting.py`) so narrow terminal widths (`self.width` / `col_max`) wrap multi-paragraph definitions cleanly without overflowing or collapsing blank paragraph separators.

## Behavioral Contract
- Compute `text_width = max(self.width - first_col - self.current_indent - 2, 10)` so nested indentation is accounted for.
- When `wrap_text` produces multi-line or multi-paragraph text, preserve paragraph separators and indent wrapped lines consistently.
- Preserve existing behavior for single-line and empty-second-column rows.
