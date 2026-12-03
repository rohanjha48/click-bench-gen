# Feature Request: ARNParamType for Fake AWS ARN Parsing

## Problem Statement
CLI options accepting AWS-style ARNs (`arn:<partition>:<service>:<region>:<account-id>:<resource>`) lack a built-in `click.ParamType` to validate structure and normalize casing.

## Requirements
1. Add `ARNParamType(ParamType)` in `src/click/types.py` with `name = "arn"`.
2. `convert(self, value, param, ctx)` must:
   - Require 6 colon-separated segments starting with `"arn"`.
   - Validate `partition` is in `{"aws", "aws-cn", "aws-us-gov"}`.
   - Reject empty `service` or empty `resource`.
   - Return the normalized lowercase string (preserving resource casing after segment 5).
   - Raise `self.fail(...)` (`click.BadParameter`) on malformed segments, invalid partitions, or missing resource IDs.
