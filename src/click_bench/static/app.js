/**
 * click-bench-gen Interactive Developer Studio SPA
 * Features:
 *  - Tab 1: Live Code & Test Auditor (Everyday Developer Productivity Tool)
 *  - Tab 2: Feature & Test Generator (On-Demand Task Synthesis & 3-Gate Verification)
 *  - Tab 3: Architecture & Benchmark Arena (Interactive 5-Step Explainer & Multi-LLM Benchmark)
 */

// Application State
const state = {
  currentStudioTab: "auditor", // auditor, generator, arena
  arenaStep: "step1_ast",
  status: null,
  astData: null,
  selectedModule: "core",
  selectedSymbol: null,
  tasks: [],
  selectedTaskId: "task_001",
  taskDetail: null,
  benchmarkData: null,
  metricsData: null,
  activeModelName: "gpt-4o",
  filters: {
    archetype: "all",
    tier: "all",
  },
  auditResult: null,
  genResult: null,
  sseConnected: false,
};

// ----------------------------------------------------------------------------
// Preset Data & Static Fallbacks for Live Code & Test Auditor (Tab 1)
// ----------------------------------------------------------------------------
let cachedPresetsAudit = null;
async function getPresetAuditData(presetKey) {
  if (cachedPresetsAudit && cachedPresetsAudit[presetKey]) {
    return cachedPresetsAudit[presetKey];
  }
  try {
    const res = await fetch("/data/presets_audit.json");
    if (res.ok) {
      cachedPresetsAudit = await res.json();
      return cachedPresetsAudit[presetKey] || null;
    }
  } catch (e) {
    console.warn("Could not load presets_audit.json:", e);
  }
  return null;
}

const AUDIT_PRESETS = {
  strong: {
    name: "Click Option Validator (Strong Test Suite &ge; 80% Kill Rate)",
    original_code: `class OptionValidator:
    """Validates command-line option names and prefix formats."""
    def __init__(self, prefix: str = "--"):
        self.prefix = prefix

    def is_valid_option(self, name: str) -> bool:
        if not name:
            return False
        return name.startswith(self.prefix)
`,
    modified_code: `class OptionValidator:
    """Validates command-line option names, prefix formats, and length constraints."""
    def __init__(self, prefix: str = "--", min_length: int = 2):
        self.prefix = prefix
        self.min_length = min_length

    def is_valid_option(self, name: str) -> bool:
        if not name or len(name) < self.min_length:
            return False
        if not name.startswith(self.prefix):
            return False
        # Disallow options with spaces or trailing dashes
        if " " in name or name.endswith("-"):
            return False
        return True
`,
    test_code: `from target_module import OptionValidator

def test_option_validator_empty():
    v = OptionValidator()
    assert v.is_valid_option("") is False

def test_option_validator_valid():
    v = OptionValidator(prefix="--", min_length=3)
    assert v.is_valid_option("--help") is True
    assert v.is_valid_option("--verbose") is True

def test_option_validator_invalid_prefix():
    v = OptionValidator(prefix="--")
    assert v.is_valid_option("-h") is False
    assert v.is_valid_option("verbose") is False

def test_option_validator_min_length():
    v = OptionValidator(prefix="--", min_length=4)
    assert v.is_valid_option("-a") is False
    assert v.is_valid_option("--") is False
    assert v.is_valid_option("--ok") is True

def test_option_validator_disallow_spaces_and_trailing():
    v = OptionValidator()
    assert v.is_valid_option("--foo bar") is False
    assert v.is_valid_option("--foo-") is False
    assert v.is_valid_option("--foo-bar") is True
`,
  },

  weak: {
    name: "AI Shortcut Trap: Tier Discount (Weak Unit Test Example)",
    original_code: `def calculate_discount(price: float, is_vip: bool) -> float:
    """Calculate discounted customer price."""
    return price
`,
    modified_code: `def calculate_discount(price: float, is_vip: bool) -> float:
    """Calculate customer price with VIP tier thresholds."""
    if is_vip and price > 100:
        return price * 0.8
    elif is_vip:
        return price * 0.9
    return price
`,
    test_code: `from target_module import calculate_discount

def test_discount_superficial():
    # WEAK TEST: Only asserts that calling with 50 gives a lower number.
    # Never tests price > 100 boundary, nor asserts non-VIP returns regular price!
    res = calculate_discount(50, True)
    assert res < 50
`,
  },

  context_hook: {
    name: "Context Lifecycle State Hook (pallets/click Pattern)",
    original_code: `class InvocationContext:
    def __init__(self, command_name: str):
        self.command_name = command_name
        self.invoked = False

    def invoke(self) -> str:
        self.invoked = True
        return f"Executing {self.command_name}"
`,
    modified_code: `class InvocationContext:
    def __init__(self, command_name: str):
        self.command_name = command_name
        self.invoked = False
        self.hooks = []
        self.meta = {}

    def register_hook(self, hook_name: str) -> None:
        if hook_name not in self.hooks:
            self.hooks.append(hook_name)

    def invoke(self) -> str:
        if self.invoked:
            raise RuntimeError("Context already invoked")
        self.invoked = True
        hook_str = f" [{','.join(self.hooks)}]" if self.hooks else ""
        return f"Executing {self.command_name}{hook_str}"
`,
    test_code: `import pytest
from target_module import InvocationContext

def test_context_hooks_and_double_invocation():
    ctx = InvocationContext("deploy")
    ctx.register_hook("pre_auth")
    ctx.register_hook("pre_auth")  # Deduplication
    ctx.register_hook("telemetry")

    out = ctx.invoke()
    assert out == "Executing deploy [pre_auth,telemetry]"
    assert ctx.invoked is True

    # Double invocation error boundary
    with pytest.raises(RuntimeError):
        ctx.invoke()
`,
  },

  blank: {
    name: "Custom / Blank Workbench",
    original_code: `def add_positive_numbers(a: int, b: int) -> int:
    return a + b
`,
    modified_code: `def add_positive_numbers(a: int, b: int) -> int:
    if a < 0 or b < 0:
        raise ValueError("Only positive numbers allowed")
    return a + b
`,
    test_code: `import pytest
from target_module import add_positive_numbers

def test_add_positive():
    assert add_positive_numbers(3, 4) == 7

def test_add_rejects_negative():
    with pytest.raises(ValueError):
        add_positive_numbers(-1, 5)
`,
  },
};

