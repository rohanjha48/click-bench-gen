# Feature: Regex-Validated String ParamType (RegexParamType)

## Requirements
1. Add `RegexParamType` class subclassing `ParamType` to `src/click/types.py`.
   - Constructor: `__init__(self, pattern: str, flags: int = 0, name: Optional[str] = None)`
   - Compile pattern with `re.compile(pattern, flags)`.
   - Name attribute defaults to `"regex"`.
2. Implement `convert(self, value: Any, param: Optional[Parameter], ctx: Optional[Context]) -> str`:
   - If `self.compiled.fullmatch(str(value))` is None:
     `self.fail(f"Value '{value}' does not match regex pattern '{self.pattern}'.", param, ctx)`
   - Return matched value.
3. Export alias `Regex = RegexParamType` in `types.py`.
