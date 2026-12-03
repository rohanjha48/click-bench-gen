# Feature Request: make_prefix_completer() for CompletionItem Filtering

## Problem Statement
Options needing dynamic `shell_complete` callbacks with help metadata currently re-implement prefix matching on `CompletionItem`.

## Requirements
1. Add `make_prefix_completer(choices: t.Mapping[str, str]) -> t.Callable[[Context, Parameter, str], t.List[CompletionItem]]` in `src/click/shell_completion.py`.
2. Return `CompletionItem(key, help=help_text)` for every key whose lowercase form starts with `incomplete.lower()`.
