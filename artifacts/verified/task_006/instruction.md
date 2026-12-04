# Task: Context-Manager Protocol Guard & `on_exit` Hook in `Context.with_resource`

Enhance `Context.with_resource` (`src/click/core.py`).

## Behavioral Contract
- Accept an optional keyword-only `on_exit: t.Optional[t.Callable[[], t.Any]] = None` parameter.
- Validate that `context_manager` implements both `__enter__` and `__exit__`; raise `TypeError` with a descriptive message if not.
- If `on_exit` is provided, validate that it is callable (raise `TypeError` otherwise) and register it on `self._exit_stack` BEFORE entering `context_manager`, so teardown executes `context_manager.__exit__` first and `on_exit()` second (LIFO).
- Return the value from `context_manager.__enter__()`.
