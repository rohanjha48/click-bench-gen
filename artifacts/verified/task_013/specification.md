# Feature: HelpFormatter Raw Text Section Bypass (write_raw_section)

## Requirements
1. Add `write_raw_section(self, name: str, raw_content: str) -> None` to `HelpFormatter`.
2. Formats a section heading and writes unmodified raw content preserving exact user formatting.
