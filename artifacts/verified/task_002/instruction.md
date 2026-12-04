# Task: Implement `KeyValueParamType` in `click.types`

Add `KeyValueParamType(ParamType)` to `src/click/types.py` (with `name = "key_value"`).

## Behavioral Contract
- Accept `sep: str = "="` and `allow_empty_value: bool = False` in `__init__`.
- Pass through an existing 2-tuple `(str, str)` when the key is non-empty (and value is non-empty unless `allow_empty_value=True`).
- Split string inputs on the first occurrence of `self.sep`, stripping whitespace from the key.
- Fail with `BadParameter` if `self.sep` is missing, the key is empty, or the value is empty when `allow_empty_value=False`.
- Expose `"sep"` and `"allow_empty_value"` in `to_info_dict()`.
