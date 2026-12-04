"""Multi-LLM Pass@1 and regression benchmark evaluator."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import random
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from click_bench.config import (
    BehavioralArchetype,
    BenchmarkRecord,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    load_task_candidate_from_harbor_dir,
)
from click_bench.worktree_eval import GitWorktreeSandbox
from click_bench.security import redact_secrets


def _get_task_seed(model_name: str, task_id: str, seed: int) -> int:
    """Generate a deterministic, task-and-model specific integer seed.

    Avoids Python process siphash randomness and cross-task RNG correlation.
    """
    key = f"{model_name}:{task_id}:{seed}".encode("utf-8")
    digest = hashlib.sha256(key).hexdigest()
    return int(digest[:8], 16)


class ModelPromptBuilder:
    """Builds structured system and user prompts for code synthesis.

    Guarantees evaluated models only receive the feature specification and
    relevant source file references, never solution, test, or mutant patches.
    """

    @staticmethod
    def build_prompt(
        candidate: TaskCandidate,
        target_repo_path: Optional[Path] = None,
    ) -> str:
        ast_ctx = candidate.ast_context
        ctx_summary = ""
        if ast_ctx:
            ctx_summary = f"""
## AST Target Context
- Target Kind: {ast_ctx.get('kind', 'unknown')}
- Target Symbol: {ast_ctx.get('name', 'unknown')}
- File: {ast_ctx.get('file', 'unknown')}
- Line Range: {ast_ctx.get('lines', [])}
- Docstring: {ast_ctx.get('docstring', 'None')}
"""
            if "methods" in ast_ctx:
                ctx_summary += "- Existing Methods:\n"
                for m_name, m_info in list(ast_ctx["methods"].items())[:8]:
                    ctx_summary += f"  - `{m_name}({', '.join(m_info.get('args', []))})`\n"

        source_info = ""
        if target_repo_path:
            for tf in candidate.target_files:
                tf_path = target_repo_path / tf
                if tf_path.exists():
                    source_info += f"\n- Relevant file to modify: `{tf}`\n"

        prompt = f"""You are a principal Python engineer working on the pallets/click repository.
Implement the following feature according to the specification.

{candidate.specification}

{ctx_summary}
{source_info}

