# Feature-Task Synthesis & 3-Gate Verification Report
*Generated: 2026-11-28T11:54:29.927415+00:00 | Seed: `42` | Pinned Commit: `874ca2b`*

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
| **option_argument_extensions** | `3/3` | **100.0%** |
| **context_invocation_flow** | `3/3` | **100.0%** |
| **formatting_styling_output** | `3/3` | **100.0%** |
| **types_coercion_protocols** | `3/3` | **100.0%** |
| **shell_completion_introspection** | `3/3` | **100.0%** |

## 3. Multi-LLM Benchmark Leaderboard

| Model Family | Pass@1 (%) | Regression-Free (%) | Regression-Break (%) | Syntax Valid (%) | Avg Latency (s) | Avg Tokens |
|---|---|---|---|---|---|---|
| **claude-3-5-sonnet** | **0.0%** | 86.7% | 13.3% | 86.7% | 2.02s | 825 |
| **gpt-4o** | **0.0%** | 93.3% | 6.7% | 93.3% | 2.33s | 836 |
| **gemini-2.5-pro** | **0.0%** | 93.3% | 6.7% | 93.3% | 2.64s | 813 |
| **gpt-4o-mini** | **0.0%** | 73.3% | 26.7% | 73.3% | 1.23s | 724 |

## 4. Breakdown by Behavioral Archetype (Pass@1 %)

| Behavioral Archetype | claude-3-5-sonnet | gpt-4o | gemini-2.5-pro | gpt-4o-mini |
|---|---|---|---|---|
| **option_argument_extensions** | 0.0% | 0.0% | 0.0% | 0.0% |
| **context_invocation_flow** | 0.0% | 0.0% | 0.0% | 0.0% |
| **formatting_styling_output** | 0.0% | 0.0% | 0.0% | 0.0% |
| **types_coercion_protocols** | 0.0% | 0.0% | 0.0% | 0.0% |
| **shell_completion_introspection** | 0.0% | 0.0% | 0.0% | 0.0% |

## 5. Breakdown by Difficulty Tier (Pass@1 %)

| Difficulty Tier | claude-3-5-sonnet | gpt-4o | gemini-2.5-pro | gpt-4o-mini |
|---|---|---|---|---|
| **tier_1_easy** | 0.0% | 0.0% | 0.0% | 0.0% |
| **tier_2_medium** | 0.0% | 0.0% | 0.0% | 0.0% |
| **tier_3_hard** | 0.0% | 0.0% | 0.0% | 0.0% |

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
