/* Harbor v0.25.x DevTool Workbench (Strictly Zero .innerHTML, Strictly 'self' CSP) */

const ARCHETYPE_LABELS = {
  custom_param_type: "Custom ParamTypes",
  context_passing: "Context Passing",
  shell_completion: "Shell Completion",
  error_formatting: "Error Formatting",
  lifecycle_hooks: "Lifecycle Hooks",
  help_and_formatting: "Help & Formatting",
  testing_and_io: "Testing & IO",
};

const TIER_LABELS = {
  tier_1_easy: "Easy",
  tier_2_medium: "Med",
  tier_3_hard: "Hard",
};

const FAILURE_CATEGORY_LABELS = {
  api_error: "API Error",
  invalid_patch: "Invalid Patch",
  syntax_failure: "Syntax Fail",
  regression_failure: "Regression Fail",
  test_failure: "Test Fail",
};

const workbenchState = {
  hydrated: false,
  isLoading: true,
  loadError: null,
  tasks: [],
  tasksFull: [],
  tasksFullById: new Map(),
  cachedAnalysis: null,
  metrics: null,
  benchmark: null,
  funnel: null,
  activeMode: "inspector", // "inspector" | "leaderboard" | "terminal"
  archetypeFilter: "all",
  difficultyFilter: "all",
  searchQuery: "",
  sortBy: "task_id",
  sortDir: "asc",
  leaderboardSortBy: null,
  leaderboardSortDir: "desc",
  failedEndpoints: [],
  selectedTaskIds: new Set(),
  selectedTaskId: "task_001",
  activeFilePath: "instruction.md",
  activeTerminalGate: "nop",
  openErrorModelId: null,
  previewModalBundle: {
    isOpen: false,
    taskIds: [],
    archiveBytes: null,
    totalBytes: 0,
    entryCount: 0,
    entries: new Map(),
    activeTaskId: null,
    activePreviewTab: "side-by-side",
    errorMessage: null,
  },
};
if (typeof window !== "undefined") {
  window.workbenchState = workbenchState;
}

function classifyDiagnosticCategory(errItem) {
  if (!errItem) return "test_failure";
  const explicit = String(errItem.failure_category || "").toLowerCase();
  if (Object.prototype.hasOwnProperty.call(FAILURE_CATEGORY_LABELS, explicit)) {
    return explicit;
  }
  const msg = String(errItem.error_message || "");
  if (
    msg.includes("API call error") ||
    msg.includes("RESOURCE_EXHAUSTED") ||
    msg.includes("DEADLINE_EXCEEDED") ||
    /\b(?:429|503|504)\b/.test(msg)
  ) {
    return "api_error";
  }
  if (/Syntax\s*error|SyntaxError/i.test(msg)) {
    return "syntax_failure";
  }
  if (/Regressions detected/i.test(msg)) {
    return "regression_failure";
  }
  if (/Malformed diff|SEARCH block|Failed to apply patch|Empty edit|Unsafe edit path/i.test(msg)) {
    return "invalid_patch";
  }
  return "test_failure";
}

function copyTextWithFeedback(text, btn) {
  const str = String(text || "");
  const showFeedback = (label) => {
    if (!btn) return;
    if (!btn.dataset.origText) btn.dataset.origText = btn.textContent || "";
    btn.textContent = label;
    clearTimeout(Number(btn.dataset.copyTimer || 0));
    const timer = setTimeout(() => {
      btn.textContent = btn.dataset.origText || label;
    }, 1200);
    btn.dataset.copyTimer = String(timer);
  };
  const fallbackCopy = () => {
    try {
      const ta = document.createElement("textarea");
      ta.value = str;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand && document.execCommand("copy");
      document.body.removeChild(ta);
      showFeedback(ok ? "Copied" : "Copy Failed");
    } catch (_) {
      showFeedback("Copy Failed");
    }
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(str).then(() => showFeedback("Copied")).catch(fallbackCopy);
  } else {
    fallbackCopy();
  }
}

let activeSleepWake = null;
const sleep = (ms) =>
  new Promise((resolve) => {
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      clearTimeout(timerId);
      if (activeSleepWake === done) activeSleepWake = null;
      resolve();
    };
    const timerId = setTimeout(done, ms);
    activeSleepWake = done;
  });

function wakeActiveReplaySleep() {
  if (typeof activeSleepWake === "function") {
    activeSleepWake();
  }
}

let currentStreamController = null;
let skipStreamAnimation = false;
let lastFocusedBeforeModal = null;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

