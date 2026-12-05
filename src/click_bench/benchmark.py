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


_TRANSIENT_HTTP_TOKENS = ("429", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED", "TIMEOUT", "TIMED OUT")
_PERMANENT_HTTP_TOKENS = (
    "API_KEY_INVALID",
    "INVALID API KEY",
    "PERMISSION_DENIED",
    "UNAUTHENTICATED",
    "UNAUTHORIZED",
    "FORBIDDEN",
    "NOT_FOUND",
    "MODEL NOT FOUND",
)


@dataclass
class ProviderCallResult:
    """Structured outcome from a provider API call (API errors never masquerade as patch text)."""

    text: str = ""
    tokens: int = 0
    is_api_error: bool = False
    error_message: Optional[str] = None
    status_code: Optional[int] = None
    retries_attempted: int = 0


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


def _extract_http_status_and_retry_after(exc: Exception) -> Tuple[Optional[int], Optional[float]]:
    """Extract numeric HTTP status code and optional Retry-After delay (seconds) from SDK exceptions."""
    status_code: Optional[int] = None
    for attr in ("code", "status_code", "status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and 100 <= val <= 599:
            status_code = val
            break
    if status_code is None:
        m_status = re.search(r"\b(400|401|403|404|408|429|500|502|503|504)\b", str(exc))
        if m_status:
            status_code = int(m_status.group(1))

    retry_after: Optional[float] = None
    resp = getattr(exc, "response", None)
    headers = getattr(exc, "headers", None) or (getattr(resp, "headers", None) if resp is not None else None)
    if headers and hasattr(headers, "get"):
        ra_raw = headers.get("retry-after") or headers.get("Retry-After")
        if ra_raw is not None:
            try:
                retry_after = max(0.0, float(str(ra_raw).strip()))
            except ValueError:
                retry_after = None
    if retry_after is None:
        m_ra = re.search(r"retry[-_\s]*after\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)", str(exc), re.IGNORECASE)
        if m_ra:
            retry_after = max(0.0, float(m_ra.group(1)))
    return status_code, retry_after


def _is_permanent_api_error(exc: Exception, status_code: Optional[int] = None) -> bool:
    """Return True for invalid credentials, bad model names, or permission failures (never retried)."""
    if status_code in (400, 401, 403, 404):
        return True
    msg = str(exc).upper()
    return any(tok in msg for tok in _PERMANENT_HTTP_TOKENS)


def _is_transient_api_error(exc: Exception, status_code: Optional[int] = None) -> bool:
    """Return True only for transient throttling/availability/timeout failures."""
    if _is_permanent_api_error(exc, status_code):
        return False
    if status_code in (429, 503, 504, 408):
        return True
    msg = str(exc).upper()
    return any(tok in msg for tok in _TRANSIENT_HTTP_TOKENS)


@dataclass
class EditBlock:
    """Structured SEARCH/REPLACE edit targeting a single repository file."""

    file_path: str
    search: str
    replace: str


def extract_edit_blocks(text: str, default_files: Optional[List[str]] = None) -> List[EditBlock]:
    """Extract structured SEARCH/REPLACE edit blocks handling fenced blocks and backticked file headers."""
    fallback_file = default_files[0] if default_files else ""
    normalized = text.replace("\r\n", "\n")

    # Match optional ### File: `path` headers (with optional backticks or quotes)
    header_re = re.compile(r'^\s*(?:###\s*File:\s*|File:\s*)[`"\']?([^`\s"\']+)[`"\']?\s*$', re.MULTILINE)
    # Support both `<<<<<<< SEARCH` and bare `SEARCH` markers observed in model outputs
    block_re = re.compile(
        r"(?:<{5,7}\s*)?SEARCH\s*\n(.*?)\n={5,7}\s*\n(.*?)\n>{5,7}\s*REPLACE",
        re.DOTALL,
    )

    headers = [(m.start(), m.group(1).strip().strip("`\"'")) for m in header_re.finditer(normalized)]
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
            search_lines_v = block.search.splitlines()
            replace_lines_v = block.replace.splitlines()
            orig_indent_v = _detect_common_indent(search_lines_v)
            rep_indent_v = _detect_common_indent(replace_lines_v)
            replacement_text = block.replace
            if orig_indent_v == "" and rep_indent_v:
                # Remove accidental common indentation from top-level replacement blocks
                replacement_text = "\n".join(
                    "" if not rl.strip() else (rl[len(rep_indent_v):] if rl.startswith(rep_indent_v) else rl.lstrip(" \t"))
                    for rl in replace_lines_v
                )
            updated = content.replace(block.search, replacement_text, 1)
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

    def __init__(
        self,
        model_name: str,
        config: PipelineConfig,
        max_attempts: int = 4,
        retry_budget_seconds: float = 45.0,
        max_backoff_seconds: float = 12.0,
        sleep_fn: Any = None,
        monotonic_fn: Any = None,
    ):
        self.model_name = model_name
        self.config = config
        self.max_attempts = max(1, max_attempts)
        self.retry_budget_seconds = max(0.0, float(retry_budget_seconds))
        self.max_backoff_seconds = max(0.1, float(max_backoff_seconds))
        self._sleep = sleep_fn or time.sleep
        self._monotonic = monotonic_fn or time.monotonic
        self.last_call_result: Optional[ProviderCallResult] = None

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
        t0 = self._monotonic()
        task_seed = _get_task_seed(self.model_name, candidate.task_id, seed)
        temp = (0.0 if seed == 42 else 0.35) if temperature is None else temperature
        self.last_call_result = None

        if self.model_name.startswith("openai:") and os.environ.get("OPENAI_API_KEY"):
            patch, tokens, prompt = self._call_openai(candidate, task_seed, temp)
            elapsed = max(0.01, self._monotonic() - t0)
        elif self.model_name.startswith("anthropic:") and os.environ.get("ANTHROPIC_API_KEY"):
            patch, tokens, prompt = self._call_anthropic(candidate, temp)
            elapsed = max(0.01, self._monotonic() - t0)
        elif self.model_name.startswith("gemini:") and os.environ.get("GEMINI_API_KEY"):
            patch, tokens, prompt = self._call_gemini(candidate, task_seed, temp)
            elapsed = max(0.01, self._monotonic() - t0)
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
            extracted = self._extract_diff(content)
            self.last_call_result = ProviderCallResult(text=extracted, tokens=tokens)
            return extracted, tokens, prompt
        except Exception as e:
            status_code, _ = _extract_http_status_and_retry_after(e)
            err_msg = f"OpenAI API call error: {redact_secrets(str(e))}"
            self.last_call_result = ProviderCallResult(
                text="",
                tokens=0,
                is_api_error=True,
                error_message=err_msg,
                status_code=status_code,
            )
            return "", 0, prompt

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
            extracted = self._extract_diff(content)
            self.last_call_result = ProviderCallResult(text=extracted, tokens=tokens)
            return extracted, tokens, prompt
        except Exception as e:
            status_code, _ = _extract_http_status_and_retry_after(e)
            err_msg = f"Anthropic API call error: {redact_secrets(str(e))}"
            self.last_call_result = ProviderCallResult(
                text="",
                tokens=0,
                is_api_error=True,
                error_message=err_msg,
                status_code=status_code,
            )
            return "", 0, prompt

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
        return self._call_gemini_with_client(client, candidate, task_seed, temperature)

    def _call_gemini_with_client(
        self,
        client: Any,
        candidate: TaskCandidate,
        task_seed: int,
        temperature: float,
    ) -> Tuple[str, int, str]:
        from google.genai import types

        actual_model = self.model_name.replace("gemini:", "")
        prompt = ModelPromptBuilder.build_prompt(candidate, self.config.target_repo)
        rng = random.Random(task_seed)
        last_exc: Optional[Exception] = None
        last_status: Optional[int] = None
        retries_attempted = 0
        budget_start = self._monotonic()
        use_thinking_budget_zero = actual_model in {
            "gemini-3.5-flash",
            "gemini-3.1-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.7-flash",
        }

        for attempt in range(1, self.max_attempts + 1):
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
                extracted = self._extract_diff(content)
                self.last_call_result = ProviderCallResult(
                    text=extracted,
                    tokens=tokens,
                    is_api_error=False,
                    retries_attempted=retries_attempted,
                )
                return extracted, tokens, prompt
            except Exception as e:
                last_exc = e
                last_status, retry_after = _extract_http_status_and_retry_after(e)
                if (
                    use_thinking_budget_zero
                    and "INVALID_ARGUMENT" in str(e).upper()
                    and "THINKING" in str(e).upper()
                ):
                    use_thinking_budget_zero = False
                    continue
                if attempt >= self.max_attempts or not _is_transient_api_error(e, last_status):
                    break
                elapsed_budget = self._monotonic() - budget_start
                remaining_budget = self.retry_budget_seconds - elapsed_budget
                if remaining_budget <= 0:
                    break
                exp_delay = min(self.max_backoff_seconds, (2 ** (attempt - 1)) + rng.uniform(0.1, 0.9))
                delay = exp_delay if retry_after is None else min(self.max_backoff_seconds, max(exp_delay, retry_after))
                if delay > remaining_budget:
                    break
                retries_attempted += 1
                self._sleep(delay)

        err_msg = f"Gemini API call error: {redact_secrets(str(last_exc))}"
        self.last_call_result = ProviderCallResult(
            text="",
            tokens=0,
            is_api_error=True,
            error_message=err_msg,
            status_code=last_status,
            retries_attempted=retries_attempted,
        )
        return "", 0, prompt

    def _extract_diff(self, text: str) -> str:
        """Extract normalized SEARCH/REPLACE blocks or unified diffs without stripping first-line leading spaces."""
        blocks = extract_edit_blocks(text)
        if blocks:
            parts = []
            for blk in blocks:
                parts.append(
                    f"### File: {blk.file_path}\n<<<<<<< SEARCH\n{blk.search}\n=======\n{blk.replace}\n>>>>>>> REPLACE"
                )
            return "\n\n".join(parts)

        fenced_blocks = re.findall(
            r"```(?:diff|patch|python|py)?\s*\n(.*?)```",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        for block in fenced_blocks:
            cleaned = _strip_outer_newlines(block)
            inner_blocks = extract_edit_blocks(cleaned)
            if inner_blocks:
                return "\n\n".join(
                    f"### File: {b.file_path}\n<<<<<<< SEARCH\n{b.search}\n=======\n{b.replace}\n>>>>>>> REPLACE"
                    for b in inner_blocks
                )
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

        call_res = solver.last_call_result
        is_api_error = bool(
            (call_res and call_res.is_api_error)
            or (
                patch
                and (
                    patch.startswith("# Gemini API call error:")
                    or patch.startswith("# OpenAI API call error:")
                    or patch.startswith("# Anthropic API call error:")
                    or "DEADLINE_EXCEEDED" in patch
                )
            )
        )
        if is_api_error:
            err_msg = (
                call_res.error_message
                if call_res and call_res.error_message
                else (patch.splitlines()[0] if patch else "Provider API call error")
            )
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
                error_message=err_msg,
                failure_category="api_error",
                error_status_code=call_res.status_code if call_res else None,
                api_retry_count=call_res.retries_attempted if call_res else 0,
                generated_patch=None,
            )
            if save_artifacts:
                p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, err_msg, rec)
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
                failure_category="invalid_patch",
                generated_patch=None,
            )
            if save_artifacts:
                p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt, "", rec)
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
                failure_category="invalid_patch",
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
                    failure_category="invalid_patch",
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
                            failure_category="syntax_failure",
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
            fail_cat = None
            if not pass_at_1:
                err_msg = f"Feature tests failed (exit code {code_feature})."
                fail_cat = "test_failure"
            elif not regression_free:
                err_msg = f"Regressions detected on existing tests (exit code {code_regr})."
                fail_cat = "regression_failure"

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
                failure_category=fail_cat,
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
