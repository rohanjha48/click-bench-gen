# Task: Per-Element `BadParameter` Context Propagation in `click.Tuple.convert`

Enhance `click.Tuple.convert` (`src/click/types.py`) to validate iterable inputs safely and attach 1-based element position context on element conversion failures.

## Behavioral Contract
- If `value` is not an iterable (or is a bare `str`/`bytes` when `len(self.types) != 1`), fail with `BadParameter`.
- When `len(value) != len(self.types)`, preserve the standard arity mismatch `BadParameter`.
- Convert each `(ty, item)` element in order. If an element raises `BadParameter`, re-raise a `BadParameter` whose message includes the 1-based element index (e.g., `"Element 2: ..."`) and preserves `param` and `ctx`.