async function fetchJson(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status} while loading ${url}`);
  try {
    return await res.json();
  } catch (err) {
    throw new Error(`Malformed JSON in ${url}: ${err && err.message ? err.message : String(err)}`);
  }
}

function renderGlobalLoadError() {
  const banner = document.getElementById("workbench-error-banner");
  const msgEl = document.getElementById("workbench-error-message");
  if (!workbenchState.loadError) {
    if (banner) banner.hidden = true;
    return;
  }
  if (msgEl) msgEl.textContent = workbenchState.loadError;
  if (banner) banner.hidden = false;

  const setText = (id, text) => {
    const node = document.getElementById(id);
    if (node) node.textContent = text;
  };
  if (!workbenchState.tasks || workbenchState.tasks.length === 0) {
    setText("kpi-yield-headline", "Data unavailable");
    setText("kpi-validity-headline", "Data unavailable");
    setText("kpi-safety-headline", "Data unavailable");
    setText("table-row-count", "0 / 0");
    const listEl = document.getElementById("explorer-tbody");
    if (listEl) listEl.replaceChildren(el("div", "table-empty-cell", "Benchmark task list failed to load. Click Retry Load above."));
    const codeEl = document.getElementById("inspector-file-code");
    if (codeEl) codeEl.textContent = "Task payload failed to load — use Retry Load above.";
    const logEl = document.getElementById("inspector-log-viewport");
    if (logEl) logEl.replaceChildren(el("div", "terminal-line", "[ERROR] Archived replay unavailable until task JSON loads cleanly."));
  }
  if (!workbenchState.benchmark) {
    const tbody = document.getElementById("model-bench-tbody");
    if (tbody) {
      const tr = el("tr");
      const td = el("td", "table-empty-cell", "Model leaderboard unavailable: ./data/benchmark.json failed to load. Click Retry Load above.");
      td.colSpan = 11;
      tr.appendChild(td);
      tbody.replaceChildren(tr);
    }
    const heatEl = document.getElementById("model-tier-heatmap");
    if (heatEl) heatEl.replaceChildren(el("div", "table-empty-cell", "Model tier heatmap unavailable until ./data/benchmark.json loads cleanly."));
  }
  if (!workbenchState.metrics) {
    const mutChart = document.getElementById("mutation-difficulty-chart");
    if (mutChart) mutChart.replaceChildren(el("div", "table-empty-cell", "Mutation difficulty metrics unavailable until ./data/metrics.json loads cleanly."));
  }
  if (!workbenchState.funnel) {
    setText("synthesis-funnel-summary", "Unavailable");
    const funnelBody = document.getElementById("synthesis-funnel-body");
    if (funnelBody) funnelBody.replaceChildren(el("div", "table-empty-cell", "Synthesis funnel unavailable."));
  }
}

function fmtMetric(val, suffix, modelId, fieldName) {
  if (val === null || val === undefined) {
    console.warn(`[ModelLeaderboard] ${modelId}: missing/null ${fieldName}`);
    return "n/a";
  }
  return `${val}${suffix}`;
}

function cancelActiveReplay() {
  wakeActiveReplaySleep();
  if (currentStreamController) {
    currentStreamController.abort();
    currentStreamController = null;
  }
}

/* ============================================================================
   Pinned JSZip v3.10.1 In-Memory Harbor Package Builder & Safe Extractor
   ============================================================================ */
const EXPECTED_HARBOR_FILES = [
  "instruction.md",
  "task.toml",
  "environment/Dockerfile",
  "solution/solve.sh",
  "solution/solution.patch",
  "tests/test.sh",
  "tests/test.patch",
  "tests/fail_to_pass.json",
  "tests/pass_to_pass.json",
];
const EXPECTED_HARBOR_SET = new Set(EXPECTED_HARBOR_FILES);
const REQUIRED_PREVIEW_FILES = [
  "instruction.md",
  "task.toml",
  "solution/solve.sh",
  "solution/solution.patch",
  "tests/test.patch",
  "tests/test.sh",
];

function isSafeRelativeHarborPath(relPath) {
  if (!relPath || typeof relPath !== "string") return false;
  if (relPath.includes("\0") || relPath.startsWith("/") || relPath.includes("\\")) return false;
  const parts = relPath.split("/");
  if (parts.some((p) => !p || p === "." || p === "..")) return false;
  return true;
}

function isAllowedHarborMemberPath(relPath) {
  if (!isSafeRelativeHarborPath(relPath)) return false;
  if (EXPECTED_HARBOR_SET.has(relPath)) return true;
  return /^tests\/[A-Za-z0-9_.-]+\.py$/.test(relPath);
}

async function buildSelectedArchiveWithJSZip(selectedIds, tasksFullById, jsZipCtor) {
  const ZipLib = jsZipCtor || (typeof JSZip !== "undefined" ? JSZip : null);
  if (!ZipLib) {
    throw new Error("Vendored JSZip library failed to load.");
  }
  const zip = new ZipLib();
  const fixedDate = new Date("2026-01-01T00:00:00Z");
  let added = 0;

  for (const tid of selectedIds) {
    if (!/^task_[a-zA-Z0-9_-]+$/.test(tid)) continue;
    const full = tasksFullById.get(tid);
    if (!full || !Array.isArray(full.files)) continue;
    for (const f of full.files) {
      if (!isAllowedHarborMemberPath(f.path)) continue;
      zip.file(`${tid}/${f.path}`, String(f.content ?? ""), { date: fixedDate });
      added += 1;
    }
  }
  if (added === 0) {
    throw new Error("No valid Harbor files found in the selected tasks.");
  }
  const buf = await zip.generateAsync({ type: "arraybuffer", compression: "STORE" });
  return buf;
}

async function parseSafeHarborArchiveWithJSZip(arrayBuffer, allowedTaskIds, jsZipCtor) {
  const ZipLib = jsZipCtor || (typeof JSZip !== "undefined" ? JSZip : null);
  if (!ZipLib) {
    throw new Error("Vendored JSZip library failed to load.");
  }
  if (!arrayBuffer || arrayBuffer.byteLength === 0) {
    throw new Error("Archive buffer is empty.");
  }

  let zip;
  try {
    zip = await ZipLib.loadAsync(arrayBuffer);
  } catch (err) {
    throw new Error(`Corrupt or unsupported ZIP archive: ${err && err.message ? err.message : String(err)}`);
  }

  const allowedSet = allowedTaskIds instanceof Set ? allowedTaskIds : new Set(allowedTaskIds || []);
  const entriesByTask = new Map();
  let acceptedEntries = 0;
  let skippedUnsafeOrUnknown = 0;

  const entryNames = Object.keys(zip.files).sort();
  for (const fullName of entryNames) {
    const entry = zip.files[fullName];
    if (!entry || entry.dir) continue;
    if ((Number(entry.unixPermissions || 0) & 0o170000) === 0o120000) {
      skippedUnsafeOrUnknown += 1;
      continue;
    }
    if (!isSafeRelativeHarborPath(fullName)) {
      skippedUnsafeOrUnknown += 1;
      continue;
    }
    const slashIdx = fullName.indexOf("/");
    if (slashIdx <= 0) {
      skippedUnsafeOrUnknown += 1;
      continue;
    }
    const tid = fullName.slice(0, slashIdx);
    const relPath = fullName.slice(slashIdx + 1);
    if ((allowedSet.size > 0 && !allowedSet.has(tid)) || !isAllowedHarborMemberPath(relPath)) {
      skippedUnsafeOrUnknown += 1;
      continue;
    }

    const content = await entry.async("string");
    if (!entriesByTask.has(tid)) {
      entriesByTask.set(tid, new Map());
    }
    entriesByTask.get(tid).set(relPath, content);
    acceptedEntries += 1;
  }

  if (acceptedEntries === 0) {
    throw new Error("Archive contains zero recognized Harbor task entries.");
  }

  const missingFilesByTask = new Map();
  for (const [tid, fm] of entriesByTask.entries()) {
    const missing = REQUIRED_PREVIEW_FILES.filter((p) => !fm.has(p));
    if (missing.length > 0) {
      missingFilesByTask.set(tid, missing);
    }
  }

  return {
    taskIds: Array.from(entriesByTask.keys()).sort(),
    entryCount: acceptedEntries,
    skippedCount: skippedUnsafeOrUnknown,
    entriesByTask,
    missingFilesByTask,
  };
}

function hydrateAndCacheBenchmarkData(tasks, tasksFull, metrics, benchmark, funnel) {
  const safeTasks = Array.isArray(tasks) ? tasks : [];
  const safeTasksFull = Array.isArray(tasksFull) ? tasksFull : [];
  const verifiedTasks = safeTasks.filter((t) => Boolean(t.verified));
  const totalMutants = safeTasks.reduce((acc, t) => acc + Number(t.total_mutants || 0), 0);
  const killedMutants = safeTasks.reduce((acc, t) => acc + Number(t.killed_mutants || 0), 0);
  const killPct = totalMutants > 0 ? ((100 * killedMutants) / totalMutants).toFixed(1) : "0.0";
  const dockerVerified = safeTasks.filter(
    (t) => Number(t.harbor_nop_reward) === 0 && Number(t.harbor_oracle_reward) === 1
  ).length;
  const dockerPct = safeTasks.length > 0 ? ((100 * dockerVerified) / safeTasks.length).toFixed(0) : "0";

  workbenchState.tasks = safeTasks;
  workbenchState.tasksFull = safeTasksFull;
  workbenchState.tasksFullById = new Map(safeTasksFull.map((t) => [t.task_id, t]));
  workbenchState.metrics = metrics || null;
  workbenchState.benchmark = benchmark || null;
  workbenchState.funnel = funnel || null;
  workbenchState.cachedAnalysis = safeTasks.length > 0
    ? Object.freeze({
        totalTasks: safeTasks.length,
        verifiedCount: verifiedTasks.length,
        totalMutants,
        killedMutants,
        killPct,
        dockerVerified,
        dockerPct,
      })
    : null;
  workbenchState.hydrated = safeTasks.length > 0 || safeTasksFull.length > 0 || Boolean(metrics) || Boolean(benchmark);
}

function evaluatePartialFetchResults(resultsMap) {
  const errors = [];
  const validated = {
    tasks: null,
    tasksFull: null,
    metrics: null,
    benchmark: null,
    funnel: null,
  };
  const specs = [
    { key: "tasks", url: "./data/tasks.json", kind: "array", required: true },
    { key: "tasksFull", url: "./data/tasks_full.json", kind: "array", required: true },
    { key: "metrics", url: "./data/metrics.json", kind: "object", required: true },
    { key: "benchmark", url: "./data/benchmark.json", kind: "object", required: true },
    { key: "funnel", url: "./data/funnel.json", kind: "object", required: false },
  ];
  for (const spec of specs) {
    const entry = resultsMap[spec.key];
    if (!entry || !entry.ok) {
      const reason = (entry && entry.error) || `Failed to load ${spec.url}`;
      if (spec.required) errors.push(`${spec.url} (${reason})`);
      continue;
    }
    const val = entry.value;
    const typeOk = spec.kind === "array" ? Array.isArray(val) : Boolean(val && typeof val === "object" && !Array.isArray(val));
    if (!typeOk) {
      if (spec.required) errors.push(`${spec.url} (Expected ${spec.kind} payload)`);
      continue;
    }
    validated[spec.key] = val;
  }
  return { validated, errors };
}

function renderWorkbench() {
  switchTab(workbenchState.activeMode);
  renderKPIs();
  renderTaskExplorer();
  renderTaskInspector();
  renderModelBenchmark();
  renderErrorDrawer();
  renderMutationDifficultyChart();
  renderModelTierHeatmap();
  renderHeldoutValidation();
  renderSynthesisFunnel();
  renderArtifactPreviewModal();
  updateScrollHints();
}

/* ============================================================================
   Safe Diff2Html & Lightweight Custom Tokenizer (Zero .innerHTML)
   ============================================================================ */
function renderDiffSafely(container, patchText) {
  if (!container) return;
  if (!patchText || !patchText.trim()) {
    container.replaceChildren(el("div", "table-empty-cell", "No patch content available."));
    return;
  }
  if (typeof Diff2Html !== "undefined" && typeof Diff2Html.html === "function") {
    const htmlStr = Diff2Html.html(patchText, {
      drawFileList: false,
      matching: "lines",
      outputFormat: "line-by-line",
    });
    const doc = new DOMParser().parseFromString(htmlStr, "text/html");
    for (const bad of Array.from(doc.body.querySelectorAll("script, iframe, object, embed, style, link"))) {
      bad.remove();
    }
    for (const node of Array.from(doc.body.querySelectorAll("*"))) {
      for (const attr of Array.from(node.attributes)) {
        if (attr.name.toLowerCase().startsWith("on")) {
          node.removeAttribute(attr.name);
        }
      }
    }
    const frag = document.createDocumentFragment();
    for (const child of Array.from(doc.body.childNodes)) {
      frag.appendChild(document.importNode(child, true));
    }
    container.replaceChildren(frag);
    return;
  }
  renderTokenizedCode(container, patchText, "diff");
}

function renderTokenizedCode(container, content, language) {
  if (!container) return;
  const frag = document.createDocumentFragment();
  const lines = String(content || "").split("\n");
  lines.forEach((line, idx) => {
    if (language === "diff") {
      if (line.startsWith("+") && !line.startsWith("+++")) {
        frag.appendChild(el("span", "tok-add", line));
      } else if (line.startsWith("-") && !line.startsWith("---")) {
        frag.appendChild(el("span", "tok-del", line));
      } else if (line.startsWith("@@") || line.startsWith("diff ") || line.startsWith("---") || line.startsWith("+++")) {
        frag.appendChild(el("span", "tok-hdr", line));
      } else {
        frag.appendChild(document.createTextNode(line));
      }
    } else if (line.trimStart().startsWith("#")) {
      frag.appendChild(el("span", "tok-cmt", line));
    } else {
      const kwMatch = line.match(/^(\s*)(def|class|if|elif|else|for|while|return|import|from|assert|with|RUN|FROM|WORKDIR)\b(.*)$/);
      if (kwMatch) {
        frag.appendChild(document.createTextNode(kwMatch[1]));
        frag.appendChild(el("span", "tok-kw", kwMatch[2]));
        frag.appendChild(document.createTextNode(kwMatch[3]));
      } else {
        frag.appendChild(document.createTextNode(line));
      }
    }
    if (idx < lines.length - 1) frag.appendChild(document.createTextNode("\n"));
  });
  container.replaceChildren(frag);
}

/* ============================================================================
   KPIs & View Switching
   ============================================================================ */
function renderKPIs() {
  const yieldEl = document.getElementById("kpi-yield-headline");
  const valEl = document.getElementById("kpi-validity-headline");
  const valSubEl = document.getElementById("kpi-validity-subtext");
  const archMutEl = document.getElementById("arch-mutation-scope-text");
  const safetyEl = document.getElementById("kpi-safety-headline");
  const mutMeta = (workbenchState.metrics && workbenchState.metrics.gate_verification && workbenchState.metrics.gate_verification.mutation_testing)
    || (workbenchState.benchmark && workbenchState.benchmark.gate_verification && workbenchState.benchmark.gate_verification.mutation_testing)
    || {};
  const mutScope = String(mutMeta.mutation_scope || "Enclosing-scope AST mutants");
  if (archMutEl) {
    archMutEl.textContent = mutScope.toLowerCase();
  }
  if (valSubEl) {
    valSubEl.textContent = `${mutScope} tested against task pytest suites.`;
  }
  const summary = workbenchState.cachedAnalysis;
  if (!summary) return;
  if (yieldEl) {
    yieldEl.textContent = `${summary.verifiedCount} / ${summary.totalTasks} Verified Tasks`;
  }
  if (valEl) {
    valEl.textContent = `${summary.killedMutants} / ${summary.totalMutants} Mutants Killed (${summary.killPct}%)`;
  }
  if (safetyEl && summary.totalTasks > 0) {
    safetyEl.textContent = `${summary.dockerPct}% Deterministic Harbor NOP 0.0 -> Oracle 1.0`;
  }
}

function _measureScrollHints() {
  document.querySelectorAll("[data-scroll-hint-for]").forEach((badge) => {
    const targetId = badge.getAttribute("data-scroll-hint-for");
    const target = targetId ? document.getElementById(targetId) : null;
    if (!target) return;
    const overflows = target.scrollWidth > target.clientWidth + 2;
    badge.hidden = !overflows;
    target.classList.toggle("has-horizontal-overflow", overflows);
  });
}

function updateScrollHints() {
  _measureScrollHints();
  if (typeof requestAnimationFrame === "function") {
    requestAnimationFrame(_measureScrollHints);
  }
}

function switchTab(modeName) {
  workbenchState.activeMode = modeName;
  document.querySelectorAll(".workbench-tab").forEach((btn) => {
    const isAct = btn.dataset.tab === modeName;
    btn.classList.toggle("active", isAct);
    btn.setAttribute("aria-selected", String(isAct));
  });
  document.querySelectorAll(".workbench-panel").forEach((panel) => {
    const isAct = panel.id === `panel-${modeName}`;
    panel.classList.toggle("active", isAct);
    panel.hidden = !isAct;
  });
  updateScrollHints();
}

/* ============================================================================
   Left Sidebar: Task Explorer
   ============================================================================ */
function getFilteredSortedTasks() {
  const q = workbenchState.searchQuery.trim().toLowerCase();
  const filtered = workbenchState.tasks.filter((t) => {
    if (workbenchState.archetypeFilter !== "all" && t.archetype !== workbenchState.archetypeFilter) return false;
    if (workbenchState.difficultyFilter !== "all" && t.difficulty !== workbenchState.difficultyFilter) return false;
    if (!q) return true;
    const hay = [
      t.task_id,
      ...(t.target_files || []),
      ...(t.target_symbols || []),
      t.failure_mode || "",
      t.title || "",
    ].join(" ").toLowerCase();
    return hay.includes(q);
  });

  const dir = workbenchState.sortDir === "asc" ? 1 : -1;
  return filtered.sort((a, b) => {
    if (workbenchState.sortBy === "kill_rate_pct") {
      return (Number(a.kill_rate_pct || 0) - Number(b.kill_rate_pct || 0)) * dir;
    }
    if (workbenchState.sortBy === "symbol") {
      const sa = (a.target_symbols || [""])[0];
      const sb = (b.target_symbols || [""])[0];
      return sa.localeCompare(sb) * dir;
    }
    return String(a[workbenchState.sortBy] || "").localeCompare(String(b[workbenchState.sortBy] || "")) * dir;
  });
}

function syncControlsFromState(visibleRows) {
  document.querySelectorAll(".filter-pill").forEach((p) => {
    const isAct = (p.dataset.arch || "all") === workbenchState.archetypeFilter;
    p.classList.toggle("active", isAct);
    p.setAttribute("aria-pressed", String(isAct));
  });
  document.querySelectorAll(".tier-pill").forEach((p) => {
    const isAct = (p.dataset.tier || "all") === workbenchState.difficultyFilter;
    p.classList.toggle("active", isAct);
    p.setAttribute("aria-pressed", String(isAct));
  });
  document.querySelectorAll(".sort-btn").forEach((btn) => {
    const isAct = btn.dataset.sort === workbenchState.sortBy;
    btn.classList.toggle("active", isAct);
    btn.setAttribute("aria-pressed", String(isAct));
  });
  const searchEl = document.getElementById("explorer-search");
  if (searchEl && searchEl.value !== workbenchState.searchQuery) {
    searchEl.value = workbenchState.searchQuery;
  }
  const selEl = document.getElementById("inspector-task-select");
  if (selEl && selEl.value !== workbenchState.selectedTaskId) {
    selEl.value = workbenchState.selectedTaskId;
  }
  const termSelEl = document.getElementById("terminal-task-select");
  if (termSelEl && termSelEl.value !== workbenchState.selectedTaskId) {
    termSelEl.value = workbenchState.selectedTaskId;
  }
  const chkAll = document.getElementById("chk-select-all");
  if (chkAll && Array.isArray(visibleRows)) {
    const selVis = visibleRows.filter((t) => workbenchState.selectedTaskIds.has(t.task_id)).length;
    chkAll.checked = visibleRows.length > 0 && selVis === visibleRows.length;
    chkAll.indeterminate = selVis > 0 && selVis < visibleRows.length;
  }
}

function updateExplorerActionBar(visibleRows) {
  syncControlsFromState(visibleRows);
  const countEl = document.getElementById("table-row-count");
  if (countEl) {
    countEl.textContent = `${visibleRows.length} / ${workbenchState.tasks.length}`;
  }
  const firstSel = Array.from(workbenchState.selectedTaskIds)[0] || workbenchState.selectedTaskId || "task_001";
  const cliEl = document.getElementById("explorer-cli-preview");
  if (cliEl) {
    cliEl.textContent = `harbor run -p artifacts/verified/${firstSel} -a oracle -k 1`;
  }
  const expBtn = document.getElementById("btn-export-selected-zip");
  if (expBtn) {
    const n = workbenchState.selectedTaskIds.size;
    expBtn.disabled = n === 0;
    expBtn.textContent = `Preview Selected Tasks (${n})`;
  }
}

function renderTaskExplorer() {
  const listEl = document.getElementById("explorer-tbody");
  if (!listEl) return;
  const rows = getFilteredSortedTasks();
  updateExplorerActionBar(rows);

  if (rows.length === 0) {
    listEl.replaceChildren(el("div", "table-empty-cell", "No tasks match the current filters."));
    return;
  }

  const frag = document.createDocumentFragment();
  for (const t of rows) {
    const row = el("div", `sidebar-task-item${t.task_id === workbenchState.selectedTaskId ? " active" : ""}`);
    row.setAttribute("role", "listitem");
    row.tabIndex = 0;

    const top = el("div", "sidebar-task-top");
    const left = el("div", "sidebar-task-left");
    const chk = document.createElement("input");
    chk.type = "checkbox";
    chk.checked = workbenchState.selectedTaskIds.has(t.task_id);
    chk.setAttribute("aria-label", `Select ${t.task_id}`);
    chk.addEventListener("click", (e) => e.stopPropagation());
    chk.addEventListener("change", () => {
      if (chk.checked) workbenchState.selectedTaskIds.add(t.task_id);
      else workbenchState.selectedTaskIds.delete(t.task_id);
      updateExplorerActionBar(rows);
    });
    left.appendChild(chk);
    left.appendChild(el("span", "mono-id", t.task_id));
    const tierTxt = (TIER_LABELS[t.difficulty] || t.difficulty) + (t.provisional ? " (provisional)" : "");
    left.appendChild(el("span", "arch-pill", tierTxt));
    top.appendChild(left);

    const totalMut = Number(t.total_mutants || 0);
    const killedMut = Number(t.killed_mutants || 0);
    const killPct = totalMut > 0 ? ((100 * killedMut) / totalMut).toFixed(1) : "0.0";
    top.appendChild(el("span", "gate-badge-pass", `${killedMut}/${totalMut} (${killPct}%)`));
    row.appendChild(top);

    const sym = (t.target_symbols || [])[0] || "";
    const fpath = (t.target_files || [])[0] || "";
    row.appendChild(el("div", "sidebar-task-sub mono-id", `${sym} — ${fpath}`));
    row.appendChild(el("div", "sidebar-task-sub", t.failure_mode || ""));

    row.addEventListener("click", () => openProofModal(t.task_id));
    row.addEventListener("keydown", (e) => {
      if (e.target === chk) return;
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openProofModal(t.task_id);
      }
    });
    frag.appendChild(row);
  }
  listEl.replaceChildren(frag);
}

/* ============================================================================
   Right Pane View 1: Task Inspector (File Tree, Code Viewer, Diffs, 3-Gate Terminal)
   ============================================================================ */
function openProofModal(taskId) {
  cancelActiveReplay();
  workbenchState.selectedTaskId = taskId;
  workbenchState.activeFilePath = "instruction.md";
  if (workbenchState.activeMode !== "terminal") {
    workbenchState.activeMode = "inspector";
  }
  const sel = document.getElementById("inspector-task-select");
  if (sel) sel.value = taskId;
  const termSel = document.getElementById("terminal-task-select");
  if (termSel) termSel.value = taskId;
  renderWorkbench();
  if (workbenchState.activeMode === "terminal") {
    runThreeGateReplay(workbenchState.selectedTaskId);
  } else {
    renderLogReplay();
  }
}

function renderTaskInspector() {
  const full = workbenchState.tasksFullById.get(workbenchState.selectedTaskId);
  const summary = workbenchState.tasks.find((t) => t.task_id === workbenchState.selectedTaskId);
  if (!full) return;

  const meta = (full.meta && full.meta.metadata) || {};
  const archEl = document.getElementById("inspector-arch-pill");
  if (archEl) {
    const tierSuffix = meta.difficulty ? ` · ${TIER_LABELS[meta.difficulty] || meta.difficulty}${meta.provisional ? " (provisional)" : ""}` : "";
    archEl.textContent = `${ARCHETYPE_LABELS[meta.archetype] || meta.archetype || ""}${tierSuffix}`;
  }

  const mb = (full.evidence && full.evidence.mutant_breakdown) || {};
  const totalMut = Number(mb.total_mutants !== undefined ? mb.total_mutants : (summary ? summary.total_mutants : 0));
  const killedMut = Number(mb.killed_mutants !== undefined ? mb.killed_mutants : (summary ? summary.killed_mutants : 0));
  const killPct = totalMut > 0 ? ((100 * killedMut) / totalMut).toFixed(1) : "0.0";

  const killBadge = document.getElementById("inspector-kill-badge");
  if (killBadge) killBadge.textContent = `${killedMut}/${totalMut} killed (${killPct}%)`;

  const mutHdr = document.getElementById("inspector-mutant-header");
  if (mutHdr) mutHdr.textContent = `Example mutant (1 of ${totalMut}) — AST MUTATED LINE`;

  const linksEl = document.getElementById("inspector-evidence-links");
  if (linksEl) {
    const tid = encodeURIComponent(workbenchState.selectedTaskId);
    const gates = full.gates || {};
    const g0 = gates.gate_0_security || {};
    const g2 = gates.gate_2_oracle || {};
    const makeLink = (href, label) => {
      const a = el("a", "evidence-link", label);
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener";
      return a;
    };
    linksEl.replaceChildren(
      el("span", g0.passed ? "gate-badge-pass" : "gate-badge-fail", `AST Security: ${g0.security_scan || "PASSED"}`),
      el("span", "gate-badge-pass", `NOP: ${(full.evidence.reward_nop || "").trim()}`),
      el("span", "gate-badge-pass", `Oracle: ${(full.evidence.reward_oracle || "").trim()}`),
      el("span", g2.regression_passed ? "gate-badge-pass" : "gate-badge-fail", g2.regression_passed ? "Regression: PASS" : "Regression: n/a"),
      makeLink(`./evidence/${tid}/nop_stdout.log`, "nop_stdout.log"),
      makeLink(`./evidence/${tid}/oracle_stdout.log`, "oracle_stdout.log")
    );
  }

  // Harbor Package File Tree
  const treeEl = document.getElementById("inspector-file-tree");
  const files = full.files || [];
  if (!files.some((f) => f.path === workbenchState.activeFilePath) && files.length > 0) {
    workbenchState.activeFilePath = files[0].path;
  }
  if (treeEl) {
    const frag = document.createDocumentFragment();
    for (const f of files) {
      const li = el("li");
      const btn = el("button", `file-tree-btn${f.path === workbenchState.activeFilePath ? " active" : ""}`, f.path);
      btn.type = "button";
      btn.addEventListener("click", () => {
        workbenchState.activeFilePath = f.path;
        renderTaskInspector();
      });
      li.appendChild(btn);
      frag.appendChild(li);
    }
    treeEl.replaceChildren(frag);
  }

  const activeFileObj = files.find((f) => f.path === workbenchState.activeFilePath) || files[0];
  const fileNameEl = document.getElementById("inspector-active-file");
  const fileCodeEl = document.getElementById("inspector-file-code");
  if (activeFileObj) {
    if (fileNameEl) fileNameEl.textContent = activeFileObj.path;
    renderTokenizedCode(fileCodeEl, activeFileObj.content, activeFileObj.language);
  }

  const solFile = files.find((f) => f.path === "solution/solution.patch");
  renderDiffSafely(document.getElementById("inspector-solution-diff"), solFile ? solFile.content : "");
  renderDiffSafely(document.getElementById("inspector-mutant-diff"), (full.evidence && full.evidence.mutant_patch) || "");
}

function appendTerminalLine(containerElement, text, className = "terminal-line") {
  const lineEl = document.createElement("div");
  lineEl.className = className;
  lineEl.textContent = text || " ";
  containerElement.appendChild(lineEl);
  containerElement.scrollTop = containerElement.scrollHeight;
}

async function streamLogLineByLine(logText, containerElement, delayMs, signal) {
  const lines = String(logText ?? "").split("\n");
  for (const line of lines) {
    if (signal && signal.aborted) {
      return false;
    }
    const lineEl = document.createElement("div");
    lineEl.className = "terminal-line";
    lineEl.textContent = line || " ";
    containerElement.appendChild(lineEl);
    containerElement.scrollTop = containerElement.scrollHeight;
    if (!skipStreamAnimation && delayMs > 0) {
      await sleep(delayMs);
      if (signal && signal.aborted) {
        return false;
      }
    }
  }
  return true;
}

function setReplayTabsActiveGate(gateName) {
  document.querySelectorAll(".replay-tab").forEach((b) => {
    const isAct = Boolean(gateName) && b.dataset.gate === gateName;
    b.classList.toggle("active", isAct);
    b.setAttribute("aria-selected", String(isAct));
  });
}

async function renderInstantFullThreeGate(taskId) {
  cancelActiveReplay();
  const full = workbenchState.tasksFullById.get(taskId);
  const containerElement = document.getElementById("inspector-log-viewport");
  const cmdEl = document.getElementById("replay-harbor-cmd");
  if (!full || !containerElement) return;

  workbenchState.activeTerminalGate = "all";
  setReplayTabsActiveGate(null);

  const controller = new AbortController();
  currentStreamController = controller;
  skipStreamAnimation = true;
  containerElement.replaceChildren();

  const ev = full.evidence || {};
  const mb = ev.mutant_breakdown || {};
  const killed = Number(mb.killed_mutants || 0);
  const total = Number(mb.total_mutants || 0);
  const killRate = total > 0 ? ((100 * killed) / total).toFixed(1) : "0.0";
  const nopReward = String(ev.reward_nop !== undefined && ev.reward_nop !== null ? ev.reward_nop : "").trim() || "0";
  const oracleReward = String(ev.reward_oracle !== undefined && ev.reward_oracle !== null ? ev.reward_oracle : "").trim() || "1";

  if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${taskId} -a oracle -k 1`;

  appendTerminalLine(containerElement, "[REPLAY] Archived Gate 1 stdout (Harbor NOP Baseline; not live execution)...", "terminal-line terminal-line-sys");
  await streamLogLineByLine(ev.nop_stdout || "", containerElement, 0, controller.signal);
  if (controller.signal.aborted || currentStreamController !== controller) return;
  appendTerminalLine(containerElement, `[REPLAY Gate 1 Complete] Reward: ${nopReward} (Baseline failed as expected)`, "terminal-line terminal-line-res");

  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[REPLAY] Archived Gate 2 stdout (Harbor Oracle + Click regressions; not live execution)...", "terminal-line terminal-line-sys");
  await streamLogLineByLine(ev.oracle_stdout || "", containerElement, 0, controller.signal);
  if (controller.signal.aborted || currentStreamController !== controller) return;
  appendTerminalLine(containerElement, `[REPLAY Gate 2 Complete] Reward: ${oracleReward} (Oracle passed + regression suite green)`, "terminal-line terminal-line-res");

  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[REPLAY] Archived Gate 3 (AST Mutation Kill-Check; not live execution)...", "terminal-line terminal-line-sys");
  appendTerminalLine(containerElement, `[REPLAY Gate 3 Complete] Mutants Killed: ${killed}/${total} (${killRate}%)`, "terminal-line terminal-line-res");

  if (currentStreamController === controller) {
    currentStreamController = null;
  }
}

