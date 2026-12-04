# Task: Hierarchical `default_map` Precedence in `Context.lookup_default`

Enhance `Context.lookup_default(self, name: str, call: bool = True)` (`src/click/core.py`) to support parent `default_map` fallback when a child context does not define `name`.

## Behavioral Contract
- If `self.default_map` contains `name`, return it (calling it if `call=True` and `callable(value)`), preserving exact local precedence even if the mapped value is `None` or falsy.
- If `name` is not in `self.default_map` (or `self.default_map is None`), walk `self.parent` up the context chain and check each ancestor's `default_map` for `name` (applying `call` if callable).
- Return `None` if no context in the chain defines `name` in `default_map`.
