# Feature Request: Key=Value Shell Completion Helper

## Problem Statement
CLI options accepting `key=value` tags need dynamic completion for both keys (excluding already-provided keys in `ctx.params`) and allowed values after `=`.

## Requirements
1. Add `complete_key_value_pairs(schema: t.Mapping[str, t.Sequence[str]], param_name: str = "tag")` in `src/click/shell_completion.py`.
2. When `"="` is not in `incomplete`: suggest `f"{k}="` `CompletionItem` entries for keys starting with `incomplete`, excluding keys already present in `ctx.params.get(param_name, ())`.
3. When `"="` is in `incomplete`: split `key, _, val_prefix = incomplete.partition("=")` and return `CompletionItem(f"{key}={v}", help=f"{key} value")` for matching values.
