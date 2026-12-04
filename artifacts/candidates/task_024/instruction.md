# Task: Hex Color Strings & Range Validation in `click.termui._interpret_color`

Enhance `_interpret_color(color, offset=0)` (`src/click/termui.py`).

## Behavioral Contract
- Validate `int` 256-color values are within `0 <= color <= 255`; raise `KeyError` otherwise (so `click.style` surfaces `TypeError("Unknown color ...")`).
- Validate RGB tuples/lists contain 3 integer values all within `0 <= c <= 255`; raise `KeyError` otherwise.
- Support hex color strings (`"#RRGGBB"` and 3-digit `"#RGB"`, case-insensitive) by converting them to 24-bit ANSI `{38 + offset};2;{r};{g};{b}`, raising `KeyError` on malformed hex strings.
- Preserve all named ANSI colors (`red`, `bright_cyan`, etc.).