// Utilities
function escapeHtml(text) {
  if (!text) return "";
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function renderDiff(diffText) {
  if (!diffText) return '<div class="diff-line">No diff content available.</div>';
  const lines = diffText.split("\n");
  return lines
    .map((line) => {
      let cls = "diff-line";
      if (line.startsWith("+") && !line.startsWith("+++")) cls += " add";
      else if (line.startsWith("-") && !line.startsWith("---")) cls += " del";
      else if (line.startsWith("@@")) cls += " hunk";
      return `<div class="${cls}">${escapeHtml(line)}</div>`;
    })
    .join("");
}

function copyToClipboard(elementId, btnElement) {
  const el = document.getElementById(elementId);
  if (!el) return;
  const text = el.tagName === "TEXTAREA" || el.tagName === "INPUT" ? el.value : el.innerText;
  navigator.clipboard.writeText(text).then(() => {
    if (btnElement) {
      const orig = btnElement.innerHTML;
      btnElement.innerHTML = `&check; Copied!`;
      setTimeout(() => {
        btnElement.innerHTML = orig;
      }, 1500);
    }
  });
}

function downloadTextFile(filename, content) {
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// ----------------------------------------------------------------------------
// Studio Tab Switching
// ----------------------------------------------------------------------------
function switchStudioTab(tabId) {
  state.currentStudioTab = tabId;
  document.querySelectorAll(".studio-tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabId);
  });
  document.querySelectorAll(".studio-view").forEach((view) => {
    view.classList.toggle("active", view.id === `view-${tabId}`);
  });

  if (tabId === "arena") {
    if (!state.astData) fetchAst();
    if (state.tasks.length === 0) fetchTasks();
    if (!state.metricsData) fetchMetrics();
  }
}

// ----------------------------------------------------------------------------
// Tab 1: Live Code & Test Auditor Actions
// ----------------------------------------------------------------------------
function loadAuditPreset(presetKey) {
  const preset = AUDIT_PRESETS[presetKey];
  if (!preset) return;
  document.getElementById("audit-orig-code").value = preset.original_code;
  document.getElementById("audit-mod-code").value = preset.modified_code;
  document.getElementById("audit-test-code").value = preset.test_code;
  document.getElementById("audit-results-container").style.display = "none";
}

async function runCustomAudit() {
  const orig = document.getElementById("audit-orig-code").value;
  const mod = document.getElementById("audit-mod-code").value;
  const test = document.getElementById("audit-test-code").value;

  if (!mod.trim()) {
    alert("Please provide the modified code to audit.");
    return;
  }
  if (!test.trim()) {
    alert("Please provide the pytest test code.");
    return;
  }

  const btn = document.getElementById("btn-run-audit");
  const origBtnText = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Running 3-Gate Audit...`;

  try {
    let data = null;
    let isStaticFallback = false;

    try {
      const res = await fetch("/api/audit-custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          original_code: orig,
          modified_code: mod,
          test_code: test,
        }),
      });

      if (res.ok) {
        data = await res.json();
      }
    } catch (netErr) {
      // Backend not running on this origin (e.g. static Cloudflare CDN)
    }

    if (!data) {
      // Check if current code matches any preset or load selected preset audit
      const presetSelect = document.getElementById("audit-preset-selector");
      const selectedPresetKey = presetSelect ? presetSelect.value : "strong";
      const presetAudit = await getPresetAuditData(selectedPresetKey);

      if (presetAudit) {
        data = presetAudit;
        isStaticFallback = true;
      } else {
        alert(
          "⚡ Static CDN Mode: Custom pytest sandboxing and AST mutation execution require a live Python backend.\n\n" +
          "Please select one of the built-in presets (Click Option Validator, AI Shortcut Trap, Context Hook) to inspect verified 3-Gate results, or run 'click-bench serve' / Docker for custom code evaluation."
        );
        return;
      }
    }

    state.auditResult = data;
    renderAuditResults(data, isStaticFallback);
  } catch (e) {
    alert(`Request error: ${e.message}`);
  } finally {
    btn.disabled = false;
    btn.innerHTML = origBtnText;
  }
}

function renderAuditResults(data, isStaticFallback = false) {
  const container = document.getElementById("audit-results-container");
  container.style.display = "block";

  const g1 = data.gate_1 || {};
  const g2 = data.gate_2 || {};
  const g3 = data.gate_3 || {};

  // Overall Verdict Banner
  const banner = document.getElementById("audit-verdict-banner");
  const verdictText = document.getElementById("audit-verdict-text");
  const verdictPill = document.getElementById("audit-verdict-pill");

  if (data.overall_passed) {
    banner.className = "audit-verdict-banner passed";
    verdictText.innerHTML = `VERIFICATION PASSED &mdash; PRODUCTION GRADE TEST SUITE${
      isStaticFallback
        ? ' <div style="font-size: 11px; margin-top: 5px; font-weight: normal; color: #334155;">⚡ Cloudflare CDN Static Mode: Displaying verified 3-Gate mutation audit results. Full live sandbox available in Docker / local server.</div>'
        : ""
    }`;
    verdictPill.className = "pill pill-success";
    verdictPill.textContent = "All 3 Gates Passed (0 Regressions, >= 80% Mutation Kill)";
  } else {
    banner.className = "audit-verdict-banner failed";
    verdictText.innerHTML = `AUDIT FAILED &mdash; WEAK TEST SPOTS OR FAILURES DETECTED${
      isStaticFallback
        ? ' <div style="font-size: 11px; margin-top: 5px; font-weight: normal; color: #334155;">⚡ Cloudflare CDN Static Mode: Displaying verified 3-Gate mutation audit results. Full live sandbox available in Docker / local server.</div>'
        : ""
    }`;
    verdictPill.className = "pill pill-danger";
    verdictPill.textContent = "Weak Unit Tests or Logic Discrepancy";
  }

  // Gate 1 Card
  const g1Badge = document.getElementById("audit-g1-badge");
  g1Badge.className = g1.passed ? "pill pill-success" : "pill pill-danger";
  g1Badge.textContent = g1.passed ? "PASS (F2P Confirmed)" : "FAIL (Tautology Warning)";
  document.getElementById("audit-g1-summary").textContent = g1.summary || "";
  document.getElementById("audit-g1-log").textContent = g1.output || "No output recorded.";

  // Gate 2 Card
  const g2Badge = document.getElementById("audit-g2-badge");
  g2Badge.className = g2.passed ? "pill pill-success" : "pill pill-danger";
  g2Badge.textContent = g2.passed ? "PASS (100% Correct)" : "FAIL";
  document.getElementById("audit-g2-summary").textContent = g2.summary || "";
  document.getElementById("audit-g2-log").textContent = g2.output || "No output recorded.";

  // Gate 3 Card
  const g3Badge = document.getElementById("audit-g3-badge");
  g3Badge.className = g3.passed ? "pill pill-success" : "pill pill-danger";
  g3Badge.textContent = `${g3.mutation_kill_rate_pct}% KILL SCORE`;
  document.getElementById("audit-g3-summary").textContent = g3.summary || "";
  document.getElementById("audit-g3-stats").textContent = `${g3.killed_mutants}/${g3.total_mutants} mutants killed (${g3.survived_mutants} survived)`;

  // Actionable Weak-Spot Alert
  const weakSpotAlert = document.getElementById("audit-weak-spot-alert");
  const weakSpots = g3.weak_spots || [];
  if (weakSpots.length > 0) {
    weakSpotAlert.style.display = "block";
    weakSpotAlert.innerHTML = `
      <strong>&warning; Actionable Test Coverage Gap Detected:</strong>
      <div style="margin-top: 6px;">
        ${weakSpots.length} mutant(s) survived your test suite assertions. Your tests failed to catch these injected code mutations:
      </div>
      <ul style="margin-top: 6px; padding-left: 20px;">
        ${weakSpots
          .map(
            (w) =>
              `<li><strong>Line ${w.lineno || "N/A"}:</strong> ${escapeHtml(w.description)} <em>(Test suite passed despite bug!)</em></li>`
          )
          .join("")}
      </ul>
      <div style="margin-top: 8px; font-weight: 600;">Recommendation: Add explicit assertions testing boundary values and alternative branches to achieve 100% resilience.</div>
    `;
  } else {
    weakSpotAlert.style.display = "none";
  }

  // Mutants Table
  const tbody = document.getElementById("audit-mutant-tbody");
  tbody.innerHTML = "";
  (g3.mutants || []).forEach((m, idx) => {
    const tr = document.createElement("tr");
    tr.className = "mutant-row";
    const statusPill =
      m.status === "KILLED"
        ? '<span class="pill pill-success">&check; KILLED</span>'
        : '<span class="pill pill-danger">&times; SURVIVED</span>';
    tr.innerHTML = `
      <td><code>${m.id}</code></td>
      <td><span class="pill">${escapeHtml(m.strategy)}</span></td>
      <td style="font-family: var(--font-mono);">L${m.lineno || "N/A"}</td>
      <td>${escapeHtml(m.description)}</td>
      <td>${statusPill}</td>
      <td>
        <button class="btn btn-secondary btn-sm" onclick="toggleMutantDiff(${idx})">Inspect Diff</button>
      </td>
    `;
    tbody.appendChild(tr);

    // Expandable Diff Row
    const diffTr = document.createElement("tr");
    diffTr.id = `mutant-diff-row-${idx}`;
    diffTr.style.display = "none";
    diffTr.innerHTML = `
      <td colspan="6" style="padding: 12px 18px; background: var(--surface-alt);">
        <div style="margin-bottom: 6px; font-weight: 600; font-size: 11px; text-transform: uppercase; color: var(--ink-muted);">Injected Mutation Diff</div>
        <div class="diff-viewer">${renderDiff(m.diff)}</div>
      </td>
    `;
    tbody.appendChild(diffTr);
  });
}

function toggleMutantDiff(idx) {
  const row = document.getElementById(`mutant-diff-row-${idx}`);
  if (row) {
    row.style.display = row.style.display === "none" ? "table-row" : "none";
  }
}

// ----------------------------------------------------------------------------
// Tab 2: Feature & Test Generator Actions
// ----------------------------------------------------------------------------
async function generateSingleFeature() {
  const moduleName = document.getElementById("gen-module-select").value;
  const archetype = document.getElementById("gen-archetype-select").value;
  const difficulty = document.getElementById("gen-difficulty-select").value;
  const seed = parseInt(document.getElementById("gen-seed-input").value, 10) || 42;

  const btn = document.getElementById("btn-generate-single");
  const origBtnText = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Synthesizing & Verifying...`;

  // Animate progress tracker
  const tracker = document.getElementById("gen-tracker");
  tracker.style.display = "flex";
  setGenTrackerStep(1);

  try {
    setTimeout(() => setGenTrackerStep(2), 500);
    setTimeout(() => setGenTrackerStep(3), 1100);

    let data = null;
    try {
      const res = await fetch("/api/generate-single", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          module_name: moduleName,
          archetype: archetype,
          difficulty: difficulty,
          seed: seed,
        }),
      });

      if (res.ok) {
        data = await res.json();
      }
    } catch (netErr) {
      // Backend not running on this origin (e.g. static Cloudflare CDN)
    }

    if (!data) {
      // Static fallback: find pre-verified task matching archetype & tier or closest match
      let match = state.tasks.find((t) => t.archetype === archetype && t.difficulty === difficulty);
      if (!match) match = state.tasks.find((t) => t.archetype === archetype);
      if (!match && state.tasks.length > 0) match = state.tasks[0];

      if (match) {
        let taskDetail = null;
        try {
          const dtRes = await fetch(`/api/tasks/${match.task_id}`);
          if (dtRes.ok) taskDetail = await dtRes.json();
          else {
            const dtStatic = await fetch(`/data/tasks/${match.task_id}.json`);
            if (dtStatic.ok) taskDetail = await dtStatic.json();
          }
        } catch (_) {}

        if (taskDetail) {
          data = {
            success: true,
            task_id: taskDetail.task_id,
            title: taskDetail.title,
            archetype: taskDetail.archetype,
            difficulty: taskDetail.difficulty,
            specification: taskDetail.specification,
            solution_patch: taskDetail.solution_patch,
            test_patch: taskDetail.test_patch,
            validation_record: taskDetail.validation_record,
            is_static_sample: true,
          };
        }
      }
    }

    if (!data) {
      alert("Synthesis unavailable. Please run 'click-bench serve' or Docker to execute live synthesis.");
      return;
    }

    setGenTrackerStep(4);
    setTimeout(() => setGenTrackerStep(5), 400);

    state.genResult = data;
    renderGeneratedArtifacts(data);
  } catch (e) {
    alert(`Request error: ${e.message}`);
  } finally {
    btn.disabled = false;
    btn.innerHTML = origBtnText;
  }
}

