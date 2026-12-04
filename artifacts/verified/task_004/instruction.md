# Task: Parent-Scope Depth & `resilient_parsing` Isolation in `Context.find_object`

Extend `Context.find_object` (`src/click/core.py`) with optional `max_depth: t.Optional[int] = None` and `respect_resilient: bool = False` parameters.

## Behavioral Contract
- If `max_depth is not None` and `max_depth < 0`, raise `ValueError`.
- Walk from `self` upward through `parent`, stopping if `depth > max_depth`.
- When `respect_resilient=True` and `node.resilient_parsing` is `True`, skip `node` and continue to its parent (isolating completion/resilient contexts from mutating parent state).
- Return the closest matching `node.obj` of `object_type`, or `None` if not found.
