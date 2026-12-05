"""FastAPI backend server for click-bench interactive runner and visualizer."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import datetime
import difflib
import inspect
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional, Set, Tuple

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from click_bench.ast_analyzer import ClickASTAnalyzer
from click_bench.benchmark import BenchmarkRunner, ModelPromptBuilder
from click_bench.config import (
    BehavioralArchetype,
    BenchmarkRecord,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    TaskValidationRecord,
    load_task_candidate_from_harbor_dir,
)
from click_bench.mutator import ASTCodeMutator
from click_bench.reporter import BenchmarkReporter
from click_bench.sandbox import ThreeGateVerificationEngine
from click_bench.security import (
    MAX_CODE_LENGTH,
    MAX_TOTAL_CODE_LENGTH,
    AuthPrincipal,
    SecurityManager,
    build_clean_subprocess_env,
    redact_secrets,
    validate_user_python_code,
)
from click_bench.synthesizer import TaskSynthesizer

logger = logging.getLogger("click_bench.server")

MAX_REQUEST_BODY_BYTES = 262_144  # 256 KB max JSON request body
MAX_SSE_SUBSCRIBERS = 50
_ALLOWED_MODULES = {
    "core",
    "parser",
    "types",
    "formatting",
    "shell_completion",
    "decorators",
    "exceptions",
    "globals",
    "termui",
    "testing",
    "utils",
}


# ---------------------------------------------------------------------------
# Rate Limiter Middleware (bounded memory token-bucket per client IP)
# ---------------------------------------------------------------------------
class _RateLimitState:
    """Per-client token-bucket rate limiter with bounded memory eviction."""

    def __init__(self, rate: float, burst: int, max_entries: int = 10_000, ttl_seconds: float = 600.0):
        self.rate = rate
        self.burst = burst
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._buckets: Dict[str, Tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> Tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            if len(self._buckets) >= self.max_entries and key not in self._buckets:
                cutoff = now - self.ttl_seconds
                stale = [k for k, (_, ts) in self._buckets.items() if ts < cutoff]
                for k in stale:
                    del self._buckets[k]
                if len(self._buckets) >= self.max_entries:
                    oldest_key = min(self._buckets, key=lambda k: self._buckets[k][1])
                    del self._buckets[oldest_key]

            tokens, last = self._buckets.get(key, (float(self.burst), now))
            tokens = min(float(self.burst), tokens + (now - last) * self.rate)
            if tokens >= 1.0:
                remaining = tokens - 1.0
                self._buckets[key] = (remaining, now)
                return True, int(remaining)

            self._buckets[key] = (tokens, now)
            return False, 0


def _resolve_client_ip(request: Request, trust_proxy: bool) -> str:
    """Resolve client IP without allowing untrusted X-Forwarded-For spoofing."""
    if trust_proxy:
        cf_ip = request.headers.get("CF-Connecting-IP", "").strip()
        if cf_ip:
            return cf_ip
        forwarded_for = request.headers.get("X-Forwarded-For", "").strip()
        if forwarded_for:
            # Rightmost non-empty hop appended by immediate trusted reverse proxy
            parts = [p.strip() for p in forwarded_for.split(",") if p.strip()]
            if parts:
                return parts[-1]
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Applies differentiated per-IP rate limits across auth, compute, read, and static routes."""

    _COMPUTE_PATHS = {"/api/audit-custom", "/api/generate-single"}

    def __init__(
        self,
        app: Any,
        trust_proxy: bool = False,
        auth_rate: float = 0.2,
        auth_burst: int = 6,
        write_rate: float = 0.5,
        write_burst: int = 8,
        read_rate: float = 15.0,
        read_burst: int = 60,
        static_rate: float = 50.0,
        static_burst: int = 200,
    ):
        super().__init__(app)
        self._trust_proxy = trust_proxy
        self._auth_limiter = _RateLimitState(auth_rate, auth_burst)
        self._write_limiter = _RateLimitState(write_rate, write_burst)
        self._read_limiter = _RateLimitState(read_rate, read_burst)
        self._static_limiter = _RateLimitState(static_rate, static_burst)

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        client_ip = _resolve_client_ip(request, self._trust_proxy)
        path = request.url.path

        if path == "/api/auth/login":
            limiter = self._auth_limiter
            limit_hdr = self._auth_limiter.burst
        elif path in self._COMPUTE_PATHS or path.startswith("/api/run/"):
            limiter = self._write_limiter
            limit_hdr = self._write_limiter.burst
        elif path.startswith("/api/"):
            limiter = self._read_limiter
            limit_hdr = self._read_limiter.burst
        else:
            limiter = self._static_limiter
            limit_hdr = self._static_limiter.burst

        allowed, remaining = limiter.allow(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again shortly."},
                headers={
                    "Retry-After": "5",
                    "X-RateLimit-Limit": str(limit_hdr),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(limit_hdr))
        response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
        return response


# ---------------------------------------------------------------------------
# Request Payload Size Limit Middleware (Pure ASGI, DoS prevention)
# ---------------------------------------------------------------------------
class RequestSizeLimitMiddleware:
    """Pure ASGI middleware rejecting oversized request bodies (HTTP 413)."""

    def __init__(self, app: Any, max_bytes: int = MAX_REQUEST_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http" or scope.get("method") not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        content_len = headers.get(b"content-length")
        if content_len is not None:
            try:
                if int(content_len) > self.max_bytes:
                    resp = JSONResponse(
                        status_code=413,
                        content={"detail": f"Request body exceeds {self.max_bytes} byte limit."},
                    )
                    await resp(scope, receive, send)
                    return
            except ValueError:
                resp = JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
                await resp(scope, receive, send)
                return

        total_read = 0
        response_started = False

        async def guarded_send(message: Dict[str, Any]) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        async def limited_receive() -> Dict[str, Any]:
            nonlocal total_read
            message = await receive()
            if message.get("type") == "http.request":
                total_read += len(message.get("body", b""))
                if total_read > self.max_bytes:
                    raise _PayloadTooLargeError()
            return message

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _PayloadTooLargeError:
            if not response_started:
                resp = JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body exceeds {self.max_bytes} byte limit."},
                )
                await resp(scope, receive, send)


class _PayloadTooLargeError(Exception):
    """Internal sentinel raised when streamed request body exceeds limit."""


# ---------------------------------------------------------------------------
# Security Response Headers Middleware (Pure ASGI, zero SSE buffering)
# ---------------------------------------------------------------------------
class SecurityHeadersMiddleware:
    """Injects standard security headers on every HTTP response without buffering streams."""

    _CSP = (
        b"default-src 'self'; "
        b"script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' 'unsafe-eval' https://cdn.jsdelivr.net; "
        b"style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        b"font-src 'self'; "
        b"img-src 'self' data:; "
        b"connect-src 'self' https://cdn.jsdelivr.net; "
        b"object-src 'none'; "
        b"base-uri 'self'; "
        b"form-action 'self'; "
        b"frame-ancestors 'none';"
    )

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: Dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        scheme = scope.get("scheme", "http")
        req_headers = {k.lower(): v for k, v in scope.get("headers", [])}
        proto = req_headers.get(b"x-forwarded-proto", b"").decode("latin1").lower()
        is_https = scheme == "https" or proto == "https"

        async def send_with_security_headers(message: Dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                raw_headers = list(message.get("headers", []))
                extra: List[Tuple[bytes, bytes]] = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"x-xss-protection", b"1; mode=block"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"cross-origin-opener-policy", b"same-origin"),
                    (b"x-permitted-cross-domain-policies", b"none"),
                    (b"content-security-policy", self._CSP),
                ]
                if is_https:
                    extra.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                if path.startswith("/api/auth/") or path.startswith("/api/admin/"):
                    extra.append((b"cache-control", b"no-store"))

                existing_keys = {k.lower() for k, _ in raw_headers}
                for k, v in extra:
                    if k not in existing_keys:
                        raw_headers.append((k, v))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


