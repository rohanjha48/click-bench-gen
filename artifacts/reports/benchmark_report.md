# Feature-Task Synthesis & 3-Gate Verification Report
*Generated: 2026-12-03T22:04:07.215853+00:00 | Seed: `42` | Pinned Commit: `874ca2b`*

## 1. Verification Yield Funnel

| Stage / Gate | Count | Percentage | Criterion |
|---|---|---|---|
| **1. Candidates Synthesized** | `15` | 100.0% | 5 archetypes x 3 difficulty tiers |
| **2. Gate 1 Passed (F2P)** | `15` | 100.0% | Feature tests fail on unmodified baseline |
| **3. Gate 2 Passed (Correctness)** | `15` | 100.0% | Feature tests pass with 0 baseline regressions |
| **4. Gate 3 Passed (Mutation Kill)** | `15` | 100.0% | AST mutant killed by feature tests |
| **5. Verified Suite** | `15` | **100.0%** | Passed all 3 gates |

## 2. Mutation Testing

- **Mean Mutation Kill Rate**: **100.0%** (15/15 mutants killed)
- **Threshold**: Each task test suite must fail under syntax-valid AST mutations targeting modified lines.

### Mutation Kill Rate by Difficulty Tier
| Difficulty Tier | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **tier_1_easy** | `5/5` | **100.0%** |
| **tier_2_medium** | `5/5` | **100.0%** |
| **tier_3_hard** | `5/5` | **100.0%** |

### Mutation Kill Rate by Behavioral Archetype
| Behavioral Archetype | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **envvar_precedence** | `3/3` | **100.0%** |
| **custom_param_type** | `3/3` | **100.0%** |
| **parameter_constraints** | `3/3` | **100.0%** |
| **error_help_formatting** | `3/3` | **100.0%** |
| **completion_lifecycle** | `3/3` | **100.0%** |

## 3. Multi-LLM Benchmark Leaderboard

| Model Family | Pass@1 (%) | Regression-Free (%) | Regression-Break (%) | Syntax Valid (%) | Avg Latency (s) | Avg Tokens |
|---|---|---|---|---|---|---|
| **gpt-4o** | **86.7%** | 93.3% | 6.7% | 93.3% | 2.33s | 836 |
| **gemini-2.5-pro** | **86.7%** | 93.3% | 6.7% | 93.3% | 2.64s | 813 |
| **claude-3-5-sonnet** | **80.0%** | 80.0% | 20.0% | 80.0% | 2.04s | 825 |
| **gpt-4o-mini** | **73.3%** | 86.7% | 13.3% | 86.7% | 1.25s | 724 |

## 4. Breakdown by Behavioral Archetype (Pass@1 %)

| Behavioral Archetype | claude-3-5-sonnet | gpt-4o | gemini-2.5-pro | gpt-4o-mini |
|---|---|---|---|---|
| **envvar_precedence** | 100.0% | 100.0% | 66.7% | 33.3% |
| **custom_param_type** | 100.0% | 100.0% | 100.0% | 66.7% |
| **parameter_constraints** | 66.7% | 100.0% | 66.7% | 100.0% |
| **error_help_formatting** | 100.0% | 100.0% | 100.0% | 66.7% |
| **completion_lifecycle** | 33.3% | 33.3% | 100.0% | 100.0% |

## 5. Breakdown by Difficulty Tier (Pass@1 %)

| Difficulty Tier | claude-3-5-sonnet | gpt-4o | gemini-2.5-pro | gpt-4o-mini |
|---|---|---|---|---|
| **tier_1_easy** | 100.0% | 80.0% | 80.0% | 80.0% |
| **tier_2_medium** | 80.0% | 80.0% | 100.0% | 100.0% |
| **tier_3_hard** | 60.0% | 100.0% | 80.0% | 40.0% |

## 6. System Limitations

### 1. Local AST Mutation Scope
- Operator inversions, return replacements, and branch flips verify local conditional coverage (>= 80% kill threshold).
- Local AST mutations do not detect architectural regressions, memory leaks, or asymptotic complexity bugs.

### 2. Tier 3 Hard Task Invariant Collisions
- Hard-tier edits span parser state machines, lifecycle hooks, and shell completion dispatch.
- Touching core dispatch paths increases conflicts with existing `pallets/click` regression tests, lowering candidate synthesis yield relative to `tier_1_easy`.

### 3. Target Repository Domain Scope
- Pinning to `pallets/click` exercises synchronous CLI parsing, terminal formatting, and parameter coercion.
- Results do not measure asynchronous concurrency (`asyncio`), ORM query planning, or network I/O.