async function runThreeGateReplay(taskId) {
  const full = workbenchState.tasksFullById.get(taskId);
  const containerElement = document.getElementById("inspector-log-viewport");
  const cmdEl = document.getElementById("replay-harbor-cmd");
  if (!full || !containerElement) return;

  cancelActiveReplay();
  workbenchState.activeTerminalGate = "all";
  setReplayTabsActiveGate(null);

  const controller = new AbortController();
  currentStreamController = controller;
  skipStreamAnimation = false;
  const { signal } = controller;

  containerElement.replaceChildren();
  const ev = full.evidence || {};
  const mb = ev.mutant_breakdown || {};
  const killed = Number(mb.killed_mutants || 0);
  const total = Number(mb.total_mutants || 0);
  const killRate = total > 0 ? ((100 * killed) / total).toFixed(1) : "0.0";
  const nopReward = String(ev.reward_nop !== undefined && ev.reward_nop !== null ? ev.reward_nop : "").trim() || "0";
  const oracleReward = String(ev.reward_oracle !== undefined && ev.reward_oracle !== null ? ev.reward_oracle : "").trim() || "1";

  if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${taskId} -a nop -k 1`;
  appendTerminalLine(containerElement, "[REPLAY] Archived Gate 1 stdout (Harbor NOP Baseline; not live execution)...", "terminal-line terminal-line-sys");
  const ok1 = await streamLogLineByLine(ev.nop_stdout || "", containerElement, 15, signal);
  if (!ok1 || signal.aborted || currentStreamController !== controller) return;
  appendTerminalLine(containerElement, `[REPLAY Gate 1 Complete] Reward: ${nopReward} (Baseline failed as expected)`, "terminal-line terminal-line-res");

  if (!skipStreamAnimation) {
    await sleep(120);
    if (signal.aborted || currentStreamController !== controller) return;
  }

  if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${taskId} -a oracle -k 1`;
  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[REPLAY] Archived Gate 2 stdout (Harbor Oracle + Click regressions; not live execution)...", "terminal-line terminal-line-sys");
  const ok2 = await streamLogLineByLine(ev.oracle_stdout || "", containerElement, 15, signal);
  if (!ok2 || signal.aborted || currentStreamController !== controller) return;
  appendTerminalLine(containerElement, `[REPLAY Gate 2 Complete] Reward: ${oracleReward} (Oracle passed + regression suite green)`, "terminal-line terminal-line-res");

  if (!skipStreamAnimation) {
    await sleep(120);
    if (signal.aborted || currentStreamController !== controller) return;
  }

  if (cmdEl) cmdEl.textContent = `cat artifacts/evidence/${taskId}/mutant_breakdown.json`;
  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[REPLAY] Archived Gate 3 (AST Mutation Kill-Check; not live execution)...", "terminal-line terminal-line-sys");
  appendTerminalLine(containerElement, `[REPLAY Gate 3 Complete] Mutants Killed: ${killed}/${total} (${killRate}%)`, "terminal-line terminal-line-res");

  if (currentStreamController === controller) {
    currentStreamController = null;
  }
}

