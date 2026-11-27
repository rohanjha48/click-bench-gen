# Feature: Conditional Required Options (required_if)

## Requirements
1. Add `required_if: Optional[Tuple[str, Any]] = None` to `click.Option` in `src/click/core.py`.
2. In `Parameter.handle_parse_result`, if `getattr(self, "required_if", None)` is specified:
   - Tuple format: `(other_param_name, expected_value)`
   - If `ctx.params.get(other_param_name) == expected_value` and value is None:
     Raise `click.MissingParameter(ctx=ctx, param=self, message=f"'{self.name}' is required when '{other_param_name}' is '{expected_value}'.")`
