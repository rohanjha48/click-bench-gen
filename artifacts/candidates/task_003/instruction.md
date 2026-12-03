# Feature Request: ScopedARNListParamType for Comma-Separated ARNs

## Problem Statement
Batch deployment commands accept comma-separated ARN lists that require per-item service allowlisting, region enforcement, and order-preserving deduplication.

## Requirements
1. Add `ScopedARNListParamType(ParamType)` in `src/click/types.py` with `name = "arn_list"`.
2. Accept `allowed_services: t.Optional[t.Sequence[str]] = None` and `require_region: bool = True`.
3. Parse comma-separated ARN strings (or lists), validate each item, enforce `allowed_services` and `require_region`, deduplicate normalized ARNs in order, and raise `click.BadParameter` on empty lists or invalid items.
