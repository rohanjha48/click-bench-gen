# Feature Request: StrictARNPartsParamType Returning Parsed Components

## Problem Statement
Commands inspecting account IDs and resource identifiers from ARN options need `convert()` to return a validated component dictionary rather than re-splitting strings.

## Requirements
1. Add `StrictARNPartsParamType(ParamType)` in `src/click/types.py` with `name = "arn_parts"`.
2. Support `allow_empty_account: bool = False`.
3. Validate `account_id` is 12 ASCII digits (unless `allow_empty_account=True` and empty), `partition in {"aws", "aws-cn", "aws-us-gov"}`, and `resource` is non-empty.
4. Return `{"partition": ..., "service": ..., "region": ..., "account_id": ..., "resource": ...}` or raise `click.BadParameter`.
