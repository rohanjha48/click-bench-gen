# Task: Reject Malformed `--=val` / `-=val` Empty Option Names (`parser.py`)

Fix a parsing bug in `OptionParser._process_opts` (`src/click/parser.py`).

## Bug Behavior & Contract
- When an option token contains `"="` (`arg.split("=", 1)`), check if the option name after stripping prefix characters (`split_opt(long_opt)[1]`) is empty (e.g., `"--=foo"` or `"-=foo"`).
- Previously, `"-=foo"` fell through into `_match_short_opt` treating `'='` as a short option character, while `"--=foo"` reported `NoSuchOption("--")` instead of a malformed option usage error.
- Raise `BadOptionUsage(long_opt, f"Invalid empty option name in {arg!r}.")` whenever `split_opt(long_opt)[1] == ""` (unless `self.ignore_unknown_options` is `True`, in which case append `arg` to `state.largs`).
