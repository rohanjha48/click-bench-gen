# Feature Request: Nested Dotted Key Lookup in Context.lookup_default()

## Problem Statement
`Context.lookup_default(name)` currently only performs a flat `default_map.get(name)` lookup, preventing hierarchical `default_map` configurations (e.g. `{"db": {"host": "localhost"}}`) from resolving dotted names such as `"db.host"`.

## Requirements
1. If `name` exists directly in `self.default_map`, preserve flat-key precedence.
2. Otherwise, if `"."` is in `name`, traverse nested mappings segment by segment.
3. Return `None` if any intermediate segment is missing or not a mapping.
4. Preserve `call=True` / `call=False` callable evaluation behavior on the resolved leaf value.
