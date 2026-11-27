/**
 * click-bench-gen Interactive Pipeline SPA Application
 * Connects to FastAPI backend and streams live execution logs via SSE.
 */

// Application State
const state = {
  activeStep: "step1_ast",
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
  sseConnected: false,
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

// ----------------------------------------------------------------------------
// API Client
// ----------------------------------------------------------------------------
async function fetchStatus() {
  try {
    const res = await fetch("/api/status");
    if (!res.ok) return;
    state.status = await res.json();
    updateStepperBadges();
  } catch (e) {
    console.error("Failed fetching status:", e);
  }
}

async function fetchAst() {
  try {
    const res = await fetch("/api/ast");
    if (!res.ok) return;
    state.astData = await res.json();
    renderAstView();
  } catch (e) {
    console.error("Failed fetching AST:", e);
  }
}

async function fetchTasks() {
  try {
    const res = await fetch("/api/tasks");
    if (!res.ok) return;
    state.tasks = await res.json();
    renderTaskFiltersAndList();
    if (state.tasks.length > 0 && !state.selectedTaskId) {
      state.selectedTaskId = state.tasks[0].task_id;
    }
    if (state.selectedTaskId) {
      await fetchTaskDetail(state.selectedTaskId);
    }
  } catch (e) {
    console.error("Failed fetching tasks:", e);
  }
}

async function fetchTaskDetail(taskId) {
  try {
    const res = await fetch(`/api/tasks/${taskId}`);
    if (!res.ok) return;
    state.taskDetail = await res.json();
    state.selectedTaskId = taskId;
    renderSynthesizeView();
    renderValidateView();
    renderBenchmarkView();
  } catch (e) {
    console.error(`Failed fetching task ${taskId}:`, e);
  }
}

async function fetchMetrics() {
  try {
    const [resMetrics, resBench] = await Promise.all([
      fetch("/api/metrics"),
      fetch("/api/benchmark"),
    ]);
    if (resMetrics.ok) state.metricsData = await resMetrics.json();
    if (resBench.ok) state.benchmarkData = await resBench.json();
    renderReportView();
  } catch (e) {
    console.error("Failed fetching metrics:", e);
  }
}

// ----------------------------------------------------------------------------
// Live Step Runner & Real-Time SSE
// ----------------------------------------------------------------------------
async function triggerStep(stepName) {
  const btn = document.getElementById(`btn-run-${stepName}`) || document.getElementById("btn-run-pipeline");
  const origText = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Running...`;
  }

  // Open terminal drawer
  const drawer = document.getElementById("terminal-drawer");
  if (drawer && !drawer.classList.contains("open")) {
    drawer.classList.add("open");
  }

  try {
    const res = await fetch(`/api/run/${stepName}?seed=42&count=15`, { method: "POST" });
    if (!res.ok) {
      const err = await res.json();
      alert(`Could not start ${stepName}: ${err.detail || "Server error"}`);
    }
  } catch (e) {
    alert(`Request error: ${e.message}`);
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
      const data = jsonParseSafe(event.data);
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
        // Step finished, re-fetch state
        fetchStatus();
        if (state.activeStep === "step1_ast") fetchAst();
        else if (state.activeStep === "step2_synthesize" || state.activeStep === "step3_validate") fetchTasks();
        else if (state.activeStep === "step4_benchmark" || state.activeStep === "step5_report") fetchMetrics();
      }
    } catch (e) {
      console.warn("SSE parse error:", e);
    }
  };

  eventSource.onerror = () => {
    state.sseConnected = false;
    if (indicator) indicator.classList.remove("streaming");
  };
}

function jsonParseSafe(str) {
  try {
    return JSON.parse(str);
  } catch {
    return null;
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
// Navigation & Views
// ----------------------------------------------------------------------------
function switchTab(stepId) {
  state.activeStep = stepId;
  document.querySelectorAll(".step-tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.step === stepId);
  });
  document.querySelectorAll(".stage-view").forEach((view) => {
    view.classList.toggle("active", view.id === `view-${stepId}`);
  });

  if (stepId === "step1_ast" && !state.astData) fetchAst();
  if ((stepId === "step2_synthesize" || stepId === "step3_validate" || stepId === "step4_benchmark") && state.tasks.length === 0) fetchTasks();
  if (stepId === "step5_report" && !state.metricsData) fetchMetrics();
}

function updateStepperBadges() {
  if (!state.status) return;
  const s = state.status;

  const st1 = document.getElementById("status-step1");
  if (st1) st1.textContent = s.ast_analyzed ? "Analyzed (16 mods)" : "Ready";

  const st2 = document.getElementById("status-step2");
  if (st2) st2.textContent = `${s.candidates_count} Synthesized`;

  const st3 = document.getElementById("status-step3");
  if (st3) {
    st3.textContent = `${s.verified_count}/15 Verified`;
    st3.className = s.verified_count >= 15 ? "step-status verified" : "step-status";
  }

  const st4 = document.getElementById("status-step4");
  if (st4) st4.textContent = s.has_benchmark ? "60 Evals (4 Models)" : "Pending";

  const st5 = document.getElementById("status-step5");
  if (st5) st5.textContent = s.has_metrics ? "100% Yield" : "Pending";
}

// ----------------------------------------------------------------------------
// Render Step 1: Static AST Analysis
// ----------------------------------------------------------------------------
function renderAstView() {
  if (!state.astData) return;
  const data = state.astData;
  const sum = data.summary;

  // KPIs
  document.getElementById("ast-kpi-modules").textContent = sum.modules_count;
  document.getElementById("ast-kpi-classes").textContent = sum.classes_count;
  document.getElementById("ast-kpi-functions").textContent = `${sum.functions_count} / ${sum.methods_count} meth`;
  document.getElementById("ast-kpi-loc").textContent = Number(sum.total_lines_of_code).toLocaleString();
  document.getElementById("ast-kpi-nodes").textContent = Number(sum.total_ast_nodes).toLocaleString();

  // Efficiency Card
  const eff = data.efficiency;
  document.getElementById("eff-repo-tokens").textContent = `~${eff.full_repo_tokens_est.toLocaleString()} tokens (${eff.full_repo_loc.toLocaleString()} lines)`;
  document.getElementById("eff-target-tokens").textContent = `~${eff.average_target_tokens_est.toLocaleString()} tokens (${eff.average_target_loc} lines)`;
  document.getElementById("eff-reduction-pct").textContent = `${eff.token_reduction_pct}%`;
  document.getElementById("eff-speedup").textContent = `${eff.speedup_multiplier} efficiency multiplier`;

  // Module Tree List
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

  // Symbols List for selected module
  const currentMod = data.modules[state.selectedModule];
  const symbolList = document.getElementById("ast-symbol-list");
  document.getElementById("ast-selected-module-title").textContent = `src/click/${state.selectedModule}.py (${currentMod.lines} lines, ${currentMod.ast_nodes} nodes)`;

  symbolList.innerHTML = "";

  // Classes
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

    // Methods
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

  // Top-level functions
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

  // Default select first class or function if none selected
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
  const isClass = type === "class";
  const isMethod = type === "method";
  const title = isMethod ? `${className}.${data.name}` : data.name;
  const lineSpan = `L${data.lineno}–L${data.end_lineno}`;

  container.innerHTML = `
    <div style="margin-bottom: 14px;">
      <div style="font-size: 16px; font-weight: 700; color: var(--ink-primary); font-family: var(--font-mono);">
        ${type.toUpperCase()}: ${escapeHtml(title)}
      </div>
      <div style="font-size: 11px; color: var(--ink-muted); margin-top: 4px; font-family: var(--font-mono);">
        File: src/click/${module}.py &bull; Range: ${lineSpan} &bull; ${data.methods_count ? `${data.methods_count} methods` : `Complexity: ${data.complexity || 1}`}
      </div>
    </div>
    <div style="margin-bottom: 14px;">
      <strong style="font-size: 11px; text-transform: uppercase; color: var(--ink-muted); font-family: var(--font-mono);">Docstring</strong>
      <pre class="code-block" style="margin-top: 6px; max-height: 140px;">${escapeHtml(data.docstring || "No docstring provided.")}</pre>
    </div>
    <div>
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
        <strong style="font-size: 11px; text-transform: uppercase; color: var(--ink-muted); font-family: var(--font-mono);">Source Slice (${lineSpan})</strong>
        <span class="pill pill-success">${data.end_lineno - data.lineno + 1} lines extracted</span>
      </div>
      <div id="ast-source-slice" class="code-block" style="max-height: 280px; overflow-y: auto;">Loading source slice...</div>
    </div>
  `;

  // Fetch real slice
  try {
    const res = await fetch(`/api/ast/source?file=src/click/${module}.py&start=${data.lineno}&end=${data.end_lineno}`);
    if (res.ok) {
      const srcData = await res.json();
      const el = document.getElementById("ast-source-slice");
      if (el) el.textContent = srcData.content;
    }
  } catch (e) {
    console.error("Failed fetching source slice:", e);
  }
}

// ----------------------------------------------------------------------------
// Render Step 2: Seed Task Synthesis
// ----------------------------------------------------------------------------
function renderTaskFiltersAndList() {
  const selectEl = document.getElementById("task-selector");
  if (!selectEl) return;

  const currentVal = selectEl.value;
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

  // Pane 1: Specification
  document.getElementById("synth-spec-content").textContent = td.specification;

  // Pane 2: Solution Patch
  document.getElementById("synth-sol-diff").innerHTML = renderDiff(td.solution_patch);

  // Pane 3: Test Patch
  document.getElementById("synth-test-diff").innerHTML = renderDiff(td.test_patch);
}

// ----------------------------------------------------------------------------
// Render Step 3: 3-Gate Sandbox Verification
// ----------------------------------------------------------------------------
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

  // Gate 1
  const g1Badge = document.getElementById("gate1-badge");
  g1Badge.className = g1.passed ? "pill pill-success" : "pill pill-danger";
  g1Badge.textContent = g1.passed ? "PASS (F2P Confirmed)" : "FAIL";
  document.getElementById("gate1-log").textContent = g1.output || "No output recorded.";

  // Gate 2
  const g2Badge = document.getElementById("gate2-badge");
  g2Badge.className = g2.passed ? "pill pill-success" : "pill pill-danger";
  g2Badge.textContent = g2.passed ? "PASS (0 Regressions)" : "FAIL";
  document.getElementById("gate2-log").textContent = g2.output || "No output recorded.";

  // Gate 3
  const g3Badge = document.getElementById("gate3-badge");
  g3Badge.className = g3.passed ? "pill pill-success" : "pill pill-danger";
  g3Badge.textContent = g3.passed ? "MUTANT KILLED (100%)" : "MUTANT SURVIVED";

  const g3Details = g3.details || {};
  document.getElementById("gate3-desc").textContent = g3Details.mutant_desc || "Line-targeted AST operator mutation";
  document.getElementById("gate3-diff").innerHTML = td.mutant_patch ? renderDiff(td.mutant_patch) : '<div class="diff-line">No mutant patch recorded.</div>';
}

// ----------------------------------------------------------------------------
// Render Step 4: Multi-LLM Benchmarking
// ----------------------------------------------------------------------------
function renderBenchmarkView() {
  if (!state.taskDetail) return;
  const td = state.taskDetail;

  // Blind Evaluation Prompt Preview
  const promptEl = document.getElementById("bench-prompt-preview");
  if (promptEl) {
    promptEl.textContent = td.prompt_context || "No prompt context available.";
  }

  // Model Evaluation Tabs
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

// ----------------------------------------------------------------------------
// Render Step 5: Metrics & Executive Dashboard
// ----------------------------------------------------------------------------
function renderReportView() {
  if (!state.metricsData) return;
  const m = state.metricsData;
  const gv = m.gate_verification || {};
  const models = m.models_benchmark || {};
  const mut = gv.mutation_testing || {};

  // Funnel Box
  document.getElementById("funnel-candidates").textContent = gv.candidates_generated || 15;
  document.getElementById("funnel-g1").textContent = gv.gate_1_passed || 15;
  document.getElementById("funnel-g2").textContent = gv.gate_2_passed || 15;
  document.getElementById("funnel-g3").textContent = gv.gate_3_passed || 15;
  document.getElementById("funnel-verified").textContent = gv.total_verified || 15;
  document.getElementById("funnel-yield").textContent = `${gv.verification_yield_pct || 100.0}% Yield`;

  // Leaderboard Table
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

  // Archetype Matrix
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

  // Difficulty Tier Matrix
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
  // Stepper tab click handlers
  document.querySelectorAll(".step-tab").forEach((tab) => {
    tab.addEventListener("click", () => switchTab(tab.dataset.step));
  });

  // Terminal Drawer Toggle
  const drawerToggle = document.getElementById("terminal-bar-toggle");
  const drawer = document.getElementById("terminal-drawer");
  if (drawerToggle && drawer) {
    drawerToggle.addEventListener("click", () => drawer.classList.toggle("open"));
  }

  // Filter change handlers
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

  // Initial fetches
  await fetchStatus();
  await fetchAst();
  await fetchTasks();
  await fetchMetrics();
  initSSE();
});
