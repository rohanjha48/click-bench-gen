# Feature: Context Execution Result Interceptors

## Requirements
1. Add `Context.add_result_interceptor(self, fn: Callable[[Context, Any], Any]) -> None`.
2. Intercept and transform the return value of `Context.invoke`.
