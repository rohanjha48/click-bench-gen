"""Multi-LLM Pass@1 / Pass@3 and regression benchmark evaluator."""

from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import random
import re
import time
from dataclasses import dataclass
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
from click_bench.security import redact_secrets
from click_bench.worktree_eval import GitWorktreeSandbox


_TRANSIENT_HTTP_TOKENS = ("429", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED", "timeout")


def _get_task_seed(model_name: str, task_id: str, seed: int) -> int:
    """Generate a deterministic signed INT32 task-and-model specific integer seed."""
    key = f"{model_name}:{task_id}:{seed}".encode("utf-8")
    digest = hashlib.sha256(key).hexdigest()
    return int(digest[:8], 16) & 0x7FFFFFFF


def _strip_outer_newlines(text: str) -> str:
    """Trim leading and trailing blank lines while preserving first-line indentation."""
    lines = text.replace("\r\n", "\n").splitlines()
    while lines and lines[0].strip() == "":
        lines.pop(0)
    while lines and lines[-1].strip() == "":
        lines.pop()
    return "\n".join(lines)


def _is_transient_api_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(tok.upper() in msg for tok in _TRANSIENT_HTTP_TOKENS)


@dataclass
class EditBlock:
    """Structured SEARCH/REPLACE edit targeting a single repository file."""

    file_path: str
    search: str
    replace: str


def extract_edit_blocks(text: str, default_files: Optional[List[str]] = None) -> List[EditBlock]:
    """Extract structured SEARCH/REPLACE edit blocks without stripping first-line indentation."""
    fallback_file = default_files[0] if default_files else ""
    normalized = text.replace("\r\n", "\n")

    # Match optional ### File: <path> headers followed by SEARCH/REPLACE blocks
    header_re = re.compile(r"^\s*(?:###\s*File:\s*|File:\s*)([^\s`]+)\s*$", re.MULTILINE)
    block_re = re.compile(
        r"<{5,7}\s*SEARCH\s*\n(.*?)\n={5,7}\s*\n(.*?)\n>{5,7}\s*REPLACE",
        re.DOTALL,
    )

    headers = [(m.start(), m.group(1).strip()) for m in header_re.finditer(normalized)]
    blocks: List[EditBlock] = []
    for match in block_re.finditer(normalized):
        search_raw = _strip_outer_newlines(match.group(1))
        replace_raw = _strip_outer_newlines(match.group(2))
        target_file = fallback_file
        for h_pos, h_file in headers:
            if h_pos < match.start():
                target_file = h_file
            else:
                break
        if target_file:
            blocks.append(EditBlock(file_path=target_file, search=search_raw, replace=replace_raw))
    return blocks


def _find_whitespace_tolerant_span(content_lines: List[str], search_lines: List[str]) -> Optional[Tuple[int, int]]:
    """Find contiguous lines in content_lines matching search_lines ignoring trailing/edge blank padding."""
    if not search_lines:
        return None
    n = len(search_lines)
    norm_search = [l.rstrip() for l in search_lines]
    # Exact trailing-space-trimmed line match
    for idx in range(len(content_lines) - n + 1):
        window = [l.rstrip() for l in content_lines[idx : idx + n]]
        if window == norm_search:
            return idx, idx + n

    # Dedented line-content match (handles uniform indentation shifts cleanly)
    strip_search = [l.strip() for l in search_lines]
    for idx in range(len(content_lines) - n + 1):
        window = [l.strip() for l in content_lines[idx : idx + n]]
        if window == strip_search:
            return idx, idx + n
    return None


def _detect_common_indent(lines: List[str]) -> str:
    indents = [len(l) - len(l.lstrip(" \t")) for l in lines if l.strip()]
    if not indents:
        return ""
    min_indent = min(indents)
    for l in lines:
        if l.strip():
            return l[:min_indent]
    return ""


def apply_edit_blocks(repo_root: Path, blocks: List[EditBlock]) -> Tuple[bool, str]:
    """Programmatically apply SEARCH/REPLACE blocks inside repo_root safely."""
    if not blocks:
        return False, "No SEARCH/REPLACE edit blocks extracted."

    root_resolved = repo_root.resolve()
    for block in blocks:
        raw_p = block.file_path.strip()
        if not raw_p or "\x00" in raw_p or raw_p.startswith("/") or ".." in Path(raw_p).parts:
            return False, f"Unsafe edit path escapes worktree root: {block.file_path}"
        rel_path = raw_p.removeprefix("./")
        if rel_path.startswith("a/") or rel_path.startswith("b/"):
            rel_path = rel_path[2:]
        if not rel_path or ".." in Path(rel_path).parts:
            return False, f"Unsafe edit path: {block.file_path}"
        target_path = (root_resolved / rel_path).resolve()
        if not target_path.is_relative_to(root_resolved) or target_path == root_resolved:
            return False, f"Path escapes worktree root: {block.file_path}"
        if not target_path.is_file():
            return False, f"Target file not found in worktree: {rel_path}"

        content = target_path.read_text(encoding="utf-8")
        if not block.search:
            return False, f"Empty SEARCH block for {rel_path}"

        if block.search in content:
            updated = content.replace(block.search, block.replace, 1)
            target_path.write_text(updated, encoding="utf-8")
            continue

        content_lines = content.splitlines()
        search_lines = block.search.splitlines()
        replace_lines = block.replace.splitlines()
        span = _find_whitespace_tolerant_span(content_lines, search_lines)
        if span is None:
            return False, f"SEARCH block did not match target file {rel_path}"

        start_i, end_i = span
        orig_indent = _detect_common_indent(content_lines[start_i:end_i])
        rep_indent = _detect_common_indent(replace_lines)
        adjusted_replace = replace_lines
        if orig_indent != rep_indent:
            adjusted_replace = []
            for rl in replace_lines:
                if not rl.strip():
                    adjusted_replace.append("")
                elif rep_indent and rl.startswith(rep_indent):
                    adjusted_replace.append(orig_indent + rl[len(rep_indent) :])
                else:
                    adjusted_replace.append(orig_indent + rl.lstrip(" \t"))

        merged = content_lines[:start_i] + adjusted_replace + content_lines[end_i:]
        trailing_nl = "\n" if content.endswith("\n") else ""
        target_path.write_text("\n".join(merged) + trailing_nl, encoding="utf-8")

    return True, f"Applied {len(blocks)} SEARCH/REPLACE block(s)."


def _extract_source_context_for_file(
    file_path: Path,
    rel_path: str,
    candidate: TaskCandidate,
    surrounding_lines: int = 90,
) -> str:
    """Return full target file when compact, or header + target symbol AST slices (>= 80 lines context)."""
    raw = file_path.read_text(encoding="utf-8")
    lines = raw.splitlines()
    if len(lines) <= 650:
        numbered = "\n".join(f"{idx}: {line}" for idx, line in enumerate(lines, start=1))
        return f"### Source File: `{rel_path}` (full file, {len(lines)} lines)\n```python\n{numbered}\n```"

    # Extract AST symbol ranges + any methods mentioned in spec/title
    hints = set(candidate.target_symbols)
    for token in re.findall(r"`([A-Za-z_][A-Za-z0-9_\.]*)`", candidate.specification + "\n" + candidate.title):
        for part in token.split("."):
            if len(part) >= 3:
                hints.add(part)

    ranges: List[Tuple[int, int]] = [(1, min(len(lines), 45))]  # Module imports/constants
    try:
        tree = ast.parse(raw)
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in hints:
                    s_line = max(1, node.lineno - surrounding_lines)
                    e_line = min(len(lines), (getattr(node, "end_lineno", None) or node.lineno + 80) + surrounding_lines)
                    if e_line - s_line > 260 and isinstance(node, ast.ClassDef):
                        # Include class signature + matching methods
                        ranges.append((max(1, node.lineno - 10), min(len(lines), node.lineno + 35)))
                        for item in node.body:
                            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (item.name in hints or len(candidate.target_symbols) == 1):
                                ms = max(1, item.lineno - surrounding_lines)
                                me = min(len(lines), (getattr(item, "end_lineno", None) or item.lineno + 50) + surrounding_lines)
                                ranges.append((ms, me))
                    else:
                        ranges.append((s_line, e_line))
    except SyntaxError:
        pass

    # For new subclasses in types.py/etc., include ParamType / tail of file for insertion anchor
    if len(ranges) == 1:
        ranges.append((max(1, len(lines) - 140), len(lines)))
    elif "types.py" in rel_path:
        ranges.append((max(1, len(lines) - 90), len(lines)))

    # Merge overlapping intervals
    merged: List[Tuple[int, int]] = []
    for s, e in sorted(ranges):
        if merged and s <= merged[-1][1] + 5:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    chunks = []
    for s, e in merged:
        snippet = "\n".join(f"{idx}: {lines[idx - 1]}" for idx in range(s, min(e, len(lines)) + 1))
        chunks.append(f"# Lines {s}-{e}\n{snippet}")
    joined = "\n\n...\n\n".join(chunks)
    return f"### Source Context: `{rel_path}` ({len(lines)} lines total)\n```python\n{joined}\n```"


class ModelPromptBuilder:
    """Builds structured prompts with real AST target source context (never solutions/tests/mutants)."""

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

        source_sections: List[str] = []
        if target_repo_path:
            for tf in candidate.target_files:
                tf_path = target_repo_path / tf
                if tf_path.is_file():
                    source_sections.append(_extract_source_context_for_file(tf_path, tf, candidate))

        source_block = "\n\n".join(source_sections) if source_sections else "\n".join(f"- File to modify: `{tf}`" for tf in candidate.target_files)
        primary_file = candidate.target_files[0] if candidate.target_files else "src/click/core.py"

        prompt = f"""You are a principal Python engineer working on the pallets/click repository.
Implement the specification cleanly against the exact target source provided below.

{candidate.specification}
{ctx_summary}
## Target Source Code (line numbers on left are for reading only; do NOT include line numbers in SEARCH/REPLACE)
{source_block}

## Required Output Format
Return ONLY one or more `SEARCH/REPLACE` blocks modifying the target file(s) under `src/click/`.
Each `SEARCH` block MUST match exact existing verbatim lines (including exact indentation) from the target file above:

### File: {primary_file}
<<<<<<< SEARCH
exact existing lines from target file
=======
updated replacement lines
>>>>>>> REPLACE

Constraints:
- Do NOT return line numbers inside SEARCH or REPLACE blocks.
- Maintain existing backward compatibility and indentation.
- Never omit required edge cases or type signatures from the specification.
"""
        return prompt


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


class ModelSolver:
    """Solver interface for real LLM APIs (requires API keys; no simulation)."""

    def __init__(self, model_name: str, config: PipelineConfig):
        self.model_name = model_name
        self.config = config

    def solve(
        self,
        candidate: TaskCandidate,
        seed: int,
        temperature: Optional[float] = None,
    ) -> Tuple[str, int, float, str]:
        """Generate edits for candidate task.

        Returns:
            (extracted_output, tokens_used, elapsed_seconds, prompt_used)
        """
        t0 = time.perf_counter()
        task_seed = _get_task_seed(self.model_name, candidate.task_id, seed)
        temp = (0.0 if seed == 42 else 0.35) if temperature is None else temperature

        if self.model_name.startswith("openai:") and os.environ.get("OPENAI_API_KEY"):
            patch, tokens, prompt = self._call_openai(candidate, task_seed, temp)
            elapsed = max(0.01, time.perf_counter() - t0)
        elif self.model_name.startswith("anthropic:") and os.environ.get("ANTHROPIC_API_KEY"):
            patch, tokens, prompt = self._call_anthropic(candidate, temp)
            elapsed = max(0.01, time.perf_counter() - t0)
        elif self.model_name.startswith("gemini:") and os.environ.get("GEMINI_API_KEY"):
            patch, tokens, prompt = self._call_gemini(candidate, task_seed, temp)
            elapsed = max(0.01, time.perf_counter() - t0)
        else:
            raise RuntimeError(
                f"Real API key required for model '{self.model_name}'. "
                "Simulated model evaluation has been removed."
            )

        return patch, tokens, elapsed, prompt

    def _call_openai(self, candidate: TaskCandidate, task_seed: int, temperature: float) -> Tuple[str, int, str]:
        prompt = ModelPromptBuilder.build_prompt(candidate, self.config.target_repo)
        try:
            # pyrefly: ignore[missing-import]
            import openai

            client = openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"), timeout=45.0)
            actual_model = self.model_name.replace("openai:", "")
            kwargs: Dict[str, Any] = {
                "model": actual_model,
                "messages": [
                    {"role": "system", "content": "You are a senior systems programmer. Return only SEARCH/REPLACE blocks."},
                    {"role": "user", "content": prompt},
                ],
                "seed": task_seed,
            }
            if actual_model.startswith("o1") or actual_model.startswith("o3"):
                kwargs["max_completion_tokens"] = 4096
            else:
                kwargs["temperature"] = temperature
                kwargs["max_tokens"] = 4096

            res = client.chat.completions.create(**kwargs)
            content = res.choices[0].message.content or ""
            tokens = res.usage.total_tokens if res.usage else 800
            return self._extract_diff(content), tokens, prompt
        except Exception as e:
            return f"# OpenAI API call error: {redact_secrets(str(e))}", 0, prompt

    def _call_anthropic(self, candidate: TaskCandidate, temperature: float) -> Tuple[str, int, str]:
        prompt = ModelPromptBuilder.build_prompt(candidate, self.config.target_repo)
        try:
            # pyrefly: ignore[missing-import]
            import anthropic

            client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"), timeout=45.0)
            actual_model = self.model_name.replace("anthropic:", "")
            res = client.messages.create(
                model=actual_model,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
            )
            content = res.content[0].text if res.content else ""
            tokens = (res.usage.input_tokens + res.usage.output_tokens) if res.usage else 800
            return self._extract_diff(content), tokens, prompt
        except Exception as e:
            return f"# Anthropic API call error: {redact_secrets(str(e))}", 0, prompt

    def _call_gemini(self, candidate: TaskCandidate, task_seed: int, temperature: float) -> Tuple[str, int, str]:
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
        rng = random.Random(task_seed)
        last_exc: Optional[Exception] = None
        use_thinking_budget_zero = actual_model in {"gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.7-flash"}
        for attempt in range(1, 5):
            try:
                cfg_kwargs: Dict[str, Any] = {
                    "temperature": temperature,
                    "seed": task_seed,
                    "max_output_tokens": 4096,
                }
                if use_thinking_budget_zero:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
                cfg_obj = types.GenerateContentConfig(**cfg_kwargs)
                res = client.models.generate_content(
                    model=actual_model,
                    contents=prompt,
                    config=cfg_obj,
                )
                content = getattr(res, "text", None) or ""
                usage = getattr(res, "usage_metadata", None)
                tokens = int(getattr(usage, "total_token_count", 0) or 0) if usage else 0
                return self._extract_diff(content), tokens, prompt
            except Exception as e:
                last_exc = e
                if use_thinking_budget_zero and "INVALID_ARGUMENT" in str(e).upper():
                    use_thinking_budget_zero = False
                    continue
                if attempt < 4 and _is_transient_api_error(e):
                    time.sleep((2 ** attempt) + rng.uniform(0.1, 0.9))
                else:
                    break
        return f"# Gemini API call error: {redact_secrets(str(last_exc))}", 0, prompt

    def _extract_diff(self, text: str) -> str:
        """Extract SEARCH/REPLACE blocks or unified diffs without stripping first-line leading spaces."""
        blocks = extract_edit_blocks(text)
        if blocks:
            return _strip_outer_newlines(text)

        fenced_blocks = re.findall(
            r"```(?:diff|patch|python|py)?\s*\n(.*?)```",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        for block in fenced_blocks:
            cleaned = _strip_outer_newlines(block)
            if "<<<<<<< SEARCH" in cleaned and ">>>>>>> REPLACE" in cleaned:
                return cleaned
            if "--- a/" in cleaned and "+++ b/" in cleaned:
                start = cleaned.find("diff --git")
                if start == -1:
                    start = cleaned.find("--- a/")
                return _strip_outer_newlines(cleaned[start:])

        if "```diff" in text:
            start = text.find("```diff") + 7
            end = text.find("```", start)
            body = text[start:end] if end != -1 else text[start:]
            return _strip_outer_newlines(body)
        if "```patch" in text:
            start = text.find("```patch") + 8
            end = text.find("```", start)
            body = text[start:end] if end != -1 else text[start:]
            return _strip_outer_newlines(body)
        if "diff --git" in text:
            return _strip_outer_newlines(text[text.find("diff --git") :])
        if "--- a/" in text and "+++ b/" in text:
            return _strip_outer_newlines(text[text.find("--- a/") :])
        return _strip_outer_newlines(text)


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

    def _save_run_artifact(
        self,
        model_name: str,
        task_id: str,
        seed: int,
        prompt: str,
        raw_output: str,
        record: BenchmarkRecord,
    ) -> Tuple[str, str]:
        """Save sanitized prompt, raw output, and result JSON under artifacts/benchmark_runs/."""
        slug = model_name.replace(":", "_").replace("/", "_")
        run_dir = self.config.project_root / "artifacts" / "benchmark_runs" / slug / task_id / f"seed_{seed}"
        run_dir.mkdir(parents=True, exist_ok=True)
        prompt_p = run_dir / "prompt.txt"
        out_p = run_dir / "raw_output.txt"
        res_p = run_dir / "result.json"
        prompt_p.write_text(redact_secrets(prompt), encoding="utf-8")
        out_p.write_text(redact_secrets(raw_output), encoding="utf-8")
        res_p.write_text(json.dumps(record.model_dump(), indent=2), encoding="utf-8")
        return str(prompt_p.relative_to(self.config.project_root)), str(out_p.relative_to(self.config.project_root))

    def evaluate_model_on_task(
        self,
        model_name: str,
        candidate: TaskCandidate,
        seed: int = 42,
        save_artifacts: bool = False,
    ) -> BenchmarkRecord:
        """Evaluate a single model on a single task in an isolated sandbox."""
        solver = ModelSolver(model_name, self.config)
        solved = solver.solve(candidate, seed)
        if len(solved) == 3:  # Support monkeypatched 3-tuple solves in unit tests
            patch, tokens, elapsed = solved  # type: ignore[misc]
            prompt = ""
        else:
            patch, tokens, elapsed, prompt = solved

        is_api_error = bool(
            patch
            and (
                patch.startswith("# Gemini API call error:")
                or patch.startswith("# OpenAI API call error:")
                or patch.startswith("# Anthropic API call error:")
                or "DEADLINE_EXCEEDED" in patch
            )
        )
        if is_api_error:
            rec = BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=False,
                syntax_valid=False,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                attempt_seed=seed,
                api_error=True,
                error_message=patch.splitlines()[0],
                generated_patch=patch,
            )
            if save_artifacts:
                p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, patch, rec)
                rec.prompt_path = p_rel
                rec.output_path = o_rel
            return rec

        if not patch or not patch.strip():
            rec = BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=True,
                syntax_valid=False,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                attempt_seed=seed,
                error_message="Empty edit output generated.",
                generated_patch=patch,
            )
            if save_artifacts:
                p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, patch, rec)
                rec.prompt_path = p_rel
                rec.output_path = o_rel
            return rec

        edit_blocks = extract_edit_blocks(patch, default_files=candidate.target_files)
        diff_ok, diff_err = validate_unified_diff(patch)
        if not edit_blocks and not diff_ok:
            rec = BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=True,
                syntax_valid=False,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                attempt_seed=seed,
                error_message=diff_err,
                generated_patch=patch,
            )
            if save_artifacts:
                p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, patch, rec)
                rec.prompt_path = p_rel
                rec.output_path = o_rel
            return rec

        with GitWorktreeSandbox(self.config.target_repo, self.config.pinned_commit, self.config.worktrees_dir) as sb:
            assert sb.worktree_path is not None
            if edit_blocks:
                ok_sol, msg_sol = apply_edit_blocks(sb.worktree_path, edit_blocks)
            else:
                ok_sol, msg_sol = sb.apply_patch(patch)

            if not ok_sol:
                rec = BenchmarkRecord(
                    task_id=candidate.task_id,
                    model_name=model_name,
                    archetype=candidate.archetype,
                    difficulty=candidate.difficulty,
                    pass_at_1=False,
                    regression_free=True,
                    syntax_valid=False,
                    execution_time_seconds=elapsed,
                    tokens_used=tokens,
                    attempt_seed=seed,
                    error_message=f"Failed to apply patch: {msg_sol}",
                    generated_patch=patch,
                )
                if save_artifacts:
                    p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, patch, rec)
                    rec.prompt_path = p_rel
                    rec.output_path = o_rel
                return rec

            syntax_valid = True
            for target_file in candidate.target_files:
                fpath = sb.worktree_path / target_file
                if fpath.exists():
                    try:
                        ast.parse(fpath.read_text(encoding="utf-8"))
                    except SyntaxError as e:
                        syntax_valid = False
                        rec = BenchmarkRecord(
                            task_id=candidate.task_id,
                            model_name=model_name,
                            archetype=candidate.archetype,
                            difficulty=candidate.difficulty,
                            pass_at_1=False,
                            regression_free=False,
                            syntax_valid=False,
                            execution_time_seconds=elapsed,
                            tokens_used=tokens,
                            attempt_seed=seed,
                            error_message=f"Syntax error in modified file {target_file}: {e}",
                            generated_patch=patch,
                        )
                        if save_artifacts:
                            p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, patch, rec)
                            rec.prompt_path = p_rel
                            rec.output_path = o_rel
                        return rec

            sb.apply_patch(candidate.test_patch)
            code_feature, _ = sb.run_pytest(candidate.test_file_path)
            pass_at_1 = code_feature == 0

            code_regr, _ = sb.run_pytest(None)
            regression_free = code_regr == 0

            err_msg = None
            if not pass_at_1:
                err_msg = f"Feature tests failed (exit code {code_feature})."
            elif not regression_free:
                err_msg = f"Regressions detected on existing tests (exit code {code_regr})."

            rec = BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=pass_at_1,
                regression_free=regression_free,
                syntax_valid=syntax_valid,
                execution_time_seconds=elapsed,
                tokens_used=tokens,
                attempt_seed=seed,
                error_message=err_msg,
                generated_patch=patch,
            )
            if save_artifacts:
                p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, patch, rec)
                rec.prompt_path = p_rel
                rec.output_path = o_rel
            return rec

    def run_benchmark(
        self,
        models: Optional[List[str]] = None,
        tasks: Optional[List[TaskCandidate]] = None,
        seed: int = 42,
        seeds: Optional[List[int]] = None,
        save_artifacts: bool = True,
        max_workers: int = 4,
    ) -> List[BenchmarkRecord]:
        """Execute pass@1 and pass@k benchmark across models and verified tasks."""
        models = models or [
            "gemini:gemini-3.5-flash",
            "gemini:gemini-3.5-flash-lite",
        ]
        eval_seeds = seeds or [seed, seed + 1, seed + 2]
        tasks = tasks or self.load_verified_tasks()

        jobs = [(model, task, run_seed) for model in models for task in tasks for run_seed in eval_seeds]
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            results = list(
                pool.map(
                    lambda job: self.evaluate_model_on_task(job[0], job[1], job[2], save_artifacts=save_artifacts),
                    jobs,
                )
            )

        raw_output_path = self.config.reports_dir / "benchmark_raw.json"
        raw_output_path.parent.mkdir(parents=True, exist_ok=True)
        raw_output_path.write_text(
            json.dumps([r.model_dump() for r in results], indent=2),
            encoding="utf-8",
        )
        return results
