# Feature-Task Synthesis & Verification Report
*Seed: `42` | Pinned Commit: `874ca2b`*

## 1. Verification Yield Funnel

| Stage / Gate | Count | Percentage | Criterion |
|---|---|---|---|
| **1. Candidates Synthesized** | `19` | 100.0% | 7 archetypes x 3 difficulty tiers |
| **2. Gate 1 Passed (F2P)** | `19` | 100.0% | Feature tests fail on unmodified baseline |
| **3. Gate 2 Passed (Correctness)** | `19` | 100.0% | Feature tests pass with 0 baseline regressions |
| **4. Gate 3 Passed (Mutation Kill)** | `19` | 100.0% | AST mutant killed by feature tests |
| **5. Verified Suite** | `19` | **100.0%** | Passed all 3 gates |

## 2. Mutation Testing

- **Mean Mutation Kill Rate**: **96.5%** (412/427 mutants killed)
- **Threshold**: Each task test suite must fail under syntax-valid AST mutations targeting modified lines.

### Mutation Kill Rate by Difficulty Tier
| Difficulty Tier | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **tier_2_medium** | `166/171` | **97.1%** |
| **tier_3_hard** | `118/124` | **95.2%** |
| **tier_1_easy** | `128/132` | **97.0%** |

### Mutation Kill Rate by Behavioral Archetype
| Behavioral Archetype | Killed / Tested | Kill Rate (%) |
|---|---|---|
| **custom_param_type** | `113/117` | **96.6%** |
| **context_passing** | `38/38` | **100.0%** |
| **shell_completion** | `35/38` | **92.1%** |
| **error_formatting** | `65/68` | **95.6%** |
| **lifecycle_hooks** | `58/61` | **95.1%** |
| **help_and_formatting** | `54/56` | **96.4%** |
| **testing_and_io** | `49/49` | **100.0%** |

## 3. Multi-LLM Benchmark Leaderboard

| Model Family | Valid Coverage | Status | Mean Pass Over Seeds (%) | Pass@1 Seed 42 (%) | Pass@3 (%) | Regression-Free (%) | Regression-Break (%) | Syntax Valid (%) | Avg Latency (s) | Avg Tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| **gemini:gemini-3.5-flash** | 14/19 tasks; 42/57 runs | QUOTA-LIMITED: 14/19 tasks valid | **78.6%** | 71.4% | 85.7% | 100.0% | 0.0% | 100.0% | 13.31s | 9274 |
| **gemini:gemini-3.5-flash-lite** | 19/19 tasks; 57/57 runs | OK | **56.1%** | 57.9% | 68.4% | 98.2% | 1.8% | 94.7% | 6.73s | 9370 |

## 4. Breakdown by Behavioral Archetype (Mean Pass Over Seeds / Seed-42 Pass@1 / Pass@3)

| Behavioral Archetype | gemini:gemini-3.5-flash (14/19 tasks, 42/57 runs [QUOTA-LIMITED]) | gemini:gemini-3.5-flash-lite (19/19 tasks, 57/57 runs) |
|---|---|---|
| **custom_param_type** | 55.6% / 33.3% / 66.7% | 11.1% / 33.3% / 33.3% |
| **context_passing** | 100.0% / 100.0% / 100.0% | 100.0% / 100.0% / 100.0% |
| **shell_completion** | 66.7% / 66.7% / 66.7% | 55.6% / 66.7% / 66.7% |
| **error_formatting** | 77.8% / 66.7% / 100.0% | 66.7% / 66.7% / 66.7% |
| **lifecycle_hooks** | 100.0% / 100.0% / 100.0% | 77.8% / 66.7% / 100.0% |
| **help_and_formatting** | n/a | 50.0% / 50.0% / 50.0% |
| **testing_and_io** | n/a | 16.7% / 0.0% / 50.0% |

## 5. Breakdown by Difficulty Tier (Mean Pass Over Seeds / Seed-42 Pass@1 / Pass@3)

| Difficulty Tier | gemini:gemini-3.5-flash (14/19 tasks, 42/57 runs [QUOTA-LIMITED]) | gemini:gemini-3.5-flash-lite (19/19 tasks, 57/57 runs) |
|---|---|---|
| **tier_2_medium** | 75.0% / 50.0% / 100.0% (4/6 tasks) | 27.8% / 33.3% / 66.7% (6/6 tasks) |
| **tier_3_hard** | 0.0% / 0.0% / 0.0% (2/4 tasks) | 0.0% / 0.0% / 0.0% (4/4 tasks) |
| **tier_1_easy** | 100.0% / 100.0% / 100.0% (8/9 tasks) | 100.0% / 100.0% / 100.0% (9/9 tasks) |

## 5b. Held-Out Validation (Out-of-Sample Seeds 45, 46, 47)

Tiers above were calibrated exclusively on `split="calibration"` (seeds 42-44). Held-out seeds test whether out-of-sample difficulty separation (`easy > medium > hard`) holds without touching any tier label.

| Model Family | Valid Coverage | Status | Mean Pass (%) | Easy | Medium | Hard | Ordering (`easy > medium > hard`) |
|---|---|---|---|---|---|---|---|
| **gemini:gemini-3.5-flash** | 0/19 tasks; 0/57 runs | QUOTA-LIMITED: 0/19 tasks valid | **n/a** | n/a (0/9) | n/a (0/6) | n/a (0/4) | **INCOMPLETE COVERAGE** |
| **gemini:gemini-3.5-flash-lite** | 19/19 tasks; 57/57 runs | OK | **59.6%** | 100.0% (9/9) | 27.8% (6/6) | 16.7% (4/4) | **HOLDS** |

- **Held-Out Ordering Summary**: gemini-3.5-flash: ordering cannot be verified due to incomplete tier coverage (0/19 valid tasks, QUOTA-LIMITED: 0/19 tasks valid). gemini-3.5-flash-lite: easy (100.0%) > medium (27.8%) > hard (16.7%) HOLDS (19/19 tasks).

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
