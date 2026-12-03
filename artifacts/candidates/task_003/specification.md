# Feature Request: Parameter.resolve_with_precedence()

## Problem Statement
Parameters need an explicit helper to inspect precedence across `COMMANDLINE`, `ENVIRONMENT`, `DEFAULT_MAP`, and `DEFAULT` without mutating context state.

## Requirements
1. Add `Parameter.resolve_with_precedence(self, ctx: Context, cli_value: t.Any = None, env: t.Optional[t.Mapping[str, str]] = None) -> t.Tuple[t.Any, ParameterSource]`.
2. Precedence order:
   - `cli_value` if not `None` -> `(cli_value, ParameterSource.COMMANDLINE)`
   - Non-empty envvar from `self.envvar` (str or sequence) or `ctx.auto_envvar_prefix` -> `(val, ParameterSource.ENVIRONMENT)`
   - `ctx.lookup_default(self.name)` if not `None` -> `(val, ParameterSource.DEFAULT_MAP)`
   - Fallback `(self.default, ParameterSource.DEFAULT)`
