# Feature: Context Error Callbacks (call_on_error)

## Motivation
Click provides `call_on_close` which triggers unconditionally on context teardown. However, CLI developers frequently need error-specific hooks (e.g. error reporting, logging, telemetry) that execute only when an exception occurs during callback execution.

## Requirements
1. In `Context.__init__` (`src/click/core.py`), initialize `self._error_callbacks: List[Callable[[Context, Exception], Any]] = []`.
2. Add method `Context.call_on_error(self, f: Callable[..., Any]) -> Callable[..., Any]`:
   - Appends callback to `self._error_callbacks`.
   - Returns `f` for decorator usage.
3. In `Context.invoke`:
   - Catch unhandled exceptions around `__callback(*args, **kwargs)`.
   - When an exception occurs, invoke each registered callback as `cb(__self, exc)` before re-raising.
