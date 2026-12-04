# Task: Suppress `hidden=True` Options in `NoSuchOption` Suggestions (`parser.py`)

Fix an information-leak bug in `OptionParser._match_long_opt` (`src/click/parser.py`).

## Bug Behavior & Contract
- Previously, typing a mistyped flag close to a `hidden=True` option caused `NoSuchOption` to suggest the hidden option (`Did you mean --secret-opt?`).
- Filter candidates passed to `difflib.get_close_matches` to exclude any option where `getattr(option.obj, "hidden", False)` is truthy.
- Keep close-match suggestions working normally for visible (`hidden=False`) options and raise `NoSuchOption` cleanly.