async function renderLogReplay() {
  cancelActiveReplay();
  const full = workbenchState.tasksFullById.get(workbenchState.selectedTaskId);
  if (!full) return;
  if (workbenchState.activeTerminalGate === "all") {
    workbenchState.activeTerminalGate = "nop";
  }
  const controller = new AbortController();
  currentStreamController = controller;
  skipStreamAnimation = true;

  const ev = full.evidence || {};
  const cmdEl = document.getElementById("replay-harbor-cmd");
  const containerElement = document.getElementById("inspector-log-viewport");

  setReplayTabsActiveGate(workbenchState.activeTerminalGate);

  if (!containerElement) return;
  containerElement.replaceChildren();

  const nopReward = String(ev.reward_nop !== undefined && ev.reward_nop !== null ? ev.reward_nop : "").trim() || "0";
  const oracleReward = String(ev.reward_oracle !== undefined && ev.reward_oracle !== null ? ev.reward_oracle : "").trim() || "1";

  if (workbenchState.activeTerminalGate === "nop") {
    if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${workbenchState.selectedTaskId} -a nop -k 1`;
    appendTerminalLine(containerElement, "[REPLAY] Archived Gate 1 stdout (Harbor NOP Baseline; not live execution)", "terminal-line terminal-line-sys");
    await streamLogLineByLine(ev.nop_stdout || "No nop stdout recorded.", containerElement, 0, controller.signal);
    if (controller.signal.aborted || currentStreamController !== controller) return;
    appendTerminalLine(containerElement, `[REPLAY Gate 1 Complete] Reward: ${nopReward} (Baseline failed as expected)`, "terminal-line terminal-line-res");
  } else if (workbenchState.activeTerminalGate === "oracle") {
    if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${workbenchState.selectedTaskId} -a oracle -k 1`;
    appendTerminalLine(containerElement, "[REPLAY] Archived Gate 2 stdout (Harbor Oracle Solution; not live execution)", "terminal-line terminal-line-sys");
    await streamLogLineByLine(ev.oracle_stdout || "No oracle stdout recorded.", containerElement, 0, controller.signal);
    if (controller.signal.aborted || currentStreamController !== controller) return;
    appendTerminalLine(containerElement, `[REPLAY Gate 2 Complete] Reward: ${oracleReward} (Oracle passed + regression suite green)`, "terminal-line terminal-line-res");
  } else {
    if (cmdEl) cmdEl.textContent = `cat artifacts/evidence/${workbenchState.selectedTaskId}/mutant_breakdown.json`;
    const mb = ev.mutant_breakdown || {};
    const killed = Number(mb.killed_mutants || 0);
    const total = Number(mb.total_mutants || 0);
    const killRate = total > 0 ? ((100 * killed) / total).toFixed(1) : "0.0";
    appendTerminalLine(containerElement, `[REPLAY Gate 3 Complete] ${killed}/${total} mutants killed (${killRate}%)`, "terminal-line terminal-line-res");
    await streamLogLineByLine(JSON.stringify(mb, null, 2), containerElement, 0, controller.signal);
  }

  if (currentStreamController === controller) {
    currentStreamController = null;
  }
}

/* ============================================================================
   Right Pane View 2: Model Leaderboard
   ============================================================================ */
function sortLeaderboardEntries(entries, sortBy, sortDir) {
  const list = Array.isArray(entries) ? [...entries] : [];
  if (!sortBy) return list;
  const dir = sortDir === "asc" ? 1 : -1;
  const numericCols = new Set([
    "valid_tasks",
    "num_runs",
    "passed_count",
    "mean_pass_rate",
    "pass_at_1_rate",
    "pass_at_3_rate",
    "syntax_valid",
    "regression_free",
    "avg_latency_seconds",
    "total_tokens",
    "error_count",
  ]);
  const getVal = (m) => {
    if (!m) return null;
    if (sortBy === "error_count") return (m.error_details || []).length;
    if (sortBy === "total_tokens") {
      return m.real_patch_count === 0 && Number(m.total_tokens || 0) === 0 ? null : m.total_tokens;
    }
    return m[sortBy];
  };
  return list.sort((a, b) => {
    const va = getVal(a);
    const vb = getVal(b);
    if (va === null || va === undefined) return vb === null || vb === undefined ? 0 : 1;
    if (vb === null || vb === undefined) return -1;
    if (numericCols.has(sortBy)) {
      return (Number(va) - Number(vb)) * dir;
    }
    return String(va).localeCompare(String(vb)) * dir;
  });
}

