# Feature: Bounded Numeric Range ParamType (BoundedNumber)

## Requirements
1. Add `BoundedNumber` subclassing `ParamType` in `src/click/types.py`.
   - Arguments: `min_val: Optional[float] = None`, `max_val: Optional[float] = None`, `num_type: type = int`.
2. Convert value to `self.num_type`.
3. If `< min_val` or `> max_val`, raise `self.fail()`.
