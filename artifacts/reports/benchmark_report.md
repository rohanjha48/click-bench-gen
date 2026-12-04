# Feature-Task Synthesis & 3-Gate Verification Report
*Seed: `42` | Pinned Commit: `874ca2b`*

## 1. Verification Yield Funnel

| Stage / Gate | Count | Percentage | Criterion |
|---|---|---|---|
| **1. Candidates Synthesized** | `15` | 100.0% | 5 archetypes x 3 difficulty tiers |
| **2. Gate 1 Passed (F2P)** | `15` | 100.0% | Feature tests fail on unmodified baseline |
| **3. Gate 2 Passed (Correctness)** | `15` | 100.0% | Feature tests pass with 0 baseline regressions |
| **4. Gate 3 Passed (Mutation Kill)** | `15` | 100.0% | AST mutant killed by feature tests |
| **5. Verified Suite** | `15` | **100.0%** | Passed all 3 gates |

## 2. Mutation Testing

- **Mean Mutation Kill Rate**: **94.5%** (154/163 mutants killed)
- **Threshold**: Each task test suite must fail under syntax-valid AST mutations targeting modified lines.

### Mutation Kill Rate by Difficulty Tier
| Difficulty Tier | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **tier_1_easy** | `56/61` | **91.8%** |
| **tier_2_medium** | `48/50` | **96.0%** |
| **tier_3_hard** | `50/52` | **96.2%** |

### Mutation Kill Rate by Behavioral Archetype
| Behavioral Archetype | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **custom_param_type** | `70/76` | **92.1%** |
| **context_passing** | `22/22` | **100.0%** |
| **shell_completion** | `24/25` | **96.0%** |
| **error_formatting** | `18/18` | **100.0%** |
| **lifecycle_hooks** | `20/22` | **90.9%** |

## 3. Multi-LLM Benchmark Leaderboard

| Model Family | Pass@1 (%) | Regression-Free (%) | Regression-Break (%) | Syntax Valid (%) | Avg Latency (s) | Avg Tokens |
|---|---|---|---|---|---|---|
| **gemini:gemini-3.5-flash-lite** | **66.7%** | 97.6% | 2.4% | 95.1% | 8.55s | 10348 |
| **gemini:gemini-3.5-flash** | **57.1%** | 100.0% | 0.0% | 100.0% | 23.9s | 11116 |

## 4. Breakdown by Behavioral Archetype (Pass@1 %)

| Behavioral Archetype | gemini:gemini-3.5-flash | gemini:gemini-3.5-flash-lite |
|---|---|---|
| **custom_param_type** | 33.3% | 33.3% |
| **context_passing** | 100.0% | 100.0% |
| **shell_completion** | 0.0% | 66.7% |
| **error_formatting** | None% | 66.7% |
| **lifecycle_hooks** | None% | 66.7% |

## 5. Breakdown by Difficulty Tier (Pass@1 %)

| Difficulty Tier | gemini:gemini-3.5-flash | gemini:gemini-3.5-flash-lite |
|---|---|---|
| **tier_1_easy** | 33.3% | 60.0% |
| **tier_2_medium** | 100.0% | 100.0% |
| **tier_3_hard** | 50.0% | 40.0% |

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