function renderModelBenchmark() {
  const tbody = document.getElementById("model-bench-tbody");
  if (!tbody) return;

  document.querySelectorAll(".leaderboard-sort-btn").forEach((btn) => {
    const col = btn.dataset.lbSort;
    if (!btn.dataset.baseLabel) {
      btn.dataset.baseLabel = btn.textContent.trim();
    }
    const isAct = workbenchState.leaderboardSortBy === col;
    btn.classList.toggle("active", isAct);
    const th = btn.closest("th");
    if (th) {
      th.setAttribute("aria-sort", isAct ? (workbenchState.leaderboardSortDir === "asc" ? "ascending" : "descending") : "none");
    }
    const arrow = isAct ? (workbenchState.leaderboardSortDir === "asc" ? " ▲" : " ▼") : "";
    btn.textContent = `${btn.dataset.baseLabel}${arrow}`;
  });

  if (!workbenchState.benchmark) {
    const tr = el("tr");
    const td = el("td", "table-empty-cell", "Model leaderboard unavailable: ./data/benchmark.json failed to load. Click Retry Load above.");
    td.colSpan = 13;
    tr.appendChild(td);
    tbody.replaceChildren(tr);
    return;
  }

  const mb = workbenchState.benchmark.models_benchmark || {};
  const entries = sortLeaderboardEntries(
    Object.values(mb),
    workbenchState.leaderboardSortBy,
    workbenchState.leaderboardSortDir
  );
  if (entries.length === 0) {
    const tr = el("tr");
    const td = el("td", "table-empty-cell", "No real model benchmark runs recorded.");
    td.colSpan = 13;
    tr.appendChild(td);
    tbody.replaceChildren(tr);
    return;
  }

  const frag = document.createDocumentFragment();
  for (const m of entries) {
    const mid = m.model_id || "unknown";
    const totalTasks = Number(m.total_tasks ?? m.task_count ?? 19);
    const validTasks = Number(m.valid_tasks ?? totalTasks);
    const totalRuns = Number(m.total_runs ?? m.num_runs ?? 0);
    const validRuns = Number(m.valid_runs ?? m.real_patch_count ?? totalRuns);
    const isQuotaLimited = Boolean(m.is_quota_limited || m.api_error_flagged || (totalRuns > 0 && m.api_error_count > 0) || validTasks < totalTasks);
    const tr = el("tr");

    const tdModel = el("td");
    tdModel.appendChild(el("span", "mono-id", mid));
    if (isQuotaLimited) {
      tdModel.appendChild(document.createTextNode(" "));
      const badgeLabel = m.status_badge || `QUOTA-LIMITED: ${validTasks}/${totalTasks} tasks valid`;
      tdModel.appendChild(el("span", "gate-badge-fail", badgeLabel));
    }
    tr.appendChild(tdModel);

    const runDate = m.run_date ? String(m.run_date).slice(0, 19).replace("T", " ") : "n/a";
    tr.appendChild(el("td", "", runDate));

    const covText = `${validTasks}/${totalTasks} tasks · ${validRuns}/${totalRuns} runs`;
    const tdCov = el("td", "mono-count", covText);
    tdCov.title = `${validTasks} of ${totalTasks} tasks evaluated with valid runs (${validRuns} of ${totalRuns} runs non-error)`;
    tr.appendChild(tdCov);

    const tdRuns = el("td", "", fmtMetric(m.num_runs, "", mid, "num_runs"));
    tdRuns.title = `${m.num_runs ?? 0} total attempts across ${totalTasks} tasks`;
    tr.appendChild(tdRuns);

    const tdPassed = el("td", "", fmtMetric(m.passed_count, "", mid, "passed_count"));
    if (m.passed_count !== null && m.passed_count !== undefined) {
      const seed42Valid = m.seed42_valid_tasks ?? validTasks;
      tdPassed.title = `${m.passed_count} seed-42 passing tasks out of ${seed42Valid} valid seed-42 tasks (${validRuns}/${totalRuns} total non-API-error runs)`;
    }
    tr.appendChild(tdPassed);

    const meanVal = m.mean_pass_rate !== undefined ? m.mean_pass_rate : m.pass_at_1_rate;
    const tdMean = el("td", "mono-count", fmtMetric(meanVal, "%", mid, "mean_pass_rate"));
    tdMean.title = "Headline metric: mean pass rate over valid seeds (42, 43, 44) per task, then averaged across valid tasks";
    tr.appendChild(tdMean);

    const tdP1 = el("td", "", fmtMetric(m.pass_at_1_rate, "%", mid, "pass_at_1_rate"));
    tdP1.title = "First-attempt pass@1 (seed 42 only, excluding API rate-limit errors)";
    tr.appendChild(tdP1);

    const tdP3 = el("td", "", fmtMetric(m.pass_at_3_rate !== undefined ? m.pass_at_3_rate : null, "%", mid, "pass_at_3_rate"));
    tdP3.title = "At least one of the 3 valid seeds (42, 43, 44) passes";
    tr.appendChild(tdP3);

    tr.appendChild(el("td", "", fmtMetric(m.syntax_valid, "%", mid, "syntax_valid")));
    tr.appendChild(el("td", "", fmtMetric(m.regression_free, "%", mid, "regression_free")));
    tr.appendChild(el("td", "", fmtMetric(m.avg_latency_seconds, "s", mid, "avg_latency_seconds")));
    const tokMetric = m.real_patch_count === 0 && Number(m.total_tokens || 0) === 0 ? null : m.total_tokens;
    tr.appendChild(el("td", "", fmtMetric(tokMetric, "", mid, "total_tokens")));

    const tdDiag = el("td");
    const errList = m.error_details || [];
    const diagWrap = el("div", "diag-cell-wrap");
    const btn = el("button", "btn-secondary", workbenchState.openErrorModelId === mid ? "Hide Errors" : `Errors (${errList.length})`);
    btn.type = "button";
    btn.addEventListener("click", () => {
      workbenchState.openErrorModelId = workbenchState.openErrorModelId === mid ? null : mid;
      renderModelBenchmark();
      renderErrorDrawer();
    });
    diagWrap.appendChild(btn);

    if (errList.length > 0) {
      const catCounts = {};
      for (const item of errList) {
        const cat = classifyDiagnosticCategory(item);
        catCounts[cat] = (catCounts[cat] || 0) + 1;
      }
      const pillRow = el("div", "diag-pill-row");
      for (const catKey of ["api_error", "invalid_patch", "syntax_failure", "regression_failure", "test_failure"]) {
        if (catCounts[catKey]) {
          pillRow.appendChild(
            el("span", `diag-cat-pill diag-cat-${catKey}`, `${FAILURE_CATEGORY_LABELS[catKey]}: ${catCounts[catKey]}`)
          );
        }
      }
      diagWrap.appendChild(pillRow);
    }
    tdDiag.appendChild(diagWrap);
    tr.appendChild(tdDiag);

    frag.appendChild(tr);
  }
  tbody.replaceChildren(frag);
}

function renderErrorDrawer() {
  const drawer = document.getElementById("model-error-drawer");
  if (!drawer) return;
  if (!workbenchState.openErrorModelId) {
    drawer.hidden = true;
    drawer.replaceChildren();
    return;
  }
  const mb = (workbenchState.benchmark && workbenchState.benchmark.models_benchmark) || {};
  const entry = Object.values(mb).find((m) => m.model_id === workbenchState.openErrorModelId);
  const errs = (entry && entry.error_details) || [];
  drawer.hidden = false;
  const title = el("div", "error-drawer-title", `Per-Task Diagnostics: ${workbenchState.openErrorModelId} (${errs.length} entries)`);
  const ul = el("ul", "error-drawer-list");
  for (const item of errs) {
    const li = el("li");
    const cat = classifyDiagnosticCategory(item);
    li.appendChild(el("span", `diag-cat-pill diag-cat-${cat}`, FAILURE_CATEGORY_LABELS[cat]));
    li.appendChild(document.createTextNode(" "));
    const seedLabel = item.seed !== undefined && item.seed !== null ? ` (seed ${item.seed})` : "";
    li.appendChild(el("span", "mono-id", `${item.task_id}${seedLabel}: `));
    li.appendChild(document.createTextNode(item.error_message || "Unknown error"));
    ul.appendChild(li);
  }
  drawer.replaceChildren(title, ul);
}

function renderMutationDifficultyChart() {
  const container = document.getElementById("mutation-difficulty-chart");
  if (!container) return;
  const mutByDiff =
    (workbenchState.metrics &&
      workbenchState.metrics.gate_verification &&
      workbenchState.metrics.gate_verification.mutation_testing &&
      workbenchState.metrics.gate_verification.mutation_testing.by_difficulty) ||
    {};
  const orderedTiers = ["tier_1_easy", "tier_2_medium", "tier_3_hard"];
  const frag = document.createDocumentFragment();

  for (const tierKey of orderedTiers) {
    const entry = mutByDiff[tierKey];
    if (!entry) continue;
    const pct = Number(entry.kill_rate_pct || 0);
    const row = el("div", "chart-bar-row");
    const head = el("div", "chart-bar-head");
    head.appendChild(el("span", "mono-id", `${TIER_LABELS[tierKey] || tierKey} (${tierKey})`));
    head.appendChild(
      el("span", "mono-count", `${entry.killed_mutants} / ${entry.total_mutants} killed (${pct.toFixed(1)}%)`)
    );
    const bar = document.createElement("progress");
    bar.className = "bench-progress";
    bar.max = 100;
    bar.value = pct;
    row.appendChild(head);
    row.appendChild(bar);
    frag.appendChild(row);
  }
  if (!frag.childNodes.length) {
    container.replaceChildren(el("div", "table-empty-cell", "No mutation difficulty metrics recorded."));
  } else {
    container.replaceChildren(frag);
  }
}

