# Deterministic Feature-Task Synthesis & 3-Gate Verification Benchmark Report
*Generated: 2026-11-27T17:25:18.060517+00:00 | Seed: `42` | Pinned Commit: `874ca2b`*

## 1. Executive Summary & Verification Yield Funnel

| Stage / Gate | Count | Percentage | Description |
|---|---|---|---|
| **1. Candidates Synthesized** | `15` | 100.0% | Synthesized across 5 archetypes × 3 difficulty tiers |
| **2. Gate 1 Passed (F2P Invariance)** | `15` | 100.0% | Verified failing on clean baseline (Fail-to-Pass) |
| **3. Gate 2 Passed (Reference Solution)** | `15` | 100.0% | 100% feature test pass + zero existing test regressions |
| **4. Gate 3 Passed (Mutation Resistance)** | `15` | 100.0% | Injected AST mutant successfully killed by test suite |
| **5. Verified Suite Retained** | `15` | **100.0%** | High-confidence benchmark suite retention |

## 2. Mutation Testing & Test Discrimination Analysis

- **Mean Mutation Kill Rate**: **100.0%** (15/15 mutants killed)
- **Evaluation Standard**: Every candidate must reject syntax-valid AST alterations targeting the exact modified lines to ensure tests are non-vacuous and discriminating.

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

## 6. System Limitations & Failure Mode Analysis

A rigorous benchmark must be transparent about its architectural boundaries, failure modes, and threat model. The following 3 core limitations define `click-bench-gen`:

### 1. AST Mutation Scope vs High-Level Semantics
- **Observation**: NodeTransformer operator inversions, return-value replacements, and statement drops achieve high kill rates (>= 80%) on local logical invariants.
- **Limitation**: Local AST node mutations cannot detect higher-level architectural design mismatches, subtle performance degradations, memory leak vectors, or documentation inaccuracies that do not trigger explicit test failures.

### 2. Tier 3 Hard Task Synthesis Yield & Invariant Collisions
- **Observation**: Hard tier tasks require multi-method coordinated modifications across parser state machines, lifecycle hooks, and nested shell-completion dispatch.
- **Limitation**: When synthesized modifications touch core dispatch loops, they risk colliding with historical regression tests in `pallets/click` (e.g. legacy context wrapping or chained command edge cases). Consequently, raw synthesis yield drops on Hard tier candidates compared to single-method Easy tier tasks.

### 3. Repository Paradigm Specificity
- **Observation**: `pallets/click` is an industry-standard, synchronous, decorator-driven command-line framework.
- **Limitation**: Benchmarking models exclusively on `pallets/click` favors models adept at synchronous control flow, AST parsing, and CLI formatting abstractions. It does not evaluate asynchronous concurrency (e.g. asyncio / trio), distributed consensus, ORM query optimization, or high-throughput network I/O paradigms.
