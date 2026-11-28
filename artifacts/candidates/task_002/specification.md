# Feature: Context Error Callbacks (`Context.call_on_error`)

`Context.call_on_close` fires unconditionally on teardown. Exception-only cleanup or error reporting hooks cannot register cleanly without wrapping the callback.

## Requirements
1. In `Context.__init__` (`src/click/core.py`), initialize `self._error_callbacks: List[Callable[[Context, Exception], Any]] = []`.
2. Add `Context.call_on_error(self, f: Callable[..., Any]) -> Callable[..., Any]`:
   - Append `f` to `self._error_callbacks`.
   - Return `f` so it works as a decorator.
3. In `Context.invoke`:
   - Catch unhandled `Exception` instances raised by `__callback(*args, **kwargs)`.
   - Invoke each registered callback as `cb(__self, exc)` (ignoring secondary callback exceptions), then re-raise the original exception.