# ---------------------------------------------------------------------------
# Authentication Middleware (RBAC enforcement on protected & admin routes)
# ---------------------------------------------------------------------------
class AuthMiddleware(BaseHTTPMiddleware):
    """Populates request.state.principal and protects admin and optionally audit endpoints."""

    _ADMIN_PREFIXES = ("/api/run/", "/api/admin/")
    _ADMIN_EXACT = {"/api/logs/stream"}
    _OPTIONAL_AUTH_COMPUTE = {"/api/audit-custom", "/api/generate-single"}

    def __init__(self, app: Any, security_manager: SecurityManager):
        super().__init__(app)
        self.security = security_manager

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        # Let CORS preflight requests through cleanly without credentials
        if request.method == "OPTIONS":
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        cookie_token = request.cookies.get(self.security.COOKIE_NAME, "")
        principal = self.security.authenticate_headers_and_cookies(auth_header, cookie_token)
        request.state.principal = principal

        path = request.url.path
        is_admin_route = path in self._ADMIN_EXACT or any(path.startswith(p) for p in self._ADMIN_PREFIXES)

        if is_admin_route:
            if not principal.authenticated:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Authentication required for admin endpoint."},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            if principal.role != "admin":
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Admin role required."},
                )

        if self.security.require_auth_for_audit and path in self._OPTIONAL_AUTH_COMPUTE:
            if not principal.authenticated:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Authentication required."},
                    headers={"WWW-Authenticate": "Bearer"},
                )

        return await call_next(request)


# ---------------------------------------------------------------------------
# Pydantic Request Schemas with Strict Bounds
# ---------------------------------------------------------------------------
class AdminLoginRequest(BaseModel):
    password: str = Field(default="", max_length=256)
    api_key: str = Field(default="", max_length=256)


class CustomAuditRequest(BaseModel):
    original_code: str = Field(default="")
    modified_code: str
    test_code: str

    @field_validator("original_code", "modified_code", "test_code")
    @classmethod
    def validate_code_length(cls, v: str) -> str:
        if len(v) > MAX_CODE_LENGTH:
            raise ValueError(f"Code field exceeds {MAX_CODE_LENGTH} byte limit.")
        return v


class GenerateSingleRequest(BaseModel):
    module_name: str = Field(default="core")
    archetype: str = Field(default="custom_param_type")
    difficulty: str = Field(default="tier_1_easy")
    seed: int = Field(default=42, ge=0, le=2_147_483_647)

    @field_validator("module_name")
    @classmethod
    def validate_module_name(cls, v: str) -> str:
        val = v.strip().lower()
        if val not in _ALLOWED_MODULES:
            raise ValueError(f"Unsupported module '{v}'.")
        return val

    @field_validator("archetype")
    @classmethod
    def validate_archetype(cls, v: str) -> str:
        valid = {a.value.lower() for a in BehavioralArchetype} | {a.name.lower() for a in BehavioralArchetype}
        if v.strip().lower() not in valid:
            raise ValueError(f"Unsupported archetype '{v}'.")
        return v

    @field_validator("difficulty")
    @classmethod
    def validate_difficulty(cls, v: str) -> str:
        valid = {d.value.lower() for d in DifficultyTier} | {d.name.lower() for d in DifficultyTier}
        if v.strip().lower() not in valid:
            raise ValueError(f"Unsupported difficulty '{v}'.")
        return v


def _get_pytest_cmd() -> List[str]:
    venv_pytest = Path(__file__).resolve().parent.parent.parent / ".venv" / "bin" / "pytest"
    if venv_pytest.exists():
        return [str(venv_pytest)]
    return [sys.executable, "-m", "pytest"]


def _run_pytest_in_dir(cwd: str, test_file: str, env: dict, timeout: int = 15) -> Tuple[int, str]:
    cmd = _get_pytest_cmd() + [
        "-p",
        "no:cacheprovider",
        "-p",
        "no:tmpdir",
        "-o",
        "filterwarnings=ignore",
        "-q",
        test_file,
    ]
    try:
        res = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        output = redact_secrets(f"{res.stdout}\n{res.stderr}".strip())
        return res.returncode, output
    except subprocess.TimeoutExpired:
        return -1, f"Execution timed out after {timeout}s"
    except Exception:
        return -1, "Sandbox execution failed."


class LogEvent(BaseModel):
    timestamp: str
    message: str
    level: str = "info"
    step: Optional[str] = None
    progress: Optional[float] = None
    done: bool = False


