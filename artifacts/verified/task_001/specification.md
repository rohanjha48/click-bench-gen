# Feature Request: Context.resolve_envvar_name()

## Problem Statement
Callers inspecting auto-generated environment variable names currently duplicate `auto_envvar_prefix` uppercasing and hyphen-to-underscore normalization logic outside `Context`.

## Requirements
1. Add `Context.resolve_envvar_name(self, param_name: str) -> t.Optional[str]`.
2. Return `None` when `self.auto_envvar_prefix` is `None` or `param_name` is empty/whitespace.
3. Otherwise return `f"{self.auto_envvar_prefix}_{param_name.strip().upper().replace('-', '_')}"`.