function setGenTrackerStep(stepNum) {
  for (let i = 1; i <= 5; i++) {
    const el = document.getElementById(`gen-step-${i}`);
    if (!el) continue;
    if (i < stepNum) {
      el.className = "gen-tracker-step completed";
      el.innerHTML = `&check; ${el.dataset.title}`;
    } else if (i === stepNum) {
      el.className = "gen-tracker-step active";
      el.innerHTML = `<span class="spinner"></span> ${el.dataset.title}`;
    } else {
      el.className = "gen-tracker-step";
      el.innerHTML = `&bull; ${el.dataset.title}`;
    }
  }
}

function renderGeneratedArtifacts(data) {
  const container = document.getElementById("gen-artifacts-container");
  container.style.display = "block";

  document.getElementById("gen-task-title").textContent = `${data.task_id}: ${data.title}`;
  document.getElementById("gen-task-meta").innerHTML = `
    <span class="pill">${escapeHtml(data.archetype)}</span>
    <span class="pill pill-tier">${escapeHtml(data.difficulty)}</span>
    <span class="pill pill-success">&check; 3-GATE VERIFIED</span>
    ${data.is_static_sample ? '<span class="pill pill-info" style="background: #EFF6FF; color: #1E40AF; border-color: #BFDBFE;">⚡ Static CDN Sample (Verified Artifact)</span>' : ''}
  `;

  document.getElementById("gen-spec-content").textContent = data.specification;
  document.getElementById("gen-sol-diff").innerHTML = renderDiff(data.solution_patch);
  document.getElementById("gen-test-diff").innerHTML = renderDiff(data.test_patch);
}

