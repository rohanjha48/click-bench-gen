# Feature-Task Synthesis & 3-Gate Verification Report
*Seed: `42` | Pinned Commit: `874ca2b`*

## 1. Verification Yield Funnel

| Stage / Gate | Count | Percentage | Criterion |
|---|---|---|---|
| **1. Candidates Synthesized** | `24` | 100.0% | 5 archetypes x 3 difficulty tiers |
| **2. Gate 1 Passed (F2P)** | `24` | 100.0% | Feature tests fail on unmodified baseline |
| **3. Gate 2 Passed (Correctness)** | `24` | 100.0% | Feature tests pass with 0 baseline regressions |
| **4. Gate 3 Passed (Mutation Kill)** | `24` | 100.0% | AST mutant killed by feature tests |
| **5. Verified Suite** | `24` | **100.0%** | Passed all 3 gates |

## 2. Mutation Testing

- **Mean Mutation Kill Rate**: **96.0%** (529/551 mutants killed)
- **Threshold**: Each task test suite must fail under syntax-valid AST mutations targeting modified lines.

### Mutation Kill Rate by Difficulty Tier
| Difficulty Tier | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **tier_3_hard** | `193/202` | **95.5%** |
| **tier_1_easy** | `251/260` | **96.5%** |
| **tier_2_medium** | `85/89` | **95.5%** |

### Mutation Kill Rate by Behavioral Archetype
| Behavioral Archetype | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **custom_param_type** | `113/117` | **96.6%** |
| **context_passing** | `38/38` | **100.0%** |
| **shell_completion** | `35/38` | **92.1%** |
| **error_formatting** | `65/68` | **95.6%** |
| **lifecycle_hooks** | `58/61` | **95.1%** |
| **help_and_formatting** | `92/96` | **95.8%** |
| **option_parsing_bugfix** | `74/79` | **93.7%** |
| **testing_and_io** | `54/54` | **100.0%** |

## 3. Multi-LLM Benchmark Leaderboard

| Model Family | Pass@1 (%) | Regression-Free (%) | Regression-Break (%) | Syntax Valid (%) | Avg Latency (s) | Avg Tokens |
|---|---|---|---|---|---|---|
| **gemini:gemini-3.5-flash-lite** | **62.5%** | 98.6% | 1.4% | 95.8% | 6.15s | 9194 |
| **gemini:gemini-3.5-flash** | **57.1%** | 100.0% | 0.0% | 100.0% | 21.29s | 11116 |

## 4. Breakdown by Behavioral Archetype (Pass@1 %)

| Behavioral Archetype | gemini:gemini-3.5-flash | gemini:gemini-3.5-flash-lite |
|---|---|---|
| **custom_param_type** | 33.3% | 33.3% |
| **context_passing** | 100.0% | 100.0% |
| **shell_completion** | 0.0% | 66.7% |
| **error_formatting** | None% | 66.7% |
| **lifecycle_hooks** | None% | 66.7% |
| **help_and_formatting** | None% | 33.3% |
| **option_parsing_bugfix** | None% | 100.0% |
| **testing_and_io** | None% | 33.3% |

## 5. Breakdown by Difficulty Tier (Pass@1 %)

| Difficulty Tier | gemini:gemini-3.5-flash | gemini:gemini-3.5-flash-lite |
|---|---|---|
| **tier_3_hard** | 0.0% | 0.0% |
| **tier_1_easy** | 100.0% | 100.0% |
| **tier_2_medium** | None% | 0.0% |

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