class PipelineRunManager:
    """Manages background step execution and broadcasts live SSE logs."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        self.is_running: bool = False
        self.active_step: Optional[str] = None
        self.started_at: Optional[str] = None
        self.recent_logs: List[Dict[str, Any]] = []
        self._max_recent_logs = 600
        self._subscribers: Set[asyncio.Queue] = set()
        self._lock = threading.Lock()
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    def log(
        self,
        message: str,
        level: str = "info",
        step: Optional[str] = None,
        progress: Optional[float] = None,
        done: bool = False,
    ) -> None:
        """Thread-safe logging and broadcast to all connected SSE clients."""
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S.%f")[:-3]
        event_dict = {
            "timestamp": ts,
            "message": redact_secrets(message),
            "level": level,
            "step": step or self.active_step,
            "progress": progress,
            "done": done,
        }

        with self._lock:
            self.recent_logs.append(event_dict)
            if len(self.recent_logs) > self._max_recent_logs:
                self.recent_logs.pop(0)

            if self.loop and self._subscribers:
                for q in list(self._subscribers):
                    try:
                        self.loop.call_soon_threadsafe(q.put_nowait, event_dict)
                    except Exception:
                        pass

    def register_subscriber(self, q: asyncio.Queue) -> bool:
        with self._lock:
            if len(self._subscribers) >= MAX_SSE_SUBSCRIBERS:
                return False
            self._subscribers.add(q)
            return True

    def unregister_subscriber(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers.discard(q)

    def run_step_in_background(
        self,
        step_name: str,
        seed: int = 42,
        count: int = 19,
        task_id: Optional[str] = None,
    ) -> None:
        """Trigger background execution of a specific pipeline step."""
        with self._lock:
            if self.is_running:
                raise RuntimeError(f"Step '{self.active_step}' is currently in progress.")
            self.is_running = True
            self.active_step = step_name
            self.started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

        thread = threading.Thread(
            target=self._execute_step_worker,
            args=(step_name, seed, count, task_id),
            daemon=True,
        )
        thread.start()

    def _execute_step_worker(
        self,
        step_name: str,
        seed: int,
        count: int,
        task_id: Optional[str],
    ) -> None:
        self.log(f"[run] Starting {step_name} (seed={seed})", level="info", step=step_name)
        start_t = time.perf_counter()

        try:
            if step_name == "step1_ast":
                self._run_ast_analysis()
            elif step_name == "step2_synthesize":
                self._run_synthesize(count=count, seed=seed)
            elif step_name == "step3_validate":
                self._run_validate(seed=seed, task_id=task_id)
            elif step_name == "step4_benchmark":
                self._run_benchmark(seed=seed)
            elif step_name == "step5_report":
                self._run_report(seed=seed)
            elif step_name == "pipeline":
                self._run_full_pipeline(count=count, seed=seed)
            else:
                raise ValueError(f"Unknown pipeline step: {step_name}")

            elapsed = time.perf_counter() - start_t
            self.log(
                f"[done] {step_name} finished in {elapsed:.2f}s",
                level="success",
                step=step_name,
                progress=100.0,
                done=True,
            )
        except Exception as exc:
            logger.exception("Error executing step %s", step_name)
            self.log(f"[err] {step_name} failed ({type(exc).__name__})", level="error", step=step_name, done=True)
        finally:
            with self._lock:
                self.is_running = False
                self.active_step = None

    def _run_ast_analysis(self) -> None:
        self.log("[ast] Parsing target_repo/src/click/", step="step1_ast", progress=10.0)
        analyzer = ClickASTAnalyzer(self.config.target_repo)
        summary = analyzer.summary()
        self.log(
            f"[ast] Parsed {summary['modules_count']} modules, {summary['classes_count']} classes, {summary['functions_count']} functions",
            step="step1_ast",
            progress=60.0,
        )
        self.log(
            f"[ast] Indexed {summary['total_lines_of_code']:,} LOC ({summary['total_ast_nodes']:,} nodes)",
            step="step1_ast",
            progress=90.0,
        )
        self.log("[ast] Index updated", level="success", step="step1_ast", progress=100.0)

    def _run_synthesize(self, count: int, seed: int) -> None:
        self.log(f"[synth] Generating {count} tasks across 5 archetypes x 3 tiers", step="step2_synthesize", progress=10.0)
        synthesizer = TaskSynthesizer(self.config)
        candidates = synthesizer.synthesize_suite(count=count, seed=seed)
        self.log(
            f"[synth] Wrote {len(candidates)} candidate tasks to artifacts/candidates",
            level="success",
            step="step2_synthesize",
            progress=100.0,
        )

    def _run_validate(self, seed: int, task_id: Optional[str]) -> None:
        self.log("[verify] Loading candidates for 3-Gate verification", step="step3_validate", progress=5.0)
        candidates: List[TaskCandidate] = []
        if self.config.candidates_dir.exists():
            for tdir in sorted(self.config.candidates_dir.glob("task_*")):
                if tdir.is_dir() and ((tdir / "task.toml").exists() or (tdir / "task.json").exists()):
                    if task_id and tdir.name != task_id:
                        continue
                    try:
                        candidates.append(load_task_candidate_from_harbor_dir(tdir))
                    except Exception:
                        pass

        if not candidates:
            raise RuntimeError("No candidate tasks found to validate. Run Step 2 (Synthesis) first.")

        engine = ThreeGateVerificationEngine(self.config)
        total = len(candidates)
        verified_count = 0

        for idx, c in enumerate(candidates, 1):
            pct = round((idx / total) * 90.0, 1)
            self.log(f"[verify] ({idx}/{total}) {c.task_id}: {c.title[:28]}", step="step3_validate", progress=pct)
            rec = engine.verify_candidate(c)
            g1_str = "PASS" if rec.gate_1.passed else "FAIL"
            g2_str = "PASS" if rec.gate_2.passed else "FAIL"
            g3_str = "PASS" if rec.gate_3.passed else "FAIL"
            res_str = "VERIFIED" if rec.passed_all_gates else "REJECTED"
            level = "success" if rec.passed_all_gates else "warning"
            if rec.passed_all_gates:
                verified_count += 1
            self.log(f"[verify] {c.task_id}: G1={g1_str} G2={g2_str} G3={g3_str} -> {res_str}", level=level, step="step3_validate")

        self.log(
            f"[verify] Verified {verified_count}/{total} tasks in artifacts/verified",
            level="success",
            step="step3_validate",
            progress=100.0,
        )

    def _run_benchmark(self, seed: int) -> None:
        self.log("[bench] Loading verified tasks", step="step4_benchmark", progress=5.0)
        runner = BenchmarkRunner(self.config)
        verified_tasks = runner.load_verified_tasks()
        if not verified_tasks:
            raise RuntimeError("No verified tasks found. Run Step 3 validation first.")

        models = ["claude-3-5-sonnet", "gpt-4o", "gemini-2.5-pro", "gpt-4o-mini"]
        self.log(f"[bench] Running {len(models)} models x {len(verified_tasks)} tasks ({len(models) * len(verified_tasks)} runs)", step="step4_benchmark", progress=15.0)

        results = runner.run_benchmark(models=models, tasks=verified_tasks, seed=seed)
        self.log(f"[bench] Finished {len(results)} evaluations; wrote benchmark_raw.json", level="success", step="step4_benchmark", progress=100.0)

    def _run_report(self, seed: int) -> None:
        self.log("[report] Computing pipeline metrics", step="step5_report", progress=20.0)

        candidates: List[TaskCandidate] = []
        if self.config.candidates_dir.exists():
            for tdir in sorted(self.config.candidates_dir.glob("task_*")):
                if tdir.is_dir() and ((tdir / "task.toml").exists() or (tdir / "task.json").exists()):
                    try:
                        candidates.append(load_task_candidate_from_harbor_dir(tdir))
                    except Exception:
                        pass

        validations: List[TaskValidationRecord] = []
        target_dir = self.config.candidates_dir if self.config.candidates_dir.exists() else self.config.verified_dir
        if target_dir.exists():
            for tdir in sorted(target_dir.glob("task_*")):
                if tdir.is_dir() and (tdir / "validation_record.json").exists():
                    try:
                        v_data = json.loads((tdir / "validation_record.json").read_text(encoding="utf-8"))
                        validations.append(TaskValidationRecord.model_validate(v_data))
                    except Exception:
                        pass

        benchmarks: List[BenchmarkRecord] = []
        raw_file = self.config.reports_dir / "benchmark_raw.json"
        if raw_file.exists():
            try:
                b_list = json.loads(raw_file.read_text(encoding="utf-8"))
                benchmarks = [BenchmarkRecord.model_validate(r) for r in b_list]
            except Exception:
                pass

        analyzer = ClickASTAnalyzer(self.config.target_repo)
        ast_summary = analyzer.summary()

        reporter = BenchmarkReporter(self.config)
        j_p, m_p, h_p = reporter.generate_reports(candidates, validations, benchmarks, ast_summary)
        self.log(f"[report] Wrote {j_p.name}", step="step5_report", progress=60.0)
        self.log(f"[report] Wrote {m_p.name}", step="step5_report", progress=80.0)
        self.log(f"[report] Wrote {h_p.name}", level="success", step="step5_report", progress=100.0)

    def _run_full_pipeline(self, count: int, seed: int) -> None:
        self.log("[pipeline] Executing 5-stage pipeline", level="info", step="pipeline")
        self._run_ast_analysis()
        self._run_synthesize(count=count, seed=seed)
        self._run_validate(seed=seed, task_id=None)
        self._run_benchmark(seed=seed)
        self._run_report(seed=seed)
        self.log("[pipeline] Completed", level="success", step="pipeline")


def create_app(config: Optional[PipelineConfig] = None) -> FastAPI:
    """Create and configure the hardened FastAPI web application."""
    cfg = config or PipelineConfig()
    cfg.ensure_directories()
    runner_manager = PipelineRunManager(cfg)
    security = SecurityManager()

    static_dir = Path(__file__).resolve().parent / "static"
    static_dir.mkdir(parents=True, exist_ok=True)

    debug_enabled = (
        not security.is_production
        and os.environ.get("CLICK_BENCH_DEBUG", "").strip().lower() in {"1", "true", "yes"}
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        runner_manager.loop = asyncio.get_running_loop()
        yield

    fastapi_kwargs: Dict[str, Any] = {
        "title": "click-bench-gen Interactive Pipeline & Live Runner",
        "description": "Deterministic 5-Step AST Synthesis, 3-Gate Verification & Benchmark Suite for pallets/click",
        "version": "0.2.0",
        "debug": debug_enabled,
        "docs_url": "/docs" if debug_enabled else None,
        "redoc_url": "/redoc" if debug_enabled else None,
        "openapi_url": "/openapi.json" if debug_enabled else None,
        "lifespan": lifespan,
    }
    if "telemetry" in inspect.signature(FastAPI).parameters:
        fastapi_kwargs["telemetry"] = {
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        }
    app = FastAPI(**fastapi_kwargs)
    app.state.security = security

    # Explicit CORS origins only (never fallback to wildcard "*")
    raw_origins = os.environ.get("CLICK_BENCH_CORS_ORIGINS", "").strip()
    if raw_origins:
        cors_origins = [o.strip() for o in raw_origins.split(",") if o.strip() and o.strip() != "*"]
    else:
        cors_origins = ["http://127.0.0.1:8000", "http://localhost:8000"]

    trust_proxy = os.environ.get("CLICK_BENCH_TRUST_PROXY", "").strip().lower() in {"1", "true", "yes"}

    # Middleware order (LIFO: last registered executes outermost on request)
    app.add_middleware(AuthMiddleware, security_manager=security)
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=MAX_REQUEST_BODY_BYTES)
    app.add_middleware(RateLimitMiddleware, trust_proxy=trust_proxy)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )
    app.add_middleware(SecurityHeadersMiddleware)

    def _require_admin(request: Request) -> AuthPrincipal:
        principal: AuthPrincipal = getattr(
            request.state,
            "principal",
            AuthPrincipal(authenticated=False, role="viewer", method="anonymous"),
        )
        if not principal.authenticated:
            raise HTTPException(status_code=401, detail="Authentication required.")
        if principal.role != "admin":
            raise HTTPException(status_code=403, detail="Admin privileges required.")
        return principal

    # -------------------------------------------------------------------------
    # Authentication & Admin Endpoints
    # -------------------------------------------------------------------------
    @app.get("/api/auth/me")
    def get_auth_status(request: Request) -> Dict[str, Any]:
        """Return current caller authentication role without exposing secrets."""
        principal: AuthPrincipal = getattr(
            request.state,
            "principal",
            AuthPrincipal(authenticated=False, role="viewer", method="anonymous"),
        )
        return {
            "authenticated": principal.authenticated,
            "role": principal.role,
            "auth_configured": security.auth_configured,
        }

    @app.post("/api/auth/login")
    def admin_login(req: AdminLoginRequest, request: Request) -> JSONResponse:
        """Verify admin password (scrypt) or API key and set HttpOnly session cookie."""
        if not security.verify_admin_credentials(password=req.password, api_key=req.api_key):
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        token = security.create_session_token(role="admin")
        proto = request.headers.get("x-forwarded-proto", "").lower()
        is_https = request.url.scheme == "https" or proto == "https"

        resp = JSONResponse(
            status_code=200,
            content={"authenticated": True, "role": "admin"},
        )
        resp.set_cookie(
            key=security.COOKIE_NAME,
            value=token,
            max_age=security.SESSION_TTL_SECONDS,
            httponly=True,
            secure=is_https,
            samesite="strict",
            path="/",
        )
        return resp

    @app.post("/api/auth/logout")
    def admin_logout(request: Request) -> JSONResponse:
        """Revoke active session token and clear HttpOnly session cookie."""
        cookie_token = request.cookies.get(security.COOKIE_NAME, "")
        if cookie_token:
            security.revoke_session_token(cookie_token)
        resp = JSONResponse(status_code=200, content={"authenticated": False, "role": "viewer"})
        resp.delete_cookie(key=security.COOKIE_NAME, path="/")
        return resp

    @app.get("/api/admin/security-status")
    def get_admin_security_status(_: AuthPrincipal = Depends(_require_admin)) -> Dict[str, Any]:
        """Return sanitized security configuration flags (admin-only)."""
        return {
            "environment": "production" if security.is_production else "development",
            "debug_enabled": debug_enabled,
            "password_hash_configured": bool(security.admin_password_hash),
            "api_key_configured": bool(security.api_key),
            "cors_origins": cors_origins,
            "trust_proxy": trust_proxy,
            "rate_limit_enabled": True,
            "max_request_bytes": MAX_REQUEST_BODY_BYTES,
        }

    # -------------------------------------------------------------------------
    # Public Read API Endpoints
    # -------------------------------------------------------------------------
    @app.get("/api/health")
    def get_health() -> Dict[str, Any]:
        """Lightweight health check endpoint used by the SPA to detect live FastAPI backend."""
        return {
            "status": "ok",
            "mode": "fastapi",
            "pinned_commit": cfg.pinned_commit[:8],
            "seed": cfg.seed,
        }

    @app.get("/api/status")
    def get_status() -> Dict[str, Any]:
        """Return current status of all 5 pipeline stages and background runner."""
        cand_count = sum(1 for p in cfg.candidates_dir.glob("task_*") if p.is_dir()) if cfg.candidates_dir.exists() else 0
        verified_count = sum(1 for p in cfg.verified_dir.glob("task_*") if p.is_dir()) if cfg.verified_dir.exists() else 0
        has_bench = (cfg.reports_dir / "benchmark_raw.json").exists()
        has_metrics = (cfg.reports_dir / "metrics.json").exists()

        return {
            "is_running": runner_manager.is_running,
            "active_step": runner_manager.active_step,
            "started_at": runner_manager.started_at,
            "ast_analyzed": (cfg.target_repo / "src" / "click").exists(),
            "candidates_count": cand_count,
            "verified_count": verified_count,
            "has_benchmark": has_bench,
            "has_metrics": has_metrics,
            "pinned_commit": cfg.pinned_commit[:8],
            "seed": cfg.seed,
            "steps": {
                "step1_ast": {"name": "Static AST Analysis", "status": "Ready", "verified": True},
                "step2_synthesize": {"name": "Task Synthesis", "status": f"{cand_count} Tasks", "verified": cand_count >= 15},
                "step3_validate": {"name": "3-Gate Sandbox", "status": f"{verified_count} Verified", "verified": verified_count >= 15},
                "step4_benchmark": {"name": "Multi-LLM Benchmark", "status": "Complete" if has_bench else "Pending", "verified": has_bench},
                "step5_report": {"name": "Metrics & Dashboard", "status": "Ready" if has_metrics else "Pending", "verified": has_metrics},
            },
        }

    @app.get("/api/ast")
    def get_ast_overview() -> Dict[str, Any]:
        """Return static AST overview, symbol tree, and token count statistics."""
        analyzer = ClickASTAnalyzer(cfg.target_repo)
        summary = analyzer.summary()

        modules_tree: Dict[str, Any] = {}
        for m_name, m_obj in analyzer.modules.items():
            classes_dict = {}
            for c_name, c_info in m_obj.classes.items():
                methods_list = []
                for meth_name, meth_info in c_info.methods.items():
                    methods_list.append({
                        "name": meth_name,
                        "args": meth_info.args,
                        "lineno": meth_info.lineno,
                        "end_lineno": meth_info.end_lineno,
                        "complexity": meth_info.complexity_score,
                        "docstring": meth_info.docstring,
                    })
                classes_dict[c_name] = {
                    "name": c_name,
                    "bases": c_info.bases,
                    "lineno": c_info.lineno,
                    "end_lineno": c_info.end_lineno,
                    "docstring": c_info.docstring,
                    "methods_count": len(c_info.methods),
                    "methods": methods_list,
                }

            functions_dict = {}
            for f_name, f_info in m_obj.functions.items():
                functions_dict[f_name] = {
                    "name": f_name,
                    "args": f_info.args,
                    "lineno": f_info.lineno,
                    "end_lineno": f_info.end_lineno,
                    "complexity": f_info.complexity_score,
                    "docstring": f_info.docstring,
                }

            modules_tree[m_name] = {
                "name": m_name,
                "file": f"src/click/{m_name}.py",
                "lines": getattr(m_obj, "total_lines", getattr(m_obj, "lines", 0)),
                "ast_nodes": getattr(m_obj, "total_nodes", getattr(m_obj, "ast_nodes", 0)),
                "classes": classes_dict,
                "functions": functions_dict,
            }

        total_loc = summary["total_lines_of_code"]
        full_repo_tokens_est = int(total_loc * 4.5)
        avg_target_loc = 145
        avg_target_tokens_est = int(avg_target_loc * 4.5)
        reduction_pct = round((1.0 - (avg_target_tokens_est / full_repo_tokens_est)) * 100.0, 1)

        return {
            "summary": summary,
            "modules": modules_tree,
            "efficiency": {
                "full_repo_loc": total_loc,
                "full_repo_tokens_est": full_repo_tokens_est,
                "average_target_loc": avg_target_loc,
                "average_target_tokens_est": avg_target_tokens_est,
                "token_reduction_pct": reduction_pct,
                "speedup_multiplier": f"{round(full_repo_tokens_est / avg_target_tokens_est, 1)}x",
            },
        }

    @app.get("/api/ast/source")
    def get_ast_source(
        file: str = Query(..., max_length=120, description="Relative file path, e.g. src/click/core.py"),
        start: int = Query(1, ge=1, le=50_000),
        end: int = Query(100, ge=1, le=50_000),
    ) -> Dict[str, Any]:
        """Extract exact source slice for an AST target strictly inside target_repo/src/click/*.py."""
        if "\x00" in file or "\\" in file:
            raise HTTPException(status_code=400, detail="Invalid file path.")

        click_root = (cfg.target_repo / "src" / "click").resolve()
        try:
            target_path = (cfg.target_repo / file).resolve()
            if not target_path.is_relative_to(click_root):
                raise HTTPException(status_code=400, detail="Invalid file path: path traversal detected.")
        except (ValueError, RuntimeError):
            raise HTTPException(status_code=400, detail="Invalid file path.")

        if target_path.suffix != ".py" or not target_path.exists() or not target_path.is_file():
            raise HTTPException(status_code=404, detail="Source file not found.")

        if end < start or (end - start) > 4000:
            raise HTTPException(status_code=400, detail="Invalid line range (max span 4000 lines).")

        try:
            all_lines = target_path.read_text(encoding="utf-8").splitlines()
            total_lines = len(all_lines)
            safe_start = max(1, start)
            safe_end = min(total_lines, max(safe_start, end))
            sliced = all_lines[safe_start - 1 : safe_end]

            return {
                "file": f"src/click/{target_path.name}",
                "total_lines": total_lines,
                "start_line": safe_start,
                "end_line": safe_end,
                "lines_count": len(sliced),
                "content": "\n".join(sliced),
            }
        except Exception:
            logger.exception("Failed reading source slice for %s", target_path.name)
            raise HTTPException(status_code=500, detail="Failed reading source slice.")

    @app.get("/api/tasks")
    def list_tasks() -> List[Dict[str, Any]]:
        """List all verified tasks with validation status, tier, and archetype metadata."""
        tasks: List[Dict[str, Any]] = []
        source_dir = cfg.verified_dir if cfg.verified_dir.exists() and any(cfg.verified_dir.glob("task_*")) else cfg.candidates_dir

        if not source_dir.exists():
            return tasks

        for tdir in sorted(source_dir.glob("task_*")):
            if tdir.is_dir() and ((tdir / "task.toml").exists() or (tdir / "task.json").exists()):
                try:
                    cand = load_task_candidate_from_harbor_dir(tdir)
                    is_verified = (cfg.verified_dir / tdir.name).exists()

                    val_record = {}
                    val_file = tdir / "validation_record.json"
                    if val_file.exists():
                        val_record = json.loads(val_file.read_text(encoding="utf-8"))

                    tasks.append({
                        "task_id": cand.task_id or tdir.name,
                        "title": cand.title,
                        "archetype": cand.archetype.value,
                        "difficulty": cand.difficulty.value,
                        "target_files": cand.target_files,
                        "target_symbols": cand.target_symbols,
                        "verified": is_verified or val_record.get("passed_all_gates", False),
                        "gate_1": val_record.get("gate_1", {}).get("passed", False),
                        "gate_2": val_record.get("gate_2", {}).get("passed", False),
                        "gate_3": val_record.get("gate_3", {}).get("passed", False),
                        "kill_rate_pct": (val_record.get("gate_3", {}).get("details") or {}).get("kill_rate_pct", 100.0 if is_verified else 0.0),
                    })
                except Exception:
                    logger.warning("Error reading task metadata for %s", tdir.name)

        return tasks

    @app.get("/api/tasks/{task_id}")
    def get_task_detail(task_id: str) -> Dict[str, Any]:
        """Return complete task detail: specs, patches, 3 gates, mutant check, and prompt."""
        if not re.match(r"^task_[a-zA-Z0-9_\-]+$", task_id):
            raise HTTPException(status_code=400, detail="Invalid task_id format. Expected format 'task_001'.")

        tdir = (cfg.verified_dir / task_id).resolve()
        if not tdir.is_relative_to(cfg.verified_dir.resolve()) or not tdir.exists():
            tdir = (cfg.candidates_dir / task_id).resolve()
            if not tdir.is_relative_to(cfg.candidates_dir.resolve()) or not tdir.exists():
                raise HTTPException(status_code=404, detail="Task not found.")

        if not (tdir / "task.toml").exists() and not (tdir / "task.json").exists():
            raise HTTPException(status_code=404, detail="Task not found.")

        candidate = load_task_candidate_from_harbor_dir(tdir)

        spec_file = (tdir / "instruction.md") if (tdir / "instruction.md").exists() else (tdir / "specification.md")
        sol_file = (tdir / "solution" / "solution.patch") if (tdir / "solution" / "solution.patch").exists() else (tdir / "solution.patch")
        test_file = (tdir / "tests" / "test.patch") if (tdir / "tests" / "test.patch").exists() else (tdir / "test.patch")
        spec = spec_file.read_text(encoding="utf-8") if spec_file.exists() else candidate.specification
        sol_patch = sol_file.read_text(encoding="utf-8") if sol_file.exists() else candidate.solution_patch
        test_patch = test_file.read_text(encoding="utf-8") if test_file.exists() else candidate.test_patch
        mutant_patch = (tdir / "mutant.patch").read_text(encoding="utf-8") if (tdir / "mutant.patch").exists() else ""

        val_record = {}
        val_file = tdir / "validation_record.json"
        if val_file.exists():
            val_record = json.loads(val_file.read_text(encoding="utf-8"))

        sanitized_prompt = ModelPromptBuilder.build_prompt(candidate, cfg.target_repo)

        model_evals: Dict[str, Any] = {}
        raw_bench = cfg.reports_dir / "benchmark_raw.json"
        if raw_bench.exists():
            try:
                records = json.loads(raw_bench.read_text(encoding="utf-8"))
                for r in records:
                    if r.get("task_id") == task_id:
                        m_name = r.get("model_name", "unknown")
                        model_evals[m_name] = {
                            "pass_at_1": r.get("pass_at_1", False),
                            "regression_free": r.get("regression_free", True),
                            "syntax_valid": r.get("syntax_valid", True),
                            "execution_time_seconds": r.get("execution_time_seconds", 0.0),
                            "tokens_used": r.get("tokens_used", 0),
                            "error_message": r.get("error_message"),
                            "generated_patch": r.get("generated_patch", ""),
                        }
            except Exception:
                logger.warning("Error reading benchmark_raw.json")

        return {
            "task_id": candidate.task_id,
            "title": candidate.title,
            "archetype": candidate.archetype.value,
            "difficulty": candidate.difficulty.value,
            "target_files": candidate.target_files,
            "target_symbols": candidate.target_symbols,
            "test_file_path": candidate.test_file_path,
            "specification": spec,
            "solution_patch": sol_patch,
            "test_patch": test_patch,
            "mutant_patch": mutant_patch,
            "validation_record": val_record,
            "prompt_context": sanitized_prompt,
            "model_evaluations": model_evals,
        }

    @app.get("/api/benchmark")
    def get_benchmark_overview() -> Dict[str, Any]:
        """Return multi-model Pass@1, latency, tokens, and breakdown matrices."""
        metrics_file = cfg.reports_dir / "metrics.json"
        if not metrics_file.exists():
            return {
                "has_benchmark": False,
                "models_benchmark": {},
                "archetype_pass_matrix": {},
                "difficulty_pass_matrix": {},
            }

        try:
            data = json.loads(metrics_file.read_text(encoding="utf-8"))
            raw_records = []
            raw_file = cfg.reports_dir / "benchmark_raw.json"
            if raw_file.exists():
                try:
                    raw_records = json.loads(raw_file.read_text(encoding="utf-8"))
                except Exception:
                    pass
            models_bench = data.get("models_benchmark", {})
            return {
                "has_benchmark": True,
                "metadata": data.get("metadata", {}),
                "models": list(models_bench.keys()),
                "models_benchmark": models_bench,
                "archetype_pass_matrix": data.get("archetype_pass_matrix", {}),
                "difficulty_pass_matrix": data.get("difficulty_pass_matrix", {}),
                "gate_verification": data.get("gate_verification", {}),
                "records": raw_records,
            }
        except Exception:
            logger.exception("Failed loading metrics.json")
            raise HTTPException(status_code=500, detail="Failed loading benchmark metrics.")

    @app.get("/api/metrics")
    def get_full_metrics() -> Dict[str, Any]:
        """Return the complete metrics.json content."""
        metrics_file = cfg.reports_dir / "metrics.json"
        if not metrics_file.exists():
            raise HTTPException(status_code=404, detail="metrics.json not found. Run Step 5 first.")
        try:
            return json.loads(metrics_file.read_text(encoding="utf-8"))
        except Exception:
            logger.exception("Failed reading metrics.json")
            raise HTTPException(status_code=500, detail="Failed reading metrics.")

    # -------------------------------------------------------------------------
    # Interactive Developer Productivity Studio Endpoints
    # -------------------------------------------------------------------------
    @app.post("/api/audit-custom")
    def audit_custom_code(req: CustomAuditRequest) -> Dict[str, Any]:
        """Audit user-provided code and test suite using 3-Gate verification & AST mutation testing."""
        if not req.modified_code.strip():
            raise HTTPException(status_code=400, detail="modified_code cannot be empty")
        if not req.test_code.strip():
            raise HTTPException(status_code=400, detail="test_code cannot be empty")

        total_len = len(req.original_code) + len(req.modified_code) + len(req.test_code)
        if total_len > MAX_TOTAL_CODE_LENGTH:
            raise HTTPException(status_code=400, detail=f"Total code payload exceeds {MAX_TOTAL_CODE_LENGTH} byte limit.")

        for label, code, is_test in [
            ("modified_code", req.modified_code, False),
            ("test_code", req.test_code, True),
            ("original_code", req.original_code, False),
        ]:
            if code.strip():
                err = validate_user_python_code(code, label, is_test_file=is_test)
                if err:
                    raise HTTPException(status_code=400, detail=err)

        original_code = req.original_code if req.original_code.strip() else "# Empty baseline\n"

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            target_mod = temp_path / "target_module.py"
            compat_mod = temp_path / "module.py"
            test_mod = temp_path / "test_target_module.py"

            click_src = str(cfg.target_repo / "src")
            env = build_clean_subprocess_env(
                sandbox_dir=temp_dir,
                pythonpath_entries=[temp_dir, click_src],
                disable_pytest_plugins=True,
            )

            # Gate 1: Fail-to-Pass Check on baseline code
            target_mod.write_text(original_code, encoding="utf-8")
            compat_mod.write_text(original_code, encoding="utf-8")
            test_mod.write_text(req.test_code, encoding="utf-8")

            g1_code, g1_out = _run_pytest_in_dir(temp_dir, "test_target_module.py", env, timeout=15)
            gate_1_passed = (g1_code != 0)
            gate_1_res = {
                "passed": gate_1_passed,
                "exit_code": g1_code,
                "summary": "Tests fail on baseline code as required." if gate_1_passed else "Tests pass on baseline code without changes; fails Gate 1.",
                "output": g1_out[:8000],
            }

            # Gate 2: Correctness Check on modified code
            target_mod.write_text(req.modified_code, encoding="utf-8")
            compat_mod.write_text(req.modified_code, encoding="utf-8")

            g2_code, g2_out = _run_pytest_in_dir(temp_dir, "test_target_module.py", env, timeout=15)
            gate_2_passed = (g2_code == 0)
            gate_2_res = {
                "passed": gate_2_passed,
                "exit_code": g2_code,
                "summary": "Tests pass on modified code." if gate_2_passed else "Modified code fails tests.",
                "output": g2_out[:8000],
            }

            # Gate 3: AST Mutation Kill Rate & Weak-Spot Detection
            mutator = ASTCodeMutator(seed=42)
            mutants = mutator.generate_all_mutants(req.modified_code, filename="target_module.py", max_mutants=10)

            if not mutants:
                fallback_code = mutator._fallback_mutation(req.modified_code)
                if fallback_code != req.modified_code:
                    diff = "".join(difflib.unified_diff(
                        req.modified_code.splitlines(keepends=True),
                        fallback_code.splitlines(keepends=True),
                        fromfile="a/target_module.py",
                        tofile="b/target_module.py",
                    ))
                    mutants.append({
                        "id": "mutant_01",
                        "strategy": "fallback",
                        "description": "Bypassed method logic: injected early None return",
                        "lineno": 1,
                        "mutated_code": fallback_code,
                        "diff": diff,
                    })

            mutant_evals = []
            for m in mutants:
                target_mod.write_text(m["mutated_code"], encoding="utf-8")
                compat_mod.write_text(m["mutated_code"], encoding="utf-8")
                m_code, m_out = _run_pytest_in_dir(temp_dir, "test_target_module.py", env, timeout=10)

                is_killed = (m_code != 0)
                mutant_evals.append({
                    "id": m["id"],
                    "strategy": m["strategy"],
                    "description": m["description"],
                    "lineno": m.get("lineno"),
                    "status": "KILLED" if is_killed else "SURVIVED",
                    "diff": m["diff"],
                    "output": m_out[:250],
                })

            total_mutants = len(mutant_evals)
            killed_count = sum(1 for m in mutant_evals if m["status"] == "KILLED")
            survived_count = total_mutants - killed_count
            kill_rate_pct = round((killed_count / total_mutants) * 100.0, 1) if total_mutants > 0 else 100.0
            gate_3_passed = (kill_rate_pct >= 80.0)

            weak_spots = [m for m in mutant_evals if m["status"] == "SURVIVED"]
            gate_3_res = {
                "passed": gate_3_passed,
                "mutation_kill_rate_pct": kill_rate_pct,
                "total_mutants": total_mutants,
                "killed_mutants": killed_count,
                "survived_mutants": survived_count,
                "summary": f"{killed_count}/{total_mutants} mutants killed ({kill_rate_pct}%)" + ("" if gate_3_passed else f"; {survived_count} survived."),
                "mutants": mutant_evals,
                "weak_spots": weak_spots,
            }

            return {
                "success": True,
                "gate_1": gate_1_res,
                "gate_2": gate_2_res,
                "gate_3": gate_3_res,
                "overall_passed": gate_1_passed and gate_2_passed and gate_3_passed,
            }

    @app.post("/api/generate-single")
    def generate_single_feature(req: GenerateSingleRequest) -> Dict[str, Any]:
        """Synthesize and 3-Gate verify a single feature task on-demand."""
        arch_map = {a.value.lower(): a for a in BehavioralArchetype}
        for a in BehavioralArchetype:
            arch_map[a.name.lower()] = a
        arch_enum = arch_map[req.archetype.lower()]

        diff_map = {d.value.lower(): d for d in DifficultyTier}
        for d in DifficultyTier:
            diff_map[d.name.lower()] = d
        diff_enum = diff_map[req.difficulty.lower()]

        synth = TaskSynthesizer(cfg)
        unique_id = uuid.uuid4().hex[:6]
        task_id = f"feat_{unique_id}"
        candidate = synth.generate_task(task_id, arch_enum, diff_enum, seed=req.seed)

        import tempfile
        with tempfile.TemporaryDirectory(prefix="click_bench_single_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            iso_cfg = cfg.model_copy(
                update={
                    "candidates_dir": tmp_path / "candidates",
                    "verified_dir": tmp_path / "verified",
                    "worktrees_dir": tmp_path / "worktrees",
                }
            )
            iso_cfg.ensure_directories()
            engine = ThreeGateVerificationEngine(iso_cfg)
            val_record = engine.verify_candidate(candidate, promote=False)

        return {
            "success": True,
            "task_id": candidate.task_id,
            "title": candidate.title,
            "archetype": candidate.archetype.value,
            "difficulty": candidate.difficulty.value,
            "target_files": candidate.target_files,
            "target_symbols": candidate.target_symbols,
            "specification": candidate.specification,
            "solution_patch": candidate.solution_patch,
            "test_patch": candidate.test_patch,
            "mutant_patch": candidate.ast_context.get("mutant_diff", ""),
            "validation_record": val_record.model_dump(),
            "passed_all_gates": val_record.passed_all_gates,
        }

    # -------------------------------------------------------------------------
    # Admin-Protected Live Pipeline Execution & Real-Time SSE Logs
    # -------------------------------------------------------------------------
    @app.post("/api/run/{step}")
    def trigger_step(
        step: str,
        seed: int = Query(42, ge=0, le=2_147_483_647),
        count: int = Query(19, ge=1, le=50),
        task_id: Optional[str] = Query(None, pattern=r"^task_[a-zA-Z0-9_\-]+$"),
        _: AuthPrincipal = Depends(_require_admin),
    ) -> Dict[str, Any]:
        """Trigger live execution of a pipeline step with real-time log streaming (admin-only)."""
        allowed_steps = {"step1_ast", "step2_synthesize", "step3_validate", "step4_benchmark", "step5_report", "pipeline"}
        if step not in allowed_steps:
            raise HTTPException(status_code=400, detail=f"Invalid step '{step}'. Allowed: {sorted(allowed_steps)}")

        if runner_manager.is_running:
            raise HTTPException(status_code=409, detail=f"Step '{runner_manager.active_step}' is already executing.")

        try:
            runner_manager.run_step_in_background(step_name=step, seed=seed, count=count, task_id=task_id)
            return {
                "success": True,
                "message": f"Step '{step}' launched successfully in background.",
                "step": step,
                "seed": seed,
            }
        except RuntimeError as e:
            raise HTTPException(status_code=409, detail=str(e))

    @app.get("/api/logs/stream")
    async def stream_logs(
        request: Request,
        _: AuthPrincipal = Depends(_require_admin),
    ) -> StreamingResponse:
        """Stream live execution events and terminal logs via SSE (admin-only)."""
        client_queue: asyncio.Queue = asyncio.Queue(maxsize=256)
        if not runner_manager.register_subscriber(client_queue):
            raise HTTPException(status_code=503, detail="Too many active log stream clients.")

        async def event_generator() -> AsyncGenerator[str, None]:
            try:
                with runner_manager._lock:
                    initial_logs = list(runner_manager.recent_logs[-80:])
                for log_item in initial_logs:
                    yield f"data: {json.dumps(log_item)}\n\n"

                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        event = await asyncio.wait_for(client_queue.get(), timeout=20.0)
                        yield f"data: {json.dumps(event)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
            finally:
                runner_manager.unregister_subscriber(client_queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-store",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # -------------------------------------------------------------------------
    # Frontend SPA Mount
    # -------------------------------------------------------------------------
    index_html_path = static_dir / "index.html"

    @app.get("/", response_class=FileResponse)
    def serve_spa() -> Any:
        if not index_html_path.exists():
            return JSONResponse(
                status_code=200,
                content={"message": "click-bench-gen API online. SPA index.html will be generated."},
            )
        return FileResponse(index_html_path)

    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    return app