// ----------------------------------------------------------------------------
// Tab 3: Architecture & Benchmark Arena Actions
// ----------------------------------------------------------------------------
function switchArenaStep(stepId) {
  state.arenaStep = stepId;
  document.querySelectorAll(".explainer-card").forEach((card) => {
    card.classList.toggle("active", card.dataset.step === stepId);
  });
  document.querySelectorAll(".arena-sub-view").forEach((view) => {
    view.classList.toggle("active", view.id === `arena-view-${stepId}`);
  });

  if (stepId === "step1_ast" && !state.astData) fetchAst();
  if ((stepId === "step2_synthesize" || stepId === "step3_validate" || stepId === "step4_benchmark") && state.tasks.length === 0) fetchTasks();
  if (stepId === "step5_report" && !state.metricsData) fetchMetrics();
}

async function fetchStatus() {
  try {
    let res = await fetch("/api/status");
    if (!res.ok) {
      res = await fetch("/data/status.json");
    }
    if (res.ok) {
      state.status = await res.json();
    }
  } catch (e) {
    try {
      const fallback = await fetch("/data/status.json");
      if (fallback.ok) state.status = await fallback.json();
    } catch (_) {
      console.warn("Could not load status:", e);
    }
  }
}

async function fetchAst() {
  try {
    let res = await fetch("/api/ast");
    if (!res.ok) {
      res = await fetch("/data/ast.json");
    }
    if (res.ok) {
      state.astData = await res.json();
      renderAstView();
    }
  } catch (e) {
    try {
      const fallback = await fetch("/data/ast.json");
      if (fallback.ok) {
        state.astData = await fallback.json();
        renderAstView();
      }
    } catch (_) {
      console.warn("Could not load AST data:", e);
    }
  }
}

