# Task: Safe Whitespace & Colon Escaping in `BashComplete.format_completion`

Update `BashComplete.format_completion(self, item)` (`src/click/shell_completion.py`) to escape shell-sensitive whitespace and colon characters in `item.value`.

## Behavioral Contract
- Convert `item.value` to `str`.
- When `item.type == "plain"` (or any non-empty value containing spaces, tabs, or colons), escape backslashes (`\` -> `\\`), spaces (` ` -> `\ `), and colons (`:` -> `\:`) unless `getattr(item, "raw", False)` is `True`.
- Format as `f"{item.type},{escaped_value}"`.
