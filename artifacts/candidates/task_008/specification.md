# Feature Request: make_context_completer() Reading ctx.params

## Problem Statement
Subcommands often need autocomplete candidates for one option to depend on the already-parsed value of another parameter in `ctx.params`.

## Requirements
1. Add `make_context_completer(mapping: t.Mapping[str, t.Sequence[t.Tuple[str, str]]], param_name: str = "env")` in `src/click/shell_completion.py`.
2. Read `ctx.params.get(param_name)` to select candidate `(value, help)` pairs (returning `[]` if `ctx` is `None` or the key is absent).
3. Filter by `incomplete` prefix and return `CompletionItem(val, help=desc)` objects.