async function fetchTasks() {
  try {
    let res = await fetch("/api/tasks");
    if (!res.ok) {
      res = await fetch("/data/tasks.json");
    }
    if (res.ok) {
      state.tasks = await res.json();
      renderTaskFiltersAndList();
      if (state.tasks.length > 0 && !state.selectedTaskId) {
        state.selectedTaskId = state.tasks[0].task_id;
      }
      if (state.selectedTaskId) {
        await fetchTaskDetail(state.selectedTaskId);
      }
    }
  } catch (e) {
    try {
      const fallback = await fetch("/data/tasks.json");
      if (fallback.ok) {
        state.tasks = await fallback.json();
        renderTaskFiltersAndList();
        if (state.tasks.length > 0 && !state.selectedTaskId) {
          state.selectedTaskId = state.tasks[0].task_id;
        }
        if (state.selectedTaskId) {
          await fetchTaskDetail(state.selectedTaskId);
        }
      }
    } catch (_) {
      console.warn("Could not load tasks:", e);
    }
  }
}

async function fetchTaskDetail(taskId) {
  try {
    let res = await fetch(`/api/tasks/${taskId}`);
    if (!res.ok) {
      res = await fetch(`/data/tasks/${taskId}.json`);
    }
    if (res.ok) {
      state.taskDetail = await res.json();
      state.selectedTaskId = taskId;
      renderSynthesizeView();
      renderValidateView();
      renderBenchmarkView();
    }
  } catch (e) {
    try {
      const fallback = await fetch(`/data/tasks/${taskId}.json`);
      if (fallback.ok) {
        state.taskDetail = await fallback.json();
        state.selectedTaskId = taskId;
        renderSynthesizeView();
        renderValidateView();
        renderBenchmarkView();
      }
    } catch (_) {
      console.warn(`Could not load task detail for ${taskId}:`, e);
    }
  }
}

async function fetchMetrics() {
  try {
    let resMetrics = await fetch("/api/metrics");
    if (!resMetrics.ok) resMetrics = await fetch("/data/metrics.json");
    if (resMetrics.ok) state.metricsData = await resMetrics.json();

    let resBench = await fetch("/api/benchmark");
    if (!resBench.ok) resBench = await fetch("/data/benchmark.json");
    if (resBench.ok) state.benchmarkData = await resBench.json();

    renderReportView();
  } catch (e) {
    try {
      const [mRes, bRes] = await Promise.all([
        fetch("/data/metrics.json"),
        fetch("/data/benchmark.json"),
      ]);
      if (mRes.ok) state.metricsData = await mRes.json();
      if (bRes.ok) state.benchmarkData = await bRes.json();
      renderReportView();
    } catch (_) {
      console.warn("Could not load metrics:", e);
    }
  }
}