## Output Format
Return a unified diff patch (`git diff` format) that can be applied with `git apply`.
Ensure you only touch the necessary files in `src/click/` and maintain backward compatibility.
Do NOT modify existing public APIs destructively.
Wrap your patch in a ```diff code block.
"""
        return prompt


class ModelSolver:
    """Solver interface for real LLM APIs (requires API keys; no simulation)."""

    def __init__(self, model_name: str, config: PipelineConfig):
        self.model_name = model_name
        self.config = config

    def solve(self, candidate: TaskCandidate, seed: int) -> Tuple[str, int, float]:
        """Generate a solution patch for candidate task.

        Returns:
            (patch_string, tokens_used, elapsed_seconds)
        """
        t0 = time.perf_counter()
        task_seed = _get_task_seed(self.model_name, candidate.task_id, seed)
        rng = random.Random(task_seed)

        # Check for real API keys if requested
        if self.model_name.startswith("openai:") and os.environ.get("OPENAI_API_KEY"):
            patch, tokens = self._call_openai(candidate)
            elapsed = max(0.01, time.perf_counter() - t0)
        elif self.model_name.startswith("anthropic:") and os.environ.get("ANTHROPIC_API_KEY"):
            patch, tokens = self._call_anthropic(candidate)
            elapsed = max(0.01, time.perf_counter() - t0)
        elif self.model_name.startswith("gemini:") and os.environ.get("GEMINI_API_KEY"):
            patch, tokens = self._call_gemini(candidate)
            elapsed = max(0.01, time.perf_counter() - t0)
        else:
            raise RuntimeError(
                f"Real API key required for model '{self.model_name}'. "
                "Simulated model evaluation has been removed."
            )

        return patch, tokens, elapsed

    def _call_openai(self, candidate: TaskCandidate) -> Tuple[str, int]:
        try:
            # pyrefly: ignore[missing-import]
            import openai
            client = openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"), timeout=30.0)
            prompt = ModelPromptBuilder.build_prompt(candidate, self.config.target_repo)
            actual_model = self.model_name.replace("openai:", "")

            kwargs: Dict[str, Any] = {
                "model": actual_model,
                "messages": [
                    {"role": "system", "content": "You are a senior systems programmer. Return only git unified diff patches."},
                    {"role": "user", "content": prompt},
                ],
            }
            if actual_model.startswith("o1") or actual_model.startswith("o3"):
                kwargs["max_completion_tokens"] = 4096
            else:
                kwargs["temperature"] = 0.0
                kwargs["max_tokens"] = 4096

            try:
                res = client.chat.completions.create(**kwargs)
            except Exception as exc:
                if "max_tokens" in str(exc) and "max_completion_tokens" in str(exc):
                    if "max_completion_tokens" in kwargs:
                        kwargs.pop("max_completion_tokens")
                        kwargs["max_tokens"] = 4096
                    else:
                        kwargs.pop("max_tokens")
                        kwargs["max_completion_tokens"] = 4096
                    res = client.chat.completions.create(**kwargs)
                else:
                    raise

            content = res.choices[0].message.content or ""
            tokens = res.usage.total_tokens if res.usage else 800
            patch = self._extract_diff(content)
            return patch, tokens
        except Exception as e:
            return f"# OpenAI API call error: {redact_secrets(str(e))}", 0

    def _call_anthropic(self, candidate: TaskCandidate) -> Tuple[str, int]:
        try:
            # pyrefly: ignore[missing-import]
            import anthropic
            client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"), timeout=30.0)
            prompt = ModelPromptBuilder.build_prompt(candidate, self.config.target_repo)
            actual_model = self.model_name.replace("anthropic:", "")
            res = client.messages.create(
                model=actual_model,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
            )
            content = res.content[0].text if res.content else ""
            tokens = (res.usage.input_tokens + res.usage.output_tokens) if res.usage else 800
            patch = self._extract_diff(content)
            return patch, tokens
        except Exception as e:
            return f"# Anthropic API call error: {redact_secrets(str(e))}", 0

    def _call_gemini(self, candidate: TaskCandidate) -> Tuple[str, int]:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set; refusing to attempt network call.")
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=60_000),
        )
        actual_model = self.model_name.replace("gemini:", "")
        prompt = ModelPromptBuilder.build_prompt(candidate, self.config.target_repo)
        last_exc: Optional[Exception] = None
        for attempt, backoff in enumerate((2, 4, 8), start=1):
            try:
                res = client.models.generate_content(model=actual_model, contents=prompt)
                content = getattr(res, "text", None) or ""
                usage = getattr(res, "usage_metadata", None)
                tokens = getattr(usage, "total_token_count", 800) if usage else 800
                patch = self._extract_diff(content)
                return patch, tokens
            except Exception as e:
                last_exc = e
                if attempt < 3:
                    time.sleep(backoff)
        return f"# Gemini API call error: {redact_secrets(str(last_exc))}", 0

    def _extract_diff(self, text: str) -> str:
        """Extract fenced diff/patch blocks or raw unified diffs from LLM markdown responses."""
        fenced_blocks = re.findall(r"```(?:diff|patch)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
        for block in fenced_blocks:
            stripped = block.strip()
            if "--- a/" in stripped and "+++ b/" in stripped:
                start = stripped.find("diff --git")
                if start == -1:
                    start = stripped.find("--- a/")
                return stripped[start:].strip()
        if "```diff" in text:
            start = text.find("```diff") + 7
            end = text.find("```", start)
            return text[start:end].strip() if end != -1 else text[start:].strip()
        if "```patch" in text:
            start = text.find("```patch") + 8
            end = text.find("```", start)
            return text[start:end].strip() if end != -1 else text[start:].strip()
        if fenced_blocks:
            for block in fenced_blocks:
                if "--- " in block or "diff --git" in block:
                    return block.strip()
            return fenced_blocks[0].strip()
        if "diff --git" in text:
            start = text.find("diff --git")
            return text[start:].strip()
        if "--- a/" in text and "+++ b/" in text:
            start = text.find("--- a/")
            return text[start:].strip()
        return text.strip()


def validate_unified_diff(patch: str) -> Tuple[bool, str]:
    """Validate that a patch contains canonical unified diff headers and at least one hunk."""
    if not patch or not patch.strip():
        return False, "Empty diff generated."
    has_old = bool(re.search(r"^---\s+a/.+", patch, flags=re.MULTILINE))
    has_new = bool(re.search(r"^\+\+\+\s+b/.+", patch, flags=re.MULTILINE))
    if not (has_old and has_new):
        return (
            False,
            "Malformed diff format: missing valid unified diff headers ('--- a/' and '+++ b/').",
        )
    has_hunk = bool(re.search(r"^@@\s+-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s+@@", patch, flags=re.MULTILINE))
    if not has_hunk:
        return False, "Malformed diff format: missing unified diff '@@' hunk header."
    return True, ""


