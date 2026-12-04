# Task: Callable Guard & `*args/**kwargs` Forwarding in `Context.call_on_close`

Enhance `Context.call_on_close` (`src/click/core.py`).

## Behavioral Contract
- Accept `f: t.Callable[..., t.Any], *args: t.Any, **kwargs: t.Any`.
- Validate that `f` is callable; raise `TypeError` immediately if not.
- Register `f(*args, **kwargs)` with `self._exit_stack.callback(f, *args, **kwargs)` so teardown invokes `f` with the provided positional and keyword arguments in LIFO order, and return `f`.
