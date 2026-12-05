"""Typer CLI entrypoint for click-bench pipeline."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import List, Optional
from dotenv import load_dotenv
import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from click_bench.ast_analyzer import ClickASTAnalyzer
from click_bench.benchmark import BenchmarkRunner
from click_bench.config import (
    BehavioralArchetype,
    BenchmarkRecord,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    TaskValidationRecord,
    load_task_candidate_from_harbor_dir,
)
from click_bench.reporter import BenchmarkReporter
from click_bench.sandbox import ThreeGateVerificationEngine
from click_bench.security import hash_password
from click_bench.synthesizer import TaskSynthesizer

load_dotenv(override=False)

app = typer.Typer(
    name="click-bench",
    help="Deterministic Feature-Task Synthesis & 3-Gate Verification Pipeline for pallets/click",
    add_completion=False,
)
console = Console()


def get_config(
    root: Optional[Path] = None,
    seed: int = 42,
) -> PipelineConfig:
    cfg = PipelineConfig(seed=seed)
    if root:
        cfg.project_root = root
        cfg.target_repo = root / "target_repo"
        cfg.candidates_dir = root / "artifacts" / "candidates"
        cfg.verified_dir = root / "artifacts" / "verified"
        cfg.reports_dir = root / "artifacts" / "reports"
    cfg.ensure_directories()
    return cfg


def _prepare_target_repo(
    cfg: PipelineConfig,
    repo: Optional[str],
    commit: Optional[str],
) -> None:
    """Resolve local or remote repository URL + commit into cfg.target_repo."""
    import shutil
    import subprocess

    target_commit = commit or cfg.pinned_commit
    if repo:
        cfg.repo_url = repo
        repo_path = Path(repo)
        if repo_path.exists():
            if cfg.target_repo.resolve() != repo_path.resolve():
                if cfg.target_repo.exists() and (repo != str(cfg.target_repo)):
                    slug = repo_path.name.replace(" ", "_")
                    dest = cfg.project_root / "artifacts" / "repos" / slug
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if not dest.exists():
                        shutil.copytree(repo_path, dest)
                    cfg.target_repo = dest
                else:
                    cfg.target_repo = repo_path
        else:
            slug = repo.rstrip("/").split("/")[-1].removesuffix(".git") or "custom_repo"
            dest = cfg.project_root / "artifacts" / "repos" / slug
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                res = subprocess.run(["git", "clone", repo, str(dest)], capture_output=True, text=True)
                if res.returncode != 0:
                    console.print(f"[red]Failed to clone {repo}: {res.stderr}[/red]")
                    raise typer.Exit(code=1)
            cfg.target_repo = dest

    if not cfg.target_repo.exists():
        console.print(f"[yellow]Cloning {cfg.repo_url} into {cfg.target_repo}...[/yellow]")
        res = subprocess.run(
            ["git", "clone", cfg.repo_url, str(cfg.target_repo)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            console.print(f"[red]Failed to clone {cfg.repo_url}: {res.stderr}[/red]")
            raise typer.Exit(code=1)

    if commit:
        cfg.pinned_commit = target_commit
        subprocess.run(
            ["git", "-C", str(cfg.target_repo), "checkout", target_commit],
            capture_output=True,
            text=True,
        )
    elif cfg.repo_url == "https://github.com/pallets/click.git":
        subprocess.run(
            ["git", "-C", str(cfg.target_repo), "checkout", cfg.pinned_commit],
            capture_output=True,
            text=True,
        )


@app.command()
def init(
    target_repo: Optional[Path] = typer.Option(
        None, "--target-repo", "-t", help="Path to local target repository clone."
    ),
    repo: Optional[str] = typer.Option(
        None, "--repo", help="Git URL or local path of target pure-Python repository."
    ),
    commit: Optional[str] = typer.Option(
        None, "--commit", help="Pinned git commit SHA for --repo."
    ),
    seed: int = typer.Option(42, "--seed", "-s", help="Default pipeline RNG seed."),
) -> None:
    """Initialize repository, verify pinned commit, and analyze AST structure."""
    cfg = get_config(seed=seed)
    console.print(Panel.fit("[bold cyan]Initializing Benchmark Repository Environment[/bold cyan]"))

    if target_repo:
        cfg.target_repo = target_repo
    _prepare_target_repo(cfg, repo, commit)

    analyzer = ClickASTAnalyzer(cfg.target_repo)
    summary = analyzer.summary()

    table = Table(title="Repository Baseline Verified", border_style="cyan")
    table.add_column("Property", style="bold")
    table.add_column("Value")
    table.add_row("Repository", cfg.repo_url)
    table.add_row("Pinned Commit", f"`{cfg.pinned_commit[:12]}`")
    table.add_row("Source Root", str(analyzer.src_path))
    table.add_row("Python Modules", str(summary["modules_count"]))
    table.add_row("Classes Analyzed", str(summary["classes_count"]))
    table.add_row("Functions & Methods", f"{summary['functions_count']} fns / {summary['methods_count']} methods")
    table.add_row("Lines of Code", f"{summary['total_lines_of_code']:,} LOC")
    table.add_row("Total AST Nodes", f"{summary['total_ast_nodes']:,} nodes")
    table.add_row("Artifacts Root", str(cfg.project_root / "artifacts"))
    console.print(table)


@app.command()
def generate(
    count: int = typer.Option(19, "--count", "-n", help="Number of tasks to synthesize."),
    seed: int = typer.Option(42, "--seed", "-s", help="RNG seed for deterministic synthesis."),
    repo: Optional[str] = typer.Option(None, "--repo", help="Git URL or local path of target repository."),
    commit: Optional[str] = typer.Option(None, "--commit", help="Pinned git commit SHA."),
) -> None:
    """Statically inspect target repo via AST and synthesize feature tasks across archetypes."""
    if count < 1:
        console.print("[red]Task count must be at least 1.[/red]")
        raise typer.Exit(code=1)

    cfg = get_config(seed=seed)
    _prepare_target_repo(cfg, repo, commit)
    console.print(Panel.fit(f"[bold cyan]Synthesizing {count} Tasks (Seed: {seed})[/bold cyan]"))

    synthesizer = TaskSynthesizer(cfg)
    candidates = synthesizer.synthesize_suite(count=count, seed=seed)

    table = Table(title=f"Synthesized {len(candidates)} Candidate Tasks", border_style="green")
    table.add_column("ID", style="bold")
    table.add_column("Feature Title")
    table.add_column("Behavioral Archetype")
    table.add_column("Difficulty Tier")
    table.add_column("Target File(s)")

    for c in candidates:
        table.add_row(
            c.task_id,
            c.title,
            c.archetype.value,
            c.difficulty.value,
            ", ".join(c.target_files),
        )

    console.print(table)
    console.print(f"[green]Saved {len(candidates)} candidates to {cfg.candidates_dir}[/green]")


@app.command()
def validate(
    seed: int = typer.Option(42, "--seed", "-s", help="RNG seed for mutation testing."),
) -> None:
    """Run 3-Gate verification on candidate tasks inside isolated worktrees."""
    cfg = get_config(seed=seed)
    console.print(Panel.fit("[bold cyan]3-Gate Verification Sandbox[/bold cyan]"))

    candidates: List[TaskCandidate] = []
    for tdir in sorted(cfg.candidates_dir.iterdir()):
        if tdir.is_dir() and ((tdir / "task.toml").exists() or (tdir / "task.json").exists()):
            candidates.append(load_task_candidate_from_harbor_dir(tdir))

    if not candidates:
        console.print("[yellow]No candidate tasks found in artifacts/candidates/. Run 'click-bench generate' first.[/yellow]")
        raise typer.Exit(code=1)

    engine = ThreeGateVerificationEngine(cfg)
    validations: List[TaskValidationRecord] = []

    table = Table(title="3-Gate Verification Results", border_style="magenta")
    table.add_column("Task ID", style="bold")
    table.add_column("Title")
    table.add_column("Gate 1 (F2P)", justify="center")
    table.add_column("Gate 2 (Sol)", justify="center")
    table.add_column("Gate 3 (Mut)", justify="center")
    table.add_column("Outcome", justify="center")

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}")) as progress:
        v_task = progress.add_task("[cyan]Validating candidates...", total=len(candidates))

        for c in candidates:
            progress.update(v_task, description=f"[cyan]Testing {c.task_id}: {c.title[:30]}...")
            rec = engine.verify_candidate(c)
            validations.append(rec)

            g1 = "[green]PASS[/green]" if rec.gate_1.passed else "[red]FAIL[/red]"
            g2 = "[green]PASS[/green]" if rec.gate_2.passed else "[red]FAIL[/red]"
            g3 = "[green]PASS[/green]" if rec.gate_3.passed else "[red]FAIL[/red]"
            outcome = "[bold green]VERIFIED[/bold green]" if rec.passed_all_gates else "[bold red]REJECTED[/bold red]"

            table.add_row(c.task_id, c.title[:38], g1, g2, g3, outcome)
            progress.advance(v_task)

    console.print(table)
    verified_count = sum(1 for v in validations if v.passed_all_gates)
    yield_pct = (verified_count / len(candidates) * 100.0) if candidates else 0.0
    console.print(f"[bold green]Verified {verified_count}/{len(candidates)} tasks ({yield_pct:.1f}% yield) in {cfg.verified_dir}[/bold green]")
    if verified_count == 0:
        console.print("[bold red]ERROR: 0 tasks verified across all gates. Failing hard.[/bold red]")
        raise typer.Exit(code=1)


@app.command()
def benchmark(
    models: Optional[List[str]] = typer.Option(
        None,
        "--model",
        "-m",
        help="Model names to evaluate (e.g. claude-3-5-sonnet, gpt-4o, gemini-2.5-pro, gpt-4o-mini).",
    ),
    seed: int = typer.Option(42, "--seed", "-s", help="Benchmark evaluation RNG seed."),
) -> None:
    """Benchmark multiple LLMs on verified tasks measuring Pass@1 and regressions."""
    cfg = get_config(seed=seed)
    console.print(Panel.fit("[bold cyan]Evaluating Multi-LLM Benchmark Suite[/bold cyan]"))

    runner = BenchmarkRunner(cfg)
    verified_tasks = runner.load_verified_tasks()

    if not verified_tasks:
        console.print("[yellow]No verified tasks found in artifacts/verified/. Run 'click-bench validate' first.[/yellow]")
        raise typer.Exit(code=1)

    eval_models = models or [
        "gemini:gemini-3.5-flash-lite",
        "gemini:gemini-3.8-flash",
    ]

    console.print(f"Evaluating [bold]{len(eval_models)}[/bold] models on [bold]{len(verified_tasks)}[/bold] verified tasks...")
    results = runner.run_benchmark(models=eval_models, tasks=verified_tasks, seed=seed)

    from click_bench.reporter import MetricsAggregator
    aggregator = MetricsAggregator(cfg)
    metrics = aggregator.compute_all_metrics(verified_tasks, [], results)
    model_stats = metrics["models_benchmark"]

    table = Table(title="LLM Pass@1 Benchmark Leaderboard", border_style="yellow")
    table.add_column("Model Family", style="bold")
    table.add_column("Pass@1 (%)", justify="right")
    table.add_column("Regression-Free (%)", justify="right")
    table.add_column("Syntax Valid (%)", justify="right")
    table.add_column("Avg Latency", justify="right")
    table.add_column("Avg Tokens", justify="right")

    sorted_models = sorted(model_stats.items(), key=lambda kv: kv[1]["pass_at_1_pct"], reverse=True)
    for m_name, s in sorted_models:
        table.add_row(
            m_name,
            f"{s['pass_at_1_pct']}%",
            f"{s['regression_free_pct']}%",
            f"{s['syntax_valid_pct']}%",
            f"{s['avg_latency_seconds']}s",
            str(s["avg_tokens"]),
        )

    console.print(table)
    console.print(f"[green]Wrote benchmark results to {cfg.reports_dir / 'benchmark_raw.json'}[/green]")


@app.command()
def report(
    seed: int = typer.Option(42, "--seed", "-s", help="RNG seed for reports."),
) -> None:
    """Aggregate pipeline metrics and generate JSON, Markdown, and HTML reports."""
    cfg = get_config(seed=seed)
    console.print(Panel.fit("[bold cyan]Generating Benchmark Reports[/bold cyan]"))

    candidates: List[TaskCandidate] = []
    if cfg.candidates_dir.exists():
        for tdir in sorted(cfg.candidates_dir.iterdir()):
            if tdir.is_dir() and ((tdir / "task.toml").exists() or (tdir / "task.json").exists()):
                candidates.append(load_task_candidate_from_harbor_dir(tdir))

    validations: List[TaskValidationRecord] = []
    if cfg.candidates_dir.exists():
        for tdir in sorted(cfg.candidates_dir.iterdir()):
            if tdir.is_dir() and (tdir / "validation_record.json").exists():
                validations.append(TaskValidationRecord.model_validate(json.loads((tdir / "validation_record.json").read_text(encoding="utf-8"))))
    if not validations and cfg.verified_dir.exists():
        for tdir in sorted(cfg.verified_dir.iterdir()):
            if tdir.is_dir() and (tdir / "validation_record.json").exists():
                validations.append(TaskValidationRecord.model_validate(json.loads((tdir / "validation_record.json").read_text(encoding="utf-8"))))

    benchmarks: List[BenchmarkRecord] = []
    raw_bench_file = cfg.reports_dir / "benchmark_raw.json"
    if raw_bench_file.exists():
        bench_data = json.loads(raw_bench_file.read_text(encoding="utf-8"))
        benchmarks = [BenchmarkRecord.model_validate(item) for item in bench_data]

    analyzer = ClickASTAnalyzer(cfg.target_repo)
    ast_summary = analyzer.summary()

    reporter = BenchmarkReporter(cfg)
    j_p, m_p, h_p = reporter.generate_reports(candidates, validations, benchmarks, ast_summary)

    console.print(f"[green]JSON metrics:    {j_p}[/green]")
    console.print(f"[green]Markdown report: {m_p}[/green]")
    console.print(f"[green]HTML report:     {h_p}[/green]")


def _preflight_container_tools() -> None:
    """Verify Docker daemon and Harbor CLI are reachable before pipeline execution."""
    import shutil
    import subprocess
    docker_bin = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"
    d_res = subprocess.run([docker_bin, "info"], capture_output=True, text=True, timeout=15)
    if d_res.returncode != 0:
        console.print(f"[bold red]Docker preflight failed:[/bold red] {d_res.stderr.strip()}")
        raise typer.Exit(code=1)
    harbor_bin = shutil.which("harbor") or str(Path(sys.executable).parent / "harbor")
    h_res = subprocess.run([harbor_bin, "--version"], capture_output=True, text=True, timeout=15)
    if h_res.returncode != 0:
        console.print(f"[bold red]Harbor preflight failed:[/bold red] {h_res.stderr.strip()}")
        raise typer.Exit(code=1)


@app.command()
def pipeline(
    count: int = typer.Option(19, "--count", "-n", help="Number of tasks to synthesize across archetypes."),
    seed: int = typer.Option(42, "--seed", "-s", help="Seed for deterministic pipeline execution."),
    repo: Optional[str] = typer.Option(None, "--repo", help="Git URL or local path of target pure-Python repo."),
    commit: Optional[str] = typer.Option(None, "--commit", help="Pinned git commit SHA."),
    models: Optional[List[str]] = typer.Option(
        None,
        "--model",
        "-m",
        help="LLM model names to evaluate.",
    ),
) -> None:
    """Run init -> generate -> validate -> benchmark -> report."""
    if count < 1:
        console.print("[red]Task count must be at least 1.[/red]")
        raise typer.Exit(code=1)

    _preflight_container_tools()

    console.print(Panel.fit(
        "[bold cyan]click-bench-gen Pipeline[/bold cyan]\n"
        f"Tasks: {count} | Seed: {seed}"
    ))

    init(target_repo=None, repo=repo, commit=commit, seed=seed)

    generate(count=count, seed=seed, repo=repo, commit=commit)

    validate(seed=seed)

    benchmark(models=models, seed=seed)

    report(seed=seed)

    console.print(Panel.fit("[bold green]Pipeline Completed[/bold green]"))


@app.command("hash-password")
def hash_admin_password(
    password: str = typer.Option(
        ...,
        "--password",
        prompt=True,
        confirmation_prompt=True,
        hide_input=True,
        help="Password to hash with salted scrypt for CLICK_BENCH_ADMIN_PASSWORD_HASH.",
    ),
) -> None:
    """Generate a salted scrypt password hash for CLICK_BENCH_ADMIN_PASSWORD_HASH."""
    try:
        hashed = hash_password(password)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1)
    console.print(f"CLICK_BENCH_ADMIN_PASSWORD_HASH={hashed}")


@app.command()
def serve(
    host: str = typer.Option(os.environ.get("HOST", "127.0.0.1"), "--host", "-h", help="Host interface to bind server."),
    port: int = typer.Option(int(os.environ.get("PORT", "8000")), "--port", "-p", help="Port to listen on."),
    reload: bool = typer.Option(False, "--reload", help="Enable uvicorn hot reloading (dev only)."),
    seed: int = typer.Option(42, "--seed", "-s", help="Default pipeline seed."),
) -> None:
    """Start the FastAPI web server."""
    if not (1 <= port <= 65535):
        console.print(f"[red]Port must be between 1 and 65535. Got: {port}[/red]")
        raise typer.Exit(code=1)

    is_production = os.environ.get("CLICK_BENCH_ENV", "development").strip().lower() == "production"
    if reload:
        if is_production:
            console.print("[red]Refusing to enable --reload when CLICK_BENCH_ENV=production; forcing reload=False.[/red]")
            reload = False
        else:
            console.print("[yellow]Warning: --reload is for development only. Do not use in production.[/yellow]")

    import uvicorn
    from click_bench.server import create_app

    cfg = get_config(seed=seed)
    fastapi_app = create_app(cfg)
    security = fastapi_app.state.security

    if is_production and not security.auth_configured:
        console.print("[yellow]Warning: Production mode active without CLICK_BENCH_API_KEY or CLICK_BENCH_ADMIN_PASSWORD_HASH; admin routes are locked.[/yellow]")
    elif not is_production and security.local_dev_token:
        console.print(f"[dim]Local Admin Token (dev only): {security.local_dev_token}[/dim]")

    console.print(Panel.fit(
        f"[bold cyan]click-bench-gen Web Server[/bold cyan]\n"
        f"URL:    [bold green]http://{host}:{port}[/bold green]\n"
        f"Target: [white]{cfg.target_repo}[/white] ({cfg.pinned_commit[:8]})"
    ))

    uvicorn.run(fastapi_app, host=host, port=port, reload=reload, server_header=False)


@app.command("smoke-test-provider")
def smoke_test_provider(
    model: str = typer.Option(
        "gemini:gemini-3.5-flash-lite",
        "--model",
        "-m",
        help="Provider-prefixed model ID to smoke test using env API credentials.",
    ),
    task_id: str = typer.Option(
        "task_001",
        "--task",
        help="Verified task ID used for the optional live single-call smoke test.",
    ),
    seed: int = typer.Option(42, "--seed", "-s", help="Deterministic seed for prompt/eval."),
) -> None:
    """Optional live single-task provider smoke test (reads API key strictly from environment variables)."""
    from click_bench.benchmark import BenchmarkRunner
    from click_bench.config import load_task_candidate_from_harbor_dir

    key_var = "GEMINI_API_KEY"
    if model.startswith("openai:"):
        key_var = "OPENAI_API_KEY"
    elif model.startswith("anthropic:"):
        key_var = "ANTHROPIC_API_KEY"
    if not os.environ.get(key_var, "").strip():
        console.print(f"[red]{key_var} is not set in environment; skipping live provider call.[/red]")
        console.print("[dim]Workbench and build_static.py work offline from cached data without API keys.[/dim]")
        raise typer.Exit(code=1)

    cfg = get_config(seed=seed)
    tdir = cfg.verified_dir / task_id
    if not tdir.exists():
        console.print(f"[red]Verified task not found: {tdir}[/red]")
        raise typer.Exit(code=1)

    cand = load_task_candidate_from_harbor_dir(tdir)
    runner = BenchmarkRunner(cfg)
    rec = runner.evaluate_model_on_task(model, cand, seed=seed, save_artifacts=False)
    console.print(
        f"model={rec.model_name} task={rec.task_id} pass@1={rec.pass_at_1} "
        f"api_error={rec.api_error} category={rec.failure_category} "
        f"status_code={rec.error_status_code} retries={rec.api_retry_count} "
        f"latency={rec.execution_time_seconds:.2f}s tokens={rec.tokens_used}"
    )
    if rec.error_message:
        console.print(f"[yellow]diagnostic:[/yellow] {rec.error_message}")


if __name__ == "__main__":
    app()
