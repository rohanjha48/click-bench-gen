# Task: Sibling `ctx.params` Forwarding in `Parameter.shell_complete`

Update `Parameter.shell_complete(self, ctx, incomplete)` (`src/click/core.py`) so custom `shell_complete` callbacks receive sibling parameter values already parsed on the command line.

## Behavioral Contract
- Before invoking `self._custom_shell_complete(ctx, self, incomplete)`:
  - For each sibling parameter in `ctx.command.get_params(ctx)` whose `name` is not already in `ctx.params` and has a non-`None` default (when `ctx.command` is available), populate `ctx.params.setdefault(p.name, default_val)` (calling callable defaults if needed).
- Preserve string-to-`CompletionItem` coercion for custom callback results.
