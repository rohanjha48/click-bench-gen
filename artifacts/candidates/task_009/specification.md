# Feature: Dependent Options Chain with depends_on Validation

## Requirements
1. Add `depends_on: Optional[Sequence[str]] = None` to `click.Option` in `src/click/core.py`.
2. In `Parameter.handle_parse_result`, if `getattr(self, "depends_on", None)` is specified and `value` is truthy:
   - For each dependency name in `self.depends_on`:
     If not `ctx.params.get(dep)`:
       Raise `click.UsageError(f"Option '{self.name}' requires '--{dep}' to be specified.")`