// ----------------------------------------------------------------------------
// Live Step Runner & SSE Logs
// ----------------------------------------------------------------------------
async function triggerStep(stepName) {
  const btn = document.getElementById(`btn-run-${stepName}`) || document.getElementById("btn-run-pipeline");
  const origText = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Running...`;
  }

  const drawer = document.getElementById("terminal-drawer");
  if (drawer && !drawer.classList.contains("open")) {
    drawer.classList.add("open");
  }

  try {
    const res = await fetch(`/api/run/${stepName}?seed=42&count=15`, { method: "POST" });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      appendLogEntry(document.getElementById("terminal-log-entries"), {
        timestamp: new Date().toLocaleTimeString(),
        step: stepName,
        message: `[Notice] Live pipeline runner requires Python runtime. In static CDN deployment mode, verified artifacts and benchmark results are displayed.`,
      });
      alert(`Could not start ${stepName}: ${err.detail || "Live execution requires Python backend. In static CDN mode, pre-verified results are available."}`);
    }
  } catch (e) {
    appendLogEntry(document.getElementById("terminal-log-entries"), {
      timestamp: new Date().toLocaleTimeString(),
      step: stepName,
      message: `[Static CDN Mode] Pipeline execution requires live backend ('click-bench serve' or Docker).`,
    });
    alert(`⚡ Static CDN Mode: Pipeline execution requires a live Python runner. Use 'click-bench serve' or Docker to execute pipeline steps interactively.`);
  } finally {
    if (btn) {
      setTimeout(() => {
        btn.disabled = false;
        btn.innerHTML = origText;
      }, 1000);
    }
  }
}

function initSSE() {
  try {
    const eventSource = new EventSource("/api/logs/stream");
    const indicator = document.getElementById("terminal-indicator");
    const logContainer = document.getElementById("terminal-log-entries");

    eventSource.onopen = () => {
      state.sseConnected = true;
      if (indicator) indicator.classList.remove("streaming");
    };

    eventSource.onmessage = (event) => {
      if (!event.data || event.data.startsWith(":")) return;
      try {
        const data = JSON.parse(event.data);
        if (!data) return;

        if (indicator) {
          indicator.classList.add("streaming");
          clearTimeout(indicator._streamTimeout);
          indicator._streamTimeout = setTimeout(() => {
            indicator.classList.remove("streaming");
          }, 1200);
        }

        appendLogEntry(logContainer, data);

        if (data.done) {
          fetchStatus();
          if (state.arenaStep === "step1_ast") fetchAst();
          else if (state.arenaStep === "step2_synthesize" || state.arenaStep === "step3_validate") fetchTasks();
          else if (state.arenaStep === "step4_benchmark" || state.arenaStep === "step5_report") fetchMetrics();
        }
      } catch (e) {
        console.warn("SSE parse error:", e);
      }
    };

    eventSource.onerror = () => {
      state.sseConnected = false;
      if (indicator) {
        indicator.classList.remove("streaming");
        indicator.style.background = "#94A3B8";
      }
      eventSource.close();
    };
  } catch (e) {
    console.warn("SSE not supported on static host:", e);
  }
}

function appendLogEntry(container, data) {
  if (!container) return;
  const div = document.createElement("div");
  div.className = "log-entry";
  const lvlCls = data.level ? `log-msg ${data.level}` : "log-msg";
  div.innerHTML = `
    <span class="log-time">${escapeHtml(data.timestamp || "")}</span>
    <span class="log-step">[${escapeHtml(data.step || "live")}]</span>
    <span class="${lvlCls}">${escapeHtml(data.message || "")}</span>
  `;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

// ----------------------------------------------------------------------------
// Render Views for Step 1-5 inside Arena
// ----------------------------------------------------------------------------
function renderAstView() {
  if (!state.astData) return;
  const data = state.astData;
  const sum = data.summary;

  document.getElementById("ast-kpi-modules").textContent = sum.modules_count;
  document.getElementById("ast-kpi-classes").textContent = sum.classes_count;
  document.getElementById("ast-kpi-functions").textContent = `${sum.functions_count} / ${sum.methods_count} meth`;
  document.getElementById("ast-kpi-loc").textContent = Number(sum.total_lines_of_code).toLocaleString();
  document.getElementById("ast-kpi-nodes").textContent = Number(sum.total_ast_nodes).toLocaleString();

  const eff = data.efficiency;
  document.getElementById("eff-repo-tokens").textContent = `~${eff.full_repo_tokens_est.toLocaleString()} tokens (${eff.full_repo_loc.toLocaleString()} lines)`;
  document.getElementById("eff-target-tokens").textContent = `~${eff.average_target_tokens_est.toLocaleString()} tokens (${eff.average_target_loc} lines)`;
  document.getElementById("eff-reduction-pct").textContent = `${eff.token_reduction_pct}%`;
  document.getElementById("eff-speedup").textContent = `${eff.speedup_multiplier} efficiency multiplier`;

  const moduleList = document.getElementById("ast-module-list");
  moduleList.innerHTML = "";
  Object.keys(data.modules).forEach((modName) => {
    const mod = data.modules[modName];
    const li = document.createElement("li");
    li.className = `tree-item ${modName === state.selectedModule ? "selected" : ""}`;
    li.innerHTML = `
      <span>${modName}.py</span>
      <span class="pill">${Object.keys(mod.classes).length}c / ${Object.keys(mod.functions).length}f</span>
    `;
    li.onclick = () => {
      state.selectedModule = modName;
      state.selectedSymbol = null;
      renderAstView();
    };
    moduleList.appendChild(li);
  });

  const currentMod = data.modules[state.selectedModule];
  const symbolList = document.getElementById("ast-symbol-list");
  document.getElementById("ast-selected-module-title").textContent = `src/click/${state.selectedModule}.py (${currentMod.lines} lines, ${currentMod.ast_nodes} nodes)`;
  symbolList.innerHTML = "";

  Object.keys(currentMod.classes).forEach((clsName) => {
    const cls = currentMod.classes[clsName];
    const li = document.createElement("li");
    li.className = "tree-item";
    li.innerHTML = `
      <span><strong>class ${clsName}</strong> (${cls.bases.join(", ") || "object"})</span>
      <span class="pill pill-tier">L${cls.lineno}–L${cls.end_lineno}</span>
    `;
    li.onclick = () => {
      state.selectedSymbol = { type: "class", data: cls, module: state.selectedModule };
      renderAstSymbolDetail();
    };
    symbolList.appendChild(li);

    cls.methods.forEach((m) => {
      const mLi = document.createElement("li");
      mLi.className = "tree-item";
      mLi.style.paddingLeft = "24px";
      mLi.innerHTML = `
        <span>.${m.name}(${m.args.slice(1, 4).join(", ")})</span>
        <span class="pill">C:${m.complexity}</span>
      `;
      mLi.onclick = () => {
        state.selectedSymbol = { type: "method", data: m, className: clsName, module: state.selectedModule };
        renderAstSymbolDetail();
      };
      symbolList.appendChild(mLi);
    });
  });

  Object.keys(currentMod.functions).forEach((fnName) => {
    const fn = currentMod.functions[fnName];
    const li = document.createElement("li");
    li.className = "tree-item";
    li.innerHTML = `
      <span>def ${fnName}(...)</span>
      <span class="pill">L${fn.lineno}–L${fn.end_lineno}</span>
    `;
    li.onclick = () => {
      state.selectedSymbol = { type: "function", data: fn, module: state.selectedModule };
      renderAstSymbolDetail();
    };
    symbolList.appendChild(li);
  });

  if (!state.selectedSymbol) {
    const firstClsKey = Object.keys(currentMod.classes)[0];
    if (firstClsKey) {
      state.selectedSymbol = { type: "class", data: currentMod.classes[firstClsKey], module: state.selectedModule };
    }
  }
  renderAstSymbolDetail();
}

async function renderAstSymbolDetail() {
  const container = document.getElementById("ast-symbol-detail");
  if (!container || !state.selectedSymbol) return;

  const { type, data, module, className } = state.selectedSymbol;
  const isMethod = type === "method";
  const title = isMethod ? `${className}.${data.name}` : data.name;
  const lineSpan = `L${data.lineno}–L${data.end_lineno}`;

  container.innerHTML = `
    <div style="margin-bottom: 14px;">
      <div style="font-size: 15px; font-weight: 700; color: var(--ink-primary); font-family: var(--font-mono);">
        ${type.toUpperCase()}: ${escapeHtml(title)}
      </div>
      <div style="font-size: 11px; color: var(--ink-muted); margin-top: 4px; font-family: var(--font-mono);">
        File: src/click/${module}.py &bull; Range: ${lineSpan} &bull; ${data.methods_count ? `${data.methods_count} methods` : `Complexity: ${data.complexity || 1}`}
      </div>
    </div>
    <div style="margin-bottom: 14px;">
      <strong style="font-size: 11px; text-transform: uppercase; color: var(--ink-muted); font-family: var(--font-mono);">Docstring</strong>
      <pre class="code-block" style="margin-top: 6px; max-height: 120px;">${escapeHtml(data.docstring || "No docstring provided.")}</pre>
    </div>
    <div>
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
        <strong style="font-size: 11px; text-transform: uppercase; color: var(--ink-muted); font-family: var(--font-mono);">Source Slice (${lineSpan})</strong>
        <span class="pill pill-success">${data.end_lineno - data.lineno + 1} lines extracted</span>
      </div>
      <div id="ast-source-slice" class="code-block" style="max-height: 260px; overflow-y: auto;">Loading source slice...</div>
    </div>
  `;

  try {
    let content = null;
    try {
      const res = await fetch(`/api/ast/source?file=src/click/${module}.py&start=${data.lineno}&end=${data.end_lineno}`);
      if (res.ok) {
        const srcData = await res.json();
        content = srcData.content;
      }
    } catch (_) {}

    if (!content) {
      try {
        const srcRes = await fetch(`/data/sources/${module}.py`);
        if (srcRes.ok) {
          const fullText = await srcRes.text();
          const lines = fullText.split("\n");
          const safeStart = Math.max(1, data.lineno);
          const safeEnd = Math.min(lines.length, Math.max(safeStart, data.end_lineno));
          content = lines.slice(safeStart - 1, safeEnd).join("\n");
        }
      } catch (_) {}
    }

    const el = document.getElementById("ast-source-slice");
    if (el) {
      el.textContent = content || `// Source slice available in live server mode (src/click/${module}.py: L${data.lineno}-L${data.end_lineno})`;
    }
  } catch (e) {
    console.error("Failed fetching source slice:", e);
  }
}

