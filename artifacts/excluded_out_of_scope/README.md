# Excluded Out-of-Scope Bug-Fix Tasks (`task_018`–`task_022`)

Per the **Innodata AI Hackathon — Track 1 (Coding Task Factory)** participant guide, **bug-fix tasks are out of scope**; benchmark tasks must test **new feature development or changes to existing behaviour**.

During pre-submission alignment review of the initial 24-task suite, five tasks were confirmed to be pure bug fixes and moved here unchanged rather than rewritten or hidden:

| Task ID | Previous Archetype | Target File | Symbol | Why Excluded |
|---|---|---|---|---|
| `task_018` | `help_and_formatting` | `src/click/utils.py` | `make_default_short_help` | Bug fix for single-word truncation and `max_length < 4` upper-bound overflow (`Bugfix` in title/instruction) |
| `task_019` | `option_parsing_bugfix` | `src/click/parser.py` | `OptionParser._match_long_opt` | Bug fix suppressing `hidden=True` options in `Did you mean` suggestions |
| `task_020` | `option_parsing_bugfix` | `src/click/parser.py` | `OptionParser._process_opts` | Bug fix rejecting malformed `--=val` / `-=val` empty option names |
| `task_021` | `option_parsing_bugfix` | `src/click/parser.py` | `OptionParser._match_short_opt` | Bug fix stripping `=` in `-o=val` and rejecting `-v=val` short flags |
| `task_022` | `testing_and_io` | `src/click/utils.py` | `LazyFile.close` | Bug fix clearing closed `_f` handle so `LazyFile` supports reopening |

## Preservation & Task ID Stability

- All Harbor packages (`verified/`), candidate inputs (`candidates/`), AST mutation records and stdout logs (`evidence/`, `harbor_runs/`, `evidence_harbor/`), and per-task LLM benchmark logs (`benchmark_runs/`) for `task_018`–`task_022` are preserved verbatim in this directory for auditability.
- Remaining verified feature tasks (`task_001`–`task_019` contiguous — **19 tasks** across **7 archetypes**) had the two trailing `testing_and_io` tasks renumbered (`task_023 -> task_018`, `task_024 -> task_019`) as recorded in `artifacts/task_id_map.json`.