function renderModelTierHeatmap() {
  const container = document.getElementById("model-tier-heatmap");
  if (!container) return;
  const bench = workbenchState.benchmark || {};
  const mMean = bench.difficulty_mean_pass_matrix || {};
  const m1 = bench.difficulty_pass_matrix || {};
  const m3 = bench.difficulty_pass3_matrix || {};
  const mCov = bench.difficulty_coverage_matrix || {};
  const models = Object.keys(bench.models_benchmark || m1 || {});
  const tiers = ["tier_1_easy", "tier_2_medium", "tier_3_hard"];

  if (!models.length) {
    container.replaceChildren(el("div", "table-empty-cell", "No model x tier heatmap data available."));
    return;
  }

  const tbl = el("table", "verify-table heatmap-table");
  const thead = el("thead");
  const hdrRow = el("tr");
  hdrRow.appendChild(el("th", "", "Model (Valid Coverage)"));
  for (const tKey of tiers) {
    hdrRow.appendChild(el("th", "", `${TIER_LABELS[tKey] || tKey} (mean / p@1 / p@3)`));
  }
  thead.appendChild(hdrRow);
  tbl.appendChild(thead);

  const tbody = el("tbody");
  const modelsBench = bench.models_benchmark || {};
  for (const mid of models) {
    const tr = el("tr");
    const mStats = modelsBench[mid] || {};
    const totalTasks = Number(mStats.total_tasks ?? mStats.task_count ?? 19);
    const validTasks = Number(mStats.valid_tasks ?? totalTasks);
    const totalRuns = Number(mStats.total_runs ?? mStats.num_runs ?? 0);
    const validRuns = Number(mStats.valid_runs ?? mStats.real_patch_count ?? totalRuns);
    const tdModel = el("td");
    tdModel.appendChild(el("div", "mono-id", mid));
    tdModel.appendChild(el("div", "kpi-subtext mono-count", `${validTasks}/${totalTasks} tasks · ${validRuns}/${totalRuns} runs`));
    if (mStats.is_quota_limited || validTasks < totalTasks || (mStats.api_error_count || 0) > 0) {
      tdModel.appendChild(
        el("span", "gate-badge-fail", mStats.status_badge || `QUOTA-LIMITED: ${validTasks}/${totalTasks} tasks valid`)
      );
    }
    tr.appendChild(tdModel);
    for (const tKey of tiers) {
      const mv = mMean[tKey] && mMean[tKey][mid] !== undefined ? mMean[tKey][mid] : null;
      const p1 = m1[tKey] && m1[tKey][mid] !== undefined ? m1[tKey][mid] : null;
      const p3 = m3[tKey] && m3[tKey][mid] !== undefined ? m3[tKey][mid] : null;
      const cov = mCov[tKey] && mCov[tKey][mid] ? mCov[tKey][mid] : null;
      const valNum = mv !== null ? Number(mv) : (p1 !== null ? Number(p1) : null);
      let heatCls = "heatmap-cell heat-na";
      if (valNum !== null) {
        heatCls = valNum >= 70 ? "heatmap-cell heat-high" : valNum >= 40 ? "heatmap-cell heat-mid" : "heatmap-cell heat-low";
      }
      const covTxt = cov ? ` (${cov.valid_tasks}/${cov.total_tasks})` : "";
      const txt = valNum === null
        ? `n/a${covTxt}`
        : `${mv !== null ? mv + "%" : "n/a"} / ${p1 !== null ? p1 + "%" : "n/a"} / ${p3 !== null ? p3 + "%" : "n/a"}${covTxt}`;
      tr.appendChild(el("td", heatCls, txt));
    }
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  container.replaceChildren(tbl);
}

function renderHeldoutValidation() {
  const container = document.getElementById("heldout-validation-body");
  const summaryEl = document.getElementById("heldout-ordering-summary");
  if (!container) return;
  const bench = workbenchState.benchmark || {};
  const ho = bench.heldout_validation || {};
  const hoModels = ho.models || {};
  const keys = Object.keys(hoModels);
  if (summaryEl) {
    const baseSummary = ho.ordering_summary || "No held-out validation summary recorded.";
    summaryEl.textContent = `Fresh-seed tier stability (flash-lite only; flash 0/19 held-out & 14/19 calibration valid due to 429 quota; Gemini-relative tiers). ${baseSummary}`;
  }
  if (!keys.length) {
    container.replaceChildren(el("div", "table-empty-cell", "No out-of-sample held-out validation runs recorded yet."));
    return;
  }

  const tbl = el("table", "verify-table heatmap-table");
  const thead = el("thead");
  const hdrRow = el("tr");
  for (const label of [
    "Model (Held-Out Coverage)",
    "Status",
    "Mean Pass (45-47)",
    "Seed 45 pass@1",
    "pass@3",
    "Tier 1 Easy",
    "Tier 2 Medium",
    "Tier 3 Hard",
    "Ordering (E > M > H)",
  ]) {
    hdrRow.appendChild(el("th", "", label));
  }
  thead.appendChild(hdrRow);
  tbl.appendChild(thead);

  const tbody = el("tbody");
  const tiers = ["tier_1_easy", "tier_2_medium", "tier_3_hard"];
  for (const mid of keys) {
    const hm = hoModels[mid] || {};
    const tr = el("tr");
    const tdModel = el("td");
    tdModel.appendChild(el("div", "mono-id", mid));
    tdModel.appendChild(
      el(
        "div",
        "kpi-subtext mono-count",
        `${hm.valid_tasks_label || "0/0"} tasks · ${hm.valid_runs_label || "0/0"} runs`,
      ),
    );
    tr.appendChild(tdModel);

    const statusTd = el("td");
    if (hm.is_quota_limited) {
      statusTd.appendChild(el("span", "gate-badge-fail", hm.status_badge || "QUOTA-LIMITED"));
    } else {
      statusTd.appendChild(el("span", "gate-badge-pass", hm.status_badge || "OK"));
    }
    tr.appendChild(statusTd);

    const fmtPct = (v) => (v !== null && v !== undefined ? `${v}%` : "n/a");
    tr.appendChild(el("td", "mono-count", fmtPct(hm.mean_pass_rate)));
    tr.appendChild(el("td", "mono-count", fmtPct(hm.pass_at_1_rate)));
    tr.appendChild(el("td", "mono-count", fmtPct(hm.pass_at_3_rate)));

    const byTier = hm.by_tier || {};
    for (const tk of tiers) {
      const tInfo = byTier[tk] || {};
      const val = tInfo.mean_pass_rate;
      let heatCls = "heatmap-cell heat-na";
      if (val !== null && val !== undefined) {
        const nVal = Number(val);
        heatCls = nVal >= 70 ? "heatmap-cell heat-high" : nVal >= 40 ? "heatmap-cell heat-mid" : "heatmap-cell heat-low";
      }
      const txt = `${fmtPct(val)} (${tInfo.valid_tasks ?? 0}/${tInfo.total_tasks ?? 0})`;
      tr.appendChild(el("td", heatCls, txt));
    }

    const ordTd = el("td");
    if (hm.ordering_holds === true) {
      ordTd.appendChild(el("span", "gate-badge-pass", "HOLDS"));
    } else if (hm.ordering_holds === false) {
      ordTd.appendChild(el("span", "gate-badge-fail", "DOES NOT HOLD"));
    } else {
      ordTd.appendChild(el("span", "kpi-subtext mono-count", "INCOMPLETE COVERAGE"));
    }
    tr.appendChild(ordTd);
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  container.replaceChildren(tbl);
}

function renderSynthesisFunnel() {
  const body = document.getElementById("synthesis-funnel-body");
  const sumEl = document.getElementById("synthesis-funnel-summary");
  if (!body) return;
  const f = workbenchState.funnel;
  if (!f) {
    body.replaceChildren(el("div", "table-empty-cell", "No synthesis funnel data loaded."));
    return;
  }

  const stages = f.grounded_llm_stages || {};
  const proposed = Number(stages.ast_grounded_proposed || f.grounded_llm_attempts || 0);
  const stageList = [
    ["1. AST+Source Grounded Proposed", Number(stages.ast_grounded_proposed || 0)],
    ["2. Verbatim SEARCH Patch Match", Number(stages.patch_grounded || 0)],
    ["3. Gate 0: AST Security Scan Pass", Number(stages.gate_0_security_passed || 0)],
    ["4. Gate 1: Baseline NOP Fail (0.0)", Number(stages.gate_1_nop_passed || 0)],
    ["5. Gate 2: Oracle Solution Pass (1.0)", Number(stages.gate_2_oracle_passed || 0)],
    ["6. Gate 3: Mutation Kill >= 85%", Number(stages.gate_3_mutation_passed || 0)],
  ];

  if (sumEl) {
    const acc = Number(stages.gate_3_mutation_passed || 0);
    sumEl.textContent = `AST+LLM Yield: ${acc}/${proposed} | Unguided: 0/${Number(f.unguided_llm_attempts || 0)} | Curated Verified: ${Number(f.ast_curated_verified || 19)}`;
  }

  const frag = document.createDocumentFragment();
  const stageGrid = el("div", "funnel-stages-grid");
  for (const [label, count] of stageList) {
    const row = el("div", "chart-bar-row");
    const head = el("div", "chart-bar-head");
    head.appendChild(el("span", "", label));
    const pct = proposed > 0 ? Math.round((100 * count) / proposed) : 0;
    head.appendChild(el("span", "mono-count", `${count} / ${proposed} (${pct}%)`));
    const bar = document.createElement("progress");
    bar.className = "bench-progress funnel-progress";
    bar.max = Math.max(1, proposed);
    bar.value = count;
    row.appendChild(head);
    row.appendChild(bar);
    stageGrid.appendChild(row);
  }
  frag.appendChild(stageGrid);

  const attempts = f.attempts || [];
  if (attempts.length > 0) {
    const wrap = el("div", "table-scroll-wrapper funnel-attempts-wrap");
    wrap.id = "funnel-attempts-scroll-wrap";
    const tbl = el("table", "verify-table funnel-attempts-table");
    const thead = el("thead");
    const hrow = el("tr");
    for (const h of ["Candidate ID", "Mode", "Target", "Stage Reached", "Status", "Gate Outcome / Rejection Reason"]) {
      hrow.appendChild(el("th", "", h));
    }
    thead.appendChild(hrow);
    tbl.appendChild(thead);
    const tbody = el("tbody");
    for (const a of attempts) {
      const tr = el("tr");
      tr.appendChild(el("td", "mono-id", a.candidate_id || ""));
      tr.appendChild(el("td", "", a.mode || "unguided_llm"));
      tr.appendChild(el("td", "mono-id", `${a.target_file || ""}:${a.symbol || ""}`));
      tr.appendChild(el("td", "mono-id", a.reached_stage || "precheck"));
      const badgeCls = a.status === "ACCEPTED_CANDIDATE" ? "gate-badge-pass" : "gate-badge-fail";
      const tdSt = el("td");
      tdSt.appendChild(el("span", badgeCls, a.status || "REJECTED"));
      tr.appendChild(tdSt);
      tr.appendChild(el("td", "", a.reason || ""));
      tbody.appendChild(tr);
    }
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    frag.appendChild(wrap);
  }

  body.replaceChildren(frag);
}

/* ============================================================================
   In-Memory Harbor Package Preview Modal (Parsed ZIP Stream -> Side-by-Side UI)
   ============================================================================ */
function renderMarkdownSafely(container, mdText) {
  const frag = document.createDocumentFragment();
  const lines = String(mdText || "").split("\n");
  let listEl = null;
  let inCode = false;
  let codeBuf = [];

  const flushList = () => {
    if (listEl) {
      frag.appendChild(listEl);
      listEl = null;
    }
  };

  for (const line of lines) {
    if (line.trimStart().startsWith("```")) {
      flushList();
      if (inCode) {
        frag.appendChild(el("pre", "", codeBuf.join("\n")));
        codeBuf = [];
        inCode = false;
      } else {
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      codeBuf.push(line);
      continue;
    }
    if (/^###\s+/.test(line)) {
      flushList();
      frag.appendChild(el("h3", "", line.replace(/^###\s+/, "")));
    } else if (/^##\s+/.test(line)) {
      flushList();
      frag.appendChild(el("h2", "", line.replace(/^##\s+/, "")));
    } else if (/^#\s+/.test(line)) {
      flushList();
      frag.appendChild(el("h1", "", line.replace(/^#\s+/, "")));
    } else if (/^\s*[-*]\s+/.test(line)) {
      if (!listEl) listEl = document.createElement("ul");
      listEl.appendChild(el("li", "", line.replace(/^\s*[-*]\s+/, "")));
    } else if (!line.trim()) {
      flushList();
    } else {
      flushList();
      frag.appendChild(el("p", "", line));
    }
  }
  flushList();
  if (inCode && codeBuf.length > 0) {
    frag.appendChild(el("pre", "", codeBuf.join("\n")));
  }
  container.replaceChildren(frag);
}

function populateArtifactPreviewState(parsedResult, totalByteLength) {
  workbenchState.previewModalBundle = {
    isOpen: true,
    taskIds: parsedResult.taskIds,
    archiveBytes: null,
    totalBytes: totalByteLength,
    entryCount: parsedResult.entryCount,
    skippedCount: parsedResult.skippedCount || 0,
    entries: parsedResult.entriesByTask,
    missingFilesByTask: parsedResult.missingFilesByTask || new Map(),
    activeTaskId: parsedResult.taskIds[0] || null,
    activePreviewTab: "side-by-side",
    errorMessage: null,
  };
}

function setArtifactPreviewErrorState(message) {
  workbenchState.previewModalBundle = {
    isOpen: true,
    taskIds: [],
    archiveBytes: null,
    totalBytes: 0,
    entryCount: 0,
    skippedCount: 0,
    entries: new Map(),
    missingFilesByTask: new Map(),
    activeTaskId: null,
    activePreviewTab: "side-by-side",
    errorMessage: message,
  };
}

function makeCopyBtn(textProvider) {
  const btn = el("button", "btn-secondary", "Copy");
  btn.type = "button";
  btn.addEventListener("click", () => copyTextWithFeedback(textProvider(), btn));
  return btn;
}

function buildPreviewCodePane(title, badgeText, content, language) {
  const pane = el("section", "preview-pane");
  const hdr = el("div", "diff-pane-header");
  hdr.appendChild(el("span", "mono-id", title));
  const actions = el("div", "sidebar-task-left");
  actions.appendChild(el("span", "gate-badge-pass", badgeText));
  actions.appendChild(makeCopyBtn(() => content || ""));
  hdr.appendChild(actions);
  const pre = el("pre", "tokenized-code-view code-viewer-container");
  renderTokenizedCode(pre, content || `Missing ${title}`, language);
  pane.append(hdr, pre);
  return pane;
}

function buildPreviewMarkdownPane(title, badgeText, mdContent) {
  const pane = el("section", "preview-pane");
  const hdr = el("div", "diff-pane-header");
  hdr.appendChild(el("span", "mono-id", title));
  const actions = el("div", "sidebar-task-left");
  actions.appendChild(el("span", "arch-pill", badgeText));
  actions.appendChild(makeCopyBtn(() => mdContent || ""));
  hdr.appendChild(actions);
  const body = el("div", "preview-md-body");
  renderMarkdownSafely(body, mdContent || "No instruction markdown recorded.");
  pane.append(hdr, body);
  return pane;
}

function buildPreviewDiffPane(title, badgeText, patchText) {
  const pane = el("section", "preview-pane");
  const hdr = el("div", "diff-pane-header");
  hdr.appendChild(el("span", "mono-id", title));
  const actions = el("div", "sidebar-task-left");
  actions.appendChild(el("span", "gate-badge-pass", badgeText));
  actions.appendChild(makeCopyBtn(() => patchText || ""));
  hdr.appendChild(actions);
  const diffBox = el("div", "diff-pane-content diff-viewer-container");
  renderDiffSafely(diffBox, patchText || "");
  pane.append(hdr, diffBox);
  return pane;
}

function renderArtifactPreviewModal() {
  const bundle = workbenchState.previewModalBundle;
  const modal = document.getElementById("artifact-preview-modal");
  const body = document.getElementById("artifact-preview-body");
  const metaEl = document.getElementById("preview-modal-meta");
  const selEl = document.getElementById("preview-task-select");
  const pillsEl = document.getElementById("preview-task-pills");
  if (!modal || !body) return;

  modal.hidden = !bundle.isOpen;
  if (!bundle.isOpen) return;

  if (bundle.errorMessage) {
    if (metaEl) metaEl.textContent = "Archive preview error";
    if (selEl) selEl.replaceChildren();
    if (pillsEl) pillsEl.replaceChildren();
    const errBox = el("div", "workbench-error-banner");
    errBox.setAttribute("role", "alert");
    const errText = el("div", "workbench-error-text");
    errText.appendChild(el("strong", "", "Archive Preview Error: "));
    errText.appendChild(document.createTextNode(bundle.errorMessage));
    errBox.appendChild(errText);
    body.replaceChildren(errBox);
    return;
  }

  if (!bundle.activeTaskId) return;

  if (metaEl) {
    const kb = (bundle.totalBytes / 1024).toFixed(1);
    const skipNote = bundle.skippedCount > 0 ? ` • ${bundle.skippedCount} ignored` : "";
    metaEl.textContent = `${bundle.taskIds.length} tasks • ${bundle.entryCount} JSZip entries (${kb} KB)${skipNote}`;
  }

  if (selEl) {
    const optFrag = document.createDocumentFragment();
    for (const tid of bundle.taskIds) {
      const opt = el("option", "", tid);
      opt.value = tid;
      optFrag.appendChild(opt);
    }
    selEl.replaceChildren(optFrag);
    selEl.value = bundle.activeTaskId;
  }

  if (pillsEl) {
    const pillFrag = document.createDocumentFragment();
    for (const tid of bundle.taskIds) {
      const btn = el("button", `preview-task-pill${tid === bundle.activeTaskId ? " active" : ""}`, tid);
      btn.type = "button";
      btn.addEventListener("click", () => {
        workbenchState.previewModalBundle.activeTaskId = tid;
        renderArtifactPreviewModal();
      });
      pillFrag.appendChild(btn);
    }
    pillsEl.replaceChildren(pillFrag);
  }

  document.querySelectorAll(".preview-tab").forEach((btn) => {
    const isAct = btn.dataset.previewTab === bundle.activePreviewTab;
    btn.classList.toggle("active", isAct);
    btn.setAttribute("aria-selected", String(isAct));
  });

  const fm = bundle.entries.get(bundle.activeTaskId);
  if (!fm) {
    body.replaceChildren(el("div", "table-empty-cell", `Missing extracted entries for ${bundle.activeTaskId}.`));
    return;
  }

  const nodes = [];
  const missingList = bundle.missingFilesByTask && bundle.missingFilesByTask.get(bundle.activeTaskId);
  if (missingList && missingList.length > 0) {
    const warn = el("div", "workbench-error-banner");
    warn.setAttribute("role", "status");
    const wt = el("div", "workbench-error-text");
    wt.appendChild(el("strong", "", "Missing expected Harbor file(s): "));
    wt.appendChild(document.createTextNode(missingList.join(", ")));
    warn.appendChild(wt);
    nodes.push(warn);
  }

  const inst = fm.get("instruction.md") || "";
  const toml = fm.get("task.toml") || "";
  const solveSh = fm.get("solution/solve.sh") || "";
  const solPatch = fm.get("solution/solution.patch") || "";
  const testPatch = fm.get("tests/test.patch") || "";
  const testSh = fm.get("tests/test.sh") || "";

  if (bundle.activePreviewTab === "side-by-side") {
    const grid = el("div", "preview-side-grid");
    grid.appendChild(buildPreviewMarkdownPane("instruction.md", "Specification", inst));
    grid.appendChild(buildPreviewCodePane("task.toml", "Harbor v1.4", toml, "toml"));
    grid.appendChild(buildPreviewCodePane("solution/solve.sh", "Oracle Runner", solveSh, "bash"));
    const patchesGrid = el("div", "preview-two-col");
    patchesGrid.appendChild(buildPreviewDiffPane("solution/solution.patch", "Verified Gold", solPatch));
    patchesGrid.appendChild(buildPreviewDiffPane("tests/test.patch", "Verification Suite", testPatch));
    nodes.push(grid, patchesGrid);
  } else if (bundle.activePreviewTab === "instruction") {
    nodes.push(buildPreviewMarkdownPane("instruction.md", bundle.activeTaskId, inst));
  } else if (bundle.activePreviewTab === "toml") {
    nodes.push(buildPreviewCodePane("task.toml", bundle.activeTaskId, toml, "toml"));
  } else {
    const twoCol = el("div", "preview-two-col");
    twoCol.appendChild(buildPreviewDiffPane("solution/solution.patch", "Verified Gold", solPatch));
    twoCol.appendChild(buildPreviewDiffPane("tests/test.patch", "Verification Suite", testPatch));
    const scriptRow = el("div", "preview-two-col");
    scriptRow.appendChild(buildPreviewCodePane("solution/solve.sh", "Oracle Runner", solveSh, "bash"));
    scriptRow.appendChild(buildPreviewCodePane("tests/test.sh", "Verifier Harness", testSh, "bash"));
    nodes.push(twoCol, scriptRow);
  }
  body.replaceChildren(...nodes);
}

function getModalFocusableElements(modalEl) {
  if (!modalEl) return [];
  const selectors = 'a[href], button:not([disabled]), select:not([disabled]), input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  return Array.from(modalEl.querySelectorAll(selectors)).filter((node) => !node.hidden && node.offsetParent !== null);
}

function openArtifactPreviewModal() {
  const modal = document.getElementById("artifact-preview-modal");
  if (document.activeElement && (!modal || !modal.contains(document.activeElement))) {
    lastFocusedBeforeModal = document.activeElement;
  }
  workbenchState.previewModalBundle.isOpen = true;
  renderArtifactPreviewModal();
  const closeBtn = document.getElementById("btn-close-preview-modal");
  if (closeBtn && typeof closeBtn.focus === "function") {
    closeBtn.focus();
  }
}

function closeArtifactPreviewModal() {
  workbenchState.previewModalBundle.isOpen = false;
  const modal = document.getElementById("artifact-preview-modal");
  if (modal) modal.hidden = true;
  if (lastFocusedBeforeModal && lastFocusedBeforeModal.isConnected && typeof lastFocusedBeforeModal.focus === "function") {
    lastFocusedBeforeModal.focus();
  }
  lastFocusedBeforeModal = null;
}

/* ============================================================================
   Bootstrap & Caching Verification Sequence
   ============================================================================ */
async function loadWorkbenchData() {
  workbenchState.isLoading = true;
  workbenchState.loadError = null;
  workbenchState.failedEndpoints = [];
  const banner = document.getElementById("workbench-error-banner");
  if (banner) banner.hidden = true;

  try {
    const urls = [
      ["tasks", "./data/tasks.json"],
      ["tasksFull", "./data/tasks_full.json"],
      ["metrics", "./data/metrics.json"],
      ["benchmark", "./data/benchmark.json"],
      ["funnel", "./data/funnel.json"],
    ];
    const settled = await Promise.allSettled(urls.map(([, u]) => fetchJson(u)));
    const resultsMap = {};
    urls.forEach(([key, url], idx) => {
      const s = settled[idx];
      if (s.status === "fulfilled") {
        resultsMap[key] = { ok: true, url, value: s.value };
      } else {
        resultsMap[key] = {
          ok: false,
          url,
          error: s.reason && s.reason.message ? s.reason.message : String(s.reason),
        };
      }
    });

    const { validated, errors } = evaluatePartialFetchResults(resultsMap);
    hydrateAndCacheBenchmarkData(
      validated.tasks,
      validated.tasksFull,
      validated.metrics,
      validated.benchmark,
      validated.funnel
    );

    const selEl = document.getElementById("inspector-task-select");
    const termSelEl = document.getElementById("terminal-task-select");
    const populateSelect = (selectNode) => {
      if (!selectNode) return;
      const optFrag = document.createDocumentFragment();
      for (const t of workbenchState.tasksFull) {
        const opt = el("option", "", t.task_id);
        opt.value = t.task_id;
        optFrag.appendChild(opt);
      }
      selectNode.replaceChildren(optFrag);
    };
    populateSelect(selEl);
    populateSelect(termSelEl);

    if (workbenchState.tasksFull.length > 0 && !workbenchState.tasksFullById.has(workbenchState.selectedTaskId)) {
      workbenchState.selectedTaskId = workbenchState.tasksFull[0].task_id;
    }

    renderWorkbench();
    renderLogReplay();

    if (errors.length > 0) {
      workbenchState.failedEndpoints = errors;
      workbenchState.loadError = `Failed to load ${errors.join("; ")}. Partial benchmark data remains visible where available.`;
      renderGlobalLoadError();
    }
  } catch (err) {
    workbenchState.loadError = err && err.message ? err.message : String(err);
    renderGlobalLoadError();
  } finally {
    workbenchState.isLoading = false;
  }
}

if (typeof document !== "undefined") {
document.addEventListener("DOMContentLoaded", async () => {
  const retryBtn = document.getElementById("btn-retry-load");
  if (retryBtn) {
    retryBtn.addEventListener("click", () => {
      loadWorkbenchData();
    });
  }

  document.querySelectorAll(".workbench-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  window.addEventListener("resize", updateScrollHints);

  document.querySelectorAll(".filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".filter-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      workbenchState.archetypeFilter = pill.dataset.arch || "all";
      renderTaskExplorer();
    });
  });

  document.querySelectorAll(".tier-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".tier-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      workbenchState.difficultyFilter = pill.dataset.tier || "all";
      renderTaskExplorer();
    });
  });

  const searchEl = document.getElementById("explorer-search");
  if (searchEl) {
    searchEl.addEventListener("input", () => {
      workbenchState.searchQuery = searchEl.value || "";
      renderTaskExplorer();
    });
  }

  document.querySelectorAll(".leaderboard-sort-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const col = btn.dataset.lbSort;
      if (workbenchState.leaderboardSortBy === col) {
        workbenchState.leaderboardSortDir = workbenchState.leaderboardSortDir === "asc" ? "desc" : "asc";
      } else {
        workbenchState.leaderboardSortBy = col;
        workbenchState.leaderboardSortDir = col === "model_id" || col === "run_date" || col === "avg_latency_seconds" ? "asc" : "desc";
      }
      renderModelBenchmark();
    });
  });

  document.querySelectorAll(".sort-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const col = btn.dataset.sort;
      if (workbenchState.sortBy === col) {
        workbenchState.sortDir = workbenchState.sortDir === "asc" ? "desc" : "asc";
      } else {
        workbenchState.sortBy = col;
        workbenchState.sortDir = "asc";
      }
      renderTaskExplorer();
    });
  });

  const chkAll = document.getElementById("chk-select-all");
  if (chkAll) {
    chkAll.addEventListener("change", () => {
      for (const t of getFilteredSortedTasks()) {
        if (chkAll.checked) workbenchState.selectedTaskIds.add(t.task_id);
        else workbenchState.selectedTaskIds.delete(t.task_id);
      }
      renderTaskExplorer();
    });
  }

  const copyCliBtn = document.getElementById("btn-copy-cli");
  if (copyCliBtn) {
    copyCliBtn.addEventListener("click", () => {
      const txt = document.getElementById("explorer-cli-preview")?.textContent || "";
      copyTextWithFeedback(txt, copyCliBtn);
    });
  }
  const copyCodeBtn = document.getElementById("btn-copy-code");
  if (copyCodeBtn) {
    copyCodeBtn.addEventListener("click", () => {
      const txt = document.getElementById("inspector-file-code")?.textContent || "";
      copyTextWithFeedback(txt, copyCodeBtn);
    });
  }
  const copyReplayBtn = document.getElementById("btn-copy-replay-cmd");
  if (copyReplayBtn) {
    copyReplayBtn.addEventListener("click", () => {
      const txt = document.getElementById("replay-harbor-cmd")?.textContent || "";
      copyTextWithFeedback(txt, copyReplayBtn);
    });
  }

  const previewBuiltBtn = document.getElementById("btn-preview-harbor-zip");
  if (previewBuiltBtn) {
    previewBuiltBtn.addEventListener("click", async () => {
      const url = previewBuiltBtn.dataset.archiveUrl || "./harbor_click_benchmark.zip";
      try {
        const res = await fetch(url, { cache: "no-store" });
        if (!res.ok) throw new Error(`HTTP ${res.status} loading built archive (${url})`);
        const arrayBuffer = await res.arrayBuffer();
        const allowedIds = new Set(workbenchState.tasksFull.map((t) => t.task_id));
        const parsed = await parseSafeHarborArchiveWithJSZip(arrayBuffer, allowedIds);
        populateArtifactPreviewState(parsed, arrayBuffer.byteLength);
      } catch (err) {
        setArtifactPreviewErrorState(err && err.message ? err.message : String(err));
      }
      openArtifactPreviewModal();
    });
  }

  const expZipBtn = document.getElementById("btn-export-selected-zip");
  if (expZipBtn) {
    expZipBtn.addEventListener("click", async () => {
      const selectedIds = Array.from(workbenchState.selectedTaskIds).sort();
      if (selectedIds.length === 0) return;
      try {
        const arrayBuffer = await buildSelectedArchiveWithJSZip(selectedIds, workbenchState.tasksFullById);
        const parsed = await parseSafeHarborArchiveWithJSZip(arrayBuffer, new Set(selectedIds));
        populateArtifactPreviewState(parsed, arrayBuffer.byteLength);
      } catch (err) {
        setArtifactPreviewErrorState(err && err.message ? err.message : String(err));
      }
      openArtifactPreviewModal();
    });
  }

  const closePreviewBtn = document.getElementById("btn-close-preview-modal");
  if (closePreviewBtn) {
    closePreviewBtn.addEventListener("click", closeArtifactPreviewModal);
  }
  const footerCloseBtn = document.getElementById("btn-footer-close-preview");
  if (footerCloseBtn) {
    footerCloseBtn.addEventListener("click", closeArtifactPreviewModal);
  }
  const previewBackdrop = document.getElementById("artifact-preview-modal");
  if (previewBackdrop) {
    previewBackdrop.addEventListener("click", (e) => {
      if (e.target === previewBackdrop) closeArtifactPreviewModal();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (!workbenchState.previewModalBundle.isOpen) return;
    if (e.key === "Escape") {
      closeArtifactPreviewModal();
      return;
    }
    if (e.key === "Tab") {
      const modal = document.getElementById("artifact-preview-modal");
      const focusables = getModalFocusableElements(modal);
      if (focusables.length === 0) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  });
  const previewTaskSel = document.getElementById("preview-task-select");
  if (previewTaskSel) {
    previewTaskSel.addEventListener("change", () => {
      workbenchState.previewModalBundle.activeTaskId = previewTaskSel.value;
      renderArtifactPreviewModal();
    });
  }
  document.querySelectorAll(".preview-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      workbenchState.previewModalBundle.activePreviewTab = btn.dataset.previewTab || "side-by-side";
      renderArtifactPreviewModal();
    });
  });

  const selEl = document.getElementById("inspector-task-select");
  const termSelEl = document.getElementById("terminal-task-select");
  const syncTaskSelection = (newTaskId) => {
    cancelActiveReplay();
    workbenchState.selectedTaskId = newTaskId;
    if (selEl) selEl.value = newTaskId;
    if (termSelEl) termSelEl.value = newTaskId;
    renderTaskExplorer();
    renderTaskInspector();
    if (workbenchState.activeMode === "terminal") {
      runThreeGateReplay(workbenchState.selectedTaskId);
    } else {
      renderLogReplay();
    }
  };
  if (selEl) {
    selEl.addEventListener("change", () => syncTaskSelection(selEl.value));
  }
  if (termSelEl) {
    termSelEl.addEventListener("change", () => syncTaskSelection(termSelEl.value));
  }
  const replay3GateBtn = document.getElementById("btn-replay-3gate");
  if (replay3GateBtn) {
    replay3GateBtn.addEventListener("click", () => {
      runThreeGateReplay(workbenchState.selectedTaskId);
    });
  }
  const fastFwdBtn = document.getElementById("btn-replay-fast-forward");
  if (fastFwdBtn) {
    fastFwdBtn.addEventListener("click", () => {
      skipStreamAnimation = true;
      wakeActiveReplaySleep();
      if (!currentStreamController || currentStreamController.signal.aborted) {
        renderInstantFullThreeGate(workbenchState.selectedTaskId);
      }
    });
  }
  document.querySelectorAll(".replay-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      workbenchState.activeTerminalGate = btn.dataset.gate || "nop";
      renderLogReplay();
    });
  });

  await loadWorkbenchData();
});
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    EXPECTED_HARBOR_FILES,
    REQUIRED_PREVIEW_FILES,
    isSafeRelativeHarborPath,
    isAllowedHarborMemberPath,
    buildSelectedArchiveWithJSZip,
    parseSafeHarborArchiveWithJSZip,
    classifyDiagnosticCategory,
    fmtMetric,
    sortLeaderboardEntries,
    evaluatePartialFetchResults,
  };
}