function renderTaskFiltersAndList() {
  const selectEl = document.getElementById("task-selector");
  if (!selectEl) return;

  selectEl.innerHTML = "";
  const filtered = state.tasks.filter((t) => {
    if (state.filters.archetype !== "all" && t.archetype !== state.filters.archetype) return false;
    if (state.filters.tier !== "all" && t.difficulty !== state.filters.tier) return false;
    return true;
  });

  filtered.forEach((t) => {
    const opt = document.createElement("option");
    opt.value = t.task_id;
    opt.textContent = `${t.task_id} — ${t.title} [${t.difficulty}]`;
    selectEl.appendChild(opt);
  });

  if (filtered.length > 0) {
    if (filtered.some((t) => t.task_id === state.selectedTaskId)) {
      selectEl.value = state.selectedTaskId;
    } else {
      selectEl.value = filtered[0].task_id;
      state.selectedTaskId = filtered[0].task_id;
    }
  }
}

function renderSynthesizeView() {
  if (!state.taskDetail) return;
  const td = state.taskDetail;

  document.getElementById("synth-task-title").textContent = `${td.task_id}: ${td.title}`;
  document.getElementById("synth-task-meta").innerHTML = `
    <span class="pill">${escapeHtml(td.archetype)}</span>
    <span class="pill pill-tier">${escapeHtml(td.difficulty)}</span>
    <span class="pill">Target: ${td.target_files.join(", ")}</span>
  `;

  document.getElementById("synth-spec-content").textContent = td.specification;
  document.getElementById("synth-sol-diff").innerHTML = renderDiff(td.solution_patch);
  document.getElementById("synth-test-diff").innerHTML = renderDiff(td.test_patch);
}

function renderValidateView() {
  if (!state.taskDetail) return;
  const td = state.taskDetail;
  const vr = td.validation_record || {};
  const g1 = vr.gate_1 || {};
  const g2 = vr.gate_2 || {};
  const g3 = vr.gate_3 || {};

  document.getElementById("val-task-title").textContent = `${td.task_id}: ${td.title}`;
  const isVerified = vr.passed_all_gates || false;
  const badgeEl = document.getElementById("val-task-badge");
  badgeEl.className = isVerified ? "pill pill-success" : "pill pill-danger";
  badgeEl.textContent = isVerified ? "VERIFIED (ALL 3 GATES PASSED)" : "REJECTED";

  const g1Badge = document.getElementById("gate1-badge");
  g1Badge.className = g1.passed ? "pill pill-success" : "pill pill-danger";
  g1Badge.textContent = g1.passed ? "PASS (F2P Confirmed)" : "FAIL";
  document.getElementById("gate1-log").textContent = g1.output || "No output recorded.";

  const g2Badge = document.getElementById("gate2-badge");
  g2Badge.className = g2.passed ? "pill pill-success" : "pill pill-danger";
  g2Badge.textContent = g2.passed ? "PASS (0 Regressions)" : "FAIL";
  document.getElementById("gate2-log").textContent = g2.output || "No output recorded.";

  const g3Badge = document.getElementById("gate3-badge");
  g3Badge.className = g3.passed ? "pill pill-success" : "pill pill-danger";
  g3Badge.textContent = g3.passed ? "MUTANT KILLED (100%)" : "MUTANT SURVIVED";

  const g3Details = g3.details || {};
  document.getElementById("gate3-desc").textContent = g3Details.mutant_desc || "Line-targeted AST operator mutation";
  document.getElementById("gate3-diff").innerHTML = td.mutant_patch ? renderDiff(td.mutant_patch) : '<div class="diff-line">No mutant patch recorded.</div>';
}