class BenchmarkRunner:
    """Evaluates multiple LLM models on verified benchmark task suites."""

    def __init__(self, config: PipelineConfig):
        self.config = config

    def load_verified_tasks(self) -> List[TaskCandidate]:
        """Load all verified tasks from verified_dir."""
        tasks: List[TaskCandidate] = []
        if not self.config.verified_dir.exists():
            return tasks

        for task_dir in sorted(self.config.verified_dir.iterdir()):
            if task_dir.is_dir() and (task_dir / "task.toml").exists():
                try:
                    tasks.append(load_task_candidate_from_harbor_dir(task_dir))
                except Exception:
                    continue
        return tasks

    def evaluate_model_on_task(
        self,
        model_name: str,
        candidate: TaskCandidate,
        seed: int = 42,
    ) -> BenchmarkRecord:
        """Evaluate a single model on a single task in an isolated sandbox."""
        solver = ModelSolver(model_name, self.config)
        patch, tokens, elapsed = solver.solve(candidate, seed)

        is_api_error = bool(
            patch
            and (
                patch.startswith("# Gemini API call error:")
                or patch.startswith("# OpenAI API call error:")
                or patch.startswith("# Anthropic API call error:")
            )
        )
        if is_api_error:
            return BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=False,
                syntax_valid=False,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                api_error=True,
                error_message=patch.splitlines()[0],
                generated_patch=patch,
            )

        if not patch or not patch.strip():
            return BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=True,
                syntax_valid=False,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                error_message="Empty diff generated.",
                generated_patch=patch,
            )

        diff_ok, diff_err = validate_unified_diff(patch)
        if not diff_ok:
            return BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=True,
                syntax_valid=False,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                error_message=diff_err,
                generated_patch=patch,
            )

        with GitWorktreeSandbox(self.config.target_repo, self.config.pinned_commit, self.config.worktrees_dir) as sb:
            ok_sol, msg_sol = sb.apply_patch(patch)
            if not ok_sol:
                return BenchmarkRecord(
                    task_id=candidate.task_id,
                    model_name=model_name,
                    archetype=candidate.archetype,
                    difficulty=candidate.difficulty,
                    pass_at_1=False,
                    regression_free=True,
                    syntax_valid=False,
                    execution_time_seconds=elapsed,
                    tokens_used=tokens,
                    error_message=f"Failed to apply patch: {msg_sol}",
                    generated_patch=patch,
                )

            syntax_valid = True
            for target_file in candidate.target_files:
                fpath = sb.worktree_path / target_file
                if fpath.exists():
                    try:
                        ast.parse(fpath.read_text(encoding="utf-8"))
                    except SyntaxError as e:
                        syntax_valid = False
                        return BenchmarkRecord(
                            task_id=candidate.task_id,
                            model_name=model_name,
                            archetype=candidate.archetype,
                            difficulty=candidate.difficulty,
                            pass_at_1=False,
                            regression_free=False,
                            syntax_valid=False,
                            execution_time_seconds=elapsed,
                            tokens_used=tokens,
                            error_message=f"Syntax error in modified file {target_file}: {e}",
                            generated_patch=patch,
                        )

            sb.apply_patch(candidate.test_patch)
            code_feature, out_feature = sb.run_pytest(candidate.test_file_path)
            pass_at_1 = (code_feature == 0)

            code_regr, out_regr = sb.run_pytest(None)
            regression_free = (code_regr == 0)

            err_msg = None
            if not pass_at_1:
                err_msg = f"Feature tests failed (exit code {code_feature})."
            elif not regression_free:
                err_msg = f"Regressions detected on existing tests (exit code {code_regr})."

            return BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=pass_at_1,
                regression_free=regression_free,
                syntax_valid=syntax_valid,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                error_message=err_msg,
                generated_patch=patch,
            )

    def run_benchmark(
        self,
        models: Optional[List[str]] = None,
        tasks: Optional[List[TaskCandidate]] = None,
        seed: int = 42,
    ) -> List[BenchmarkRecord]:
        """Execute full benchmark across specified models and verified tasks."""
        models = models or [
            "gemini:gemini-3.5-flash-lite",
            "gemini:gemini-3.8-flash",
        ]
        tasks = tasks or self.load_verified_tasks()

        results: List[BenchmarkRecord] = []
        for model in models:
            for task in tasks:
                rec = self.evaluate_model_on_task(model, task, seed)
                results.append(rec)

        raw_output_path = self.config.reports_dir / "benchmark_raw.json"
        raw_output_path.write_text(
            json.dumps([r.model_dump() for r in results], indent=2),
            encoding="utf-8",
        )

        return results