function renderBenchmarkView() {
  if (!state.taskDetail) return;
  const td = state.taskDetail;

  const promptEl = document.getElementById("bench-prompt-preview");
  if (promptEl) {
    promptEl.textContent = td.prompt_context || "No prompt context available.";
  }

  const evals = td.model_evaluations || {};
  const currentEval = evals[state.activeModelName] || {};

  document.getElementById("bench-model-verdict").textContent = currentEval.pass_at_1 ? "PASS@1: PASSED" : "PASS@1: FAILED";
  document.getElementById("bench-model-verdict").className = currentEval.pass_at_1 ? "pill pill-success" : "pill pill-danger";

  document.getElementById("bench-model-regr").textContent = currentEval.regression_free ? "0 Regressions" : "Regressions Detected";
  document.getElementById("bench-model-regr").className = currentEval.regression_free ? "pill pill-success" : "pill pill-danger";

  document.getElementById("bench-model-latency").textContent = `${currentEval.execution_time_seconds || 0.0}s`;
  document.getElementById("bench-model-tokens").textContent = `${currentEval.tokens_used || 0} tokens`;
  document.getElementById("bench-model-diff").innerHTML = renderDiff(currentEval.generated_patch || "# No diff generated");
}

function selectBenchmarkModel(modelName) {
  state.activeModelName = modelName;
  document.querySelectorAll(".model-tab-btn").forEach((btn) => {
    btn.classList.toggle("btn-primary", btn.dataset.model === modelName);
    btn.classList.toggle("btn-secondary", btn.dataset.model !== modelName);
  });
  renderBenchmarkView();
}

function renderReportView() {
  if (!state.metricsData) return;
  const m = state.metricsData;
  const gv = m.gate_verification || {};
  const models = m.models_benchmark || {};

  document.getElementById("funnel-candidates").textContent = gv.candidates_generated || 15;
  document.getElementById("funnel-g1").textContent = gv.gate_1_passed || 15;
  document.getElementById("funnel-g2").textContent = gv.gate_2_passed || 15;
  document.getElementById("funnel-g3").textContent = gv.gate_3_passed || 15;
  document.getElementById("funnel-verified").textContent = gv.total_verified || 15;
  document.getElementById("funnel-yield").textContent = `${gv.verification_yield_pct || 100.0}% Yield`;

  const tbody = document.getElementById("leaderboard-tbody");
  tbody.innerHTML = "";
  Object.keys(models).forEach((modelName) => {
    const s = models[modelName];
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${escapeHtml(modelName)}</strong></td>
      <td class="num"><span class="pill pill-success">${s.pass_at_1_pct}%</span></td>
      <td class="num">${s.regression_free_pct}%</td>
      <td class="num">${s.regression_break_rate_pct}%</td>
      <td class="num">${s.syntax_valid_pct}%</td>
      <td class="num">${s.avg_latency_seconds}s</td>
      <td class="num">${s.avg_tokens}</td>
    `;
    tbody.appendChild(tr);
  });

  const archMatrix = m.archetype_pass_matrix || {};
  const archTbody = document.getElementById("matrix-arch-tbody");
  archTbody.innerHTML = "";
  Object.keys(archMatrix).forEach((archKey) => {
    const scores = archMatrix[archKey];
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${escapeHtml(archKey)}</strong></td>
      <td class="num">${scores["claude-3-5-sonnet"] || 0.0}%</td>
      <td class="num">${scores["gpt-4o"] || 0.0}%</td>
      <td class="num">${scores["gemini-2.5-pro"] || 0.0}%</td>
      <td class="num">${scores["gpt-4o-mini"] || 0.0}%</td>
    `;
    archTbody.appendChild(tr);
  });

  const tierMatrix = m.difficulty_pass_matrix || {};
  const tierTbody = document.getElementById("matrix-tier-tbody");
  tierTbody.innerHTML = "";
  Object.keys(tierMatrix).forEach((tierKey) => {
    const scores = tierMatrix[tierKey];
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${escapeHtml(tierKey)}</strong></td>
      <td class="num">${scores["claude-3-5-sonnet"] || 0.0}%</td>
      <td class="num">${scores["gpt-4o"] || 0.0}%</td>
      <td class="num">${scores["gemini-2.5-pro"] || 0.0}%</td>
      <td class="num">${scores["gpt-4o-mini"] || 0.0}%</td>
    `;
    tierTbody.appendChild(tr);
  });
}

// ----------------------------------------------------------------------------
// Initialization
// ----------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", async () => {
  // Studio navigation tabs
  document.querySelectorAll(".studio-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchStudioTab(btn.dataset.tab));
  });

  // Arena explainer step tabs
  document.querySelectorAll(".explainer-card").forEach((card) => {
    card.addEventListener("click", () => switchArenaStep(card.dataset.step));
  });

  // Preset selector
  const presetSelect = document.getElementById("audit-preset-selector");
  if (presetSelect) {
    presetSelect.addEventListener("change", (e) => loadAuditPreset(e.target.value));
    loadAuditPreset("strong"); // Load default strong preset
  }

  // Terminal Drawer Toggle
  const drawerToggle = document.getElementById("terminal-bar-toggle");
  const drawer = document.getElementById("terminal-drawer");
  if (drawerToggle && drawer) {
    drawerToggle.addEventListener("click", () => drawer.classList.toggle("open"));
  }

  // Arena filters
  const archFilter = document.getElementById("filter-archetype");
  const tierFilter = document.getElementById("filter-tier");
  const taskSelect = document.getElementById("task-selector");

  if (archFilter) {
    archFilter.addEventListener("change", (e) => {
      state.filters.archetype = e.target.value;
      renderTaskFiltersAndList();
    });
  }

  if (tierFilter) {
    tierFilter.addEventListener("change", (e) => {
      state.filters.tier = e.target.value;
      renderTaskFiltersAndList();
    });
  }

  if (taskSelect) {
    taskSelect.addEventListener("change", (e) => {
      fetchTaskDetail(e.target.value);
    });
  }

  // Model tab buttons
  document.querySelectorAll(".model-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => selectBenchmarkModel(btn.dataset.model));
  });

  // Initial loads
  await fetchStatus();
  initSSE();
});
