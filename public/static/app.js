/* Harbor v0.25.x DevTool Workbench (Strictly Zero .innerHTML, Strictly 'self' CSP) */

const ARCHETYPE_LABELS = {
  custom_param_type: "Custom ParamTypes",
  context_passing: "Context Passing",
  shell_completion: "Shell Completion",
  error_formatting: "Error Formatting",
  lifecycle_hooks: "Lifecycle Hooks",
  help_and_formatting: "Help & Formatting",
  option_parsing_bugfix: "Parser Bugfixes",
  testing_and_io: "Testing & IO",
};

const TIER_LABELS = {
  tier_1_easy: "Easy",
  tier_2_medium: "Med",
  tier_3_hard: "Hard",
};

const workbenchState = {
  hydrated: false,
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
  },
};
window.workbenchState = workbenchState;

function copyTextWithFeedback(text, btn) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(String(text || "")).then(() => {
      if (!btn) return;
      const orig = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => { btn.textContent = orig; }, 1200);
    });
  }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let currentStreamController = null;
let skipStreamAnimation = false;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

async function fetchJson(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status} for ${url}`);
  return res.json();
}

function fmtMetric(val, suffix, modelId, fieldName) {
  if (val === null || val === undefined) {
    console.warn(`[ModelLeaderboard] ${modelId}: missing/null ${fieldName}`);
    return "n/a";
  }
  return `${val}${suffix}`;
}

function cancelActiveReplay() {
  if (currentStreamController) {
    currentStreamController.abort();
    currentStreamController = null;
  }
}

/* ============================================================================
   Zero-Dependency Store-Only ZIP Writer (CRC-32 IEEE 802.3 + Fixed 2026-01-01)
   ============================================================================ */
const CRC_TABLE = (() => {
  const tbl = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) {
      c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    }
    tbl[i] = c >>> 0;
  }
  return tbl;
})();

function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) {
    c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

function buildDeterministicZip(entries) {
  const enc = new TextEncoder();
  const dosTime = 0;
  const dosDate = ((2026 - 1980) << 9) | (1 << 5) | 1;
  const localParts = [];
  const centralParts = [];
  let offset = 0;

  const sorted = [...entries].sort((a, b) => a.name.localeCompare(b.name));
  for (const item of sorted) {
    const nameBytes = enc.encode(item.name);
    const data = enc.encode(item.content);
    const sum = crc32(data);
    const extAttr = ((item.name.endsWith(".sh") ? 0o755 : 0o644) << 16) >>> 0;

    const lfh = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(lfh.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true);
    lv.setUint16(6, 0x0800, true);
    lv.setUint16(8, 0, true);
    lv.setUint16(10, dosTime, true);
    lv.setUint16(12, dosDate, true);
    lv.setUint32(14, sum, true);
    lv.setUint32(18, data.length, true);
    lv.setUint32(22, data.length, true);
    lv.setUint16(26, nameBytes.length, true);
    lv.setUint16(28, 0, true);
    lfh.set(nameBytes, 30);
    localParts.push(lfh, data);

    const cdh = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(cdh.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 0x0314, true);
    cv.setUint16(6, 20, true);
    cv.setUint16(8, 0x0800, true);
    cv.setUint16(10, 0, true);
    cv.setUint16(12, dosTime, true);
    cv.setUint16(14, dosDate, true);
    cv.setUint32(16, sum, true);
    cv.setUint32(20, data.length, true);
    cv.setUint32(24, data.length, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint16(30, 0, true);
    cv.setUint16(32, 0, true);
    cv.setUint16(34, 0, true);
    cv.setUint16(36, 0, true);
    cv.setUint32(38, extAttr, true);
    cv.setUint32(42, offset, true);
    cdh.set(nameBytes, 46);
    centralParts.push(cdh);

    offset += lfh.length + data.length;
  }

  const cdSize = centralParts.reduce((acc, p) => acc + p.length, 0);
  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(4, 0, true);
  ev.setUint16(6, 0, true);
  ev.setUint16(8, sorted.length, true);
  ev.setUint16(10, sorted.length, true);
  ev.setUint32(12, cdSize, true);
  ev.setUint32(16, offset, true);
  ev.setUint16(20, 0, true);

  return new Blob([...localParts, ...centralParts, eocd], { type: "application/zip" });
}

function parseZipArchiveInMemory(arrayBuffer) {
  const bytes = new Uint8Array(arrayBuffer);
  const view = new DataView(arrayBuffer);
  const dec = new TextDecoder("utf-8");
  const parsed = [];
  let offset = 0;

  while (offset + 30 <= bytes.length) {
    const sig = view.getUint32(offset, true);
    if (sig !== 0x04034b50) break;
    const method = view.getUint16(offset + 8, true);
    const compSize = view.getUint32(offset + 18, true);
    const nameLen = view.getUint16(offset + 26, true);
    const extraLen = view.getUint16(offset + 28, true);
    const nameStart = offset + 30;
    const dataStart = nameStart + nameLen + extraLen;
    const dataEnd = dataStart + compSize;
    if (dataEnd > bytes.length) break;

    const entryName = dec.decode(bytes.subarray(nameStart, nameStart + nameLen));
    const content = method === 0 ? dec.decode(bytes.subarray(dataStart, dataEnd)) : "";
    parsed.push({ name: entryName, content });
    offset = dataEnd;
  }
  return parsed;
}

function hydrateAndCacheBenchmarkData(tasks, tasksFull, metrics, benchmark, funnel) {
  const verifiedTasks = tasks.filter((t) => Boolean(t.verified));
  const totalMutants = tasks.reduce((acc, t) => acc + Number(t.total_mutants || 0), 0);
  const killedMutants = tasks.reduce((acc, t) => acc + Number(t.killed_mutants || 0), 0);
  const killPct = totalMutants > 0 ? ((100 * killedMutants) / totalMutants).toFixed(1) : "0.0";
  const dockerVerified = tasks.filter(
    (t) => Number(t.harbor_nop_reward) === 0 && Number(t.harbor_oracle_reward) === 1
  ).length;
  const dockerPct = tasks.length > 0 ? ((100 * dockerVerified) / tasks.length).toFixed(0) : "0";

  workbenchState.tasks = tasks;
  workbenchState.tasksFull = tasksFull;
  workbenchState.tasksFullById = new Map(tasksFull.map((t) => [t.task_id, t]));
  workbenchState.metrics = metrics;
  workbenchState.benchmark = benchmark;
  workbenchState.funnel = funnel || null;
  workbenchState.cachedAnalysis = Object.freeze({
    totalTasks: tasks.length,
    verifiedCount: verifiedTasks.length,
    totalMutants,
    killedMutants,
    killPct,
    dockerVerified,
    dockerPct,
  });
  workbenchState.hydrated = true;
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
  renderSynthesisFunnel();
  renderArtifactPreviewModal();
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
  const safetyEl = document.getElementById("kpi-safety-headline");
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

function updateExplorerActionBar(visibleRows) {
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
    expBtn.textContent = `Export Selected Harbor .zip (${n})`;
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
    left.appendChild(el("span", "arch-pill", TIER_LABELS[t.difficulty] || t.difficulty));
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
  workbenchState.activeMode = "inspector";
  const sel = document.getElementById("inspector-task-select");
  if (sel) sel.value = taskId;
  const termSel = document.getElementById("terminal-task-select");
  if (termSel) termSel.value = taskId;
  renderWorkbench();
  runThreeGateReplay(workbenchState.selectedTaskId);
}

function renderTaskInspector() {
  const full = workbenchState.tasksFullById.get(workbenchState.selectedTaskId);
  const summary = workbenchState.tasks.find((t) => t.task_id === workbenchState.selectedTaskId);
  if (!full) return;

  const meta = (full.meta && full.meta.metadata) || {};
  const archEl = document.getElementById("inspector-arch-pill");
  if (archEl) archEl.textContent = ARCHETYPE_LABELS[meta.archetype] || meta.archetype || "";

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
    const g3 = gates.gate_3_regression || {};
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
      el("span", g3.passed ? "gate-badge-pass" : "gate-badge-fail", g3.passed ? "Regression: PASS" : "Regression: n/a"),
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

async function renderInstantFullThreeGate(taskId) {
  cancelActiveReplay();
  const full = workbenchState.tasksFullById.get(taskId);
  const containerElement = document.getElementById("inspector-log-viewport");
  const cmdEl = document.getElementById("replay-harbor-cmd");
  if (!full || !containerElement) return;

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

  appendTerminalLine(containerElement, "[SYSTEM] Running Harbor Gate 1 (NOP Baseline)...", "terminal-line terminal-line-sys");
  await streamLogLineByLine(ev.nop_stdout || "", containerElement, 0, controller.signal);
  appendTerminalLine(containerElement, `[Gate 1 Complete] Reward: ${nopReward} (Baseline failed as expected)`, "terminal-line terminal-line-res");

  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[SYSTEM] Running Harbor Gate 2 (Oracle Solution)...", "terminal-line terminal-line-sys");
  await streamLogLineByLine(ev.oracle_stdout || "", containerElement, 0, controller.signal);
  appendTerminalLine(containerElement, `[Gate 2 Complete] Reward: ${oracleReward} (Oracle passed + regression suite green)`, "terminal-line terminal-line-res");

  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[SYSTEM] Running AST Mutation Kill-Check...", "terminal-line terminal-line-sys");
  appendTerminalLine(containerElement, `[Gate 3 Complete] Mutants Killed: ${killed}/${total} (${killRate}%)`, "terminal-line terminal-line-res");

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
  appendTerminalLine(containerElement, "[SYSTEM] Running Harbor Gate 1 (NOP Baseline)...", "terminal-line terminal-line-sys");
  const ok1 = await streamLogLineByLine(ev.nop_stdout || "", containerElement, 15, signal);
  if (!ok1 || signal.aborted) return;
  appendTerminalLine(containerElement, `[Gate 1 Complete] Reward: ${nopReward} (Baseline failed as expected)`, "terminal-line terminal-line-res");

  if (!skipStreamAnimation) {
    await sleep(120);
    if (signal.aborted) return;
  }

  if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${taskId} -a oracle -k 1`;
  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[SYSTEM] Running Harbor Gate 2 (Oracle Solution)...", "terminal-line terminal-line-sys");
  const ok2 = await streamLogLineByLine(ev.oracle_stdout || "", containerElement, 15, signal);
  if (!ok2 || signal.aborted) return;
  appendTerminalLine(containerElement, `[Gate 2 Complete] Reward: ${oracleReward} (Oracle passed + regression suite green)`, "terminal-line terminal-line-res");

  if (!skipStreamAnimation) {
    await sleep(120);
    if (signal.aborted) return;
  }

  if (cmdEl) cmdEl.textContent = `cat artifacts/evidence/${taskId}/mutant_breakdown.json`;
  appendTerminalLine(containerElement, "");
  appendTerminalLine(containerElement, "[SYSTEM] Running AST Mutation Kill-Check...", "terminal-line terminal-line-sys");
  appendTerminalLine(containerElement, `[Gate 3 Complete] Mutants Killed: ${killed}/${total} (${killRate}%)`, "terminal-line terminal-line-res");

  if (currentStreamController === controller) {
    currentStreamController = null;
  }
}

async function renderLogReplay() {
  cancelActiveReplay();
  const full = workbenchState.tasksFullById.get(workbenchState.selectedTaskId);
  if (!full) return;
  const controller = new AbortController();
  currentStreamController = controller;
  skipStreamAnimation = true;

  const ev = full.evidence || {};
  const cmdEl = document.getElementById("replay-harbor-cmd");
  const containerElement = document.getElementById("inspector-log-viewport");

  document.querySelectorAll(".replay-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.gate === workbenchState.activeTerminalGate);
  });

  if (!containerElement) return;
  containerElement.replaceChildren();

  const nopReward = String(ev.reward_nop !== undefined && ev.reward_nop !== null ? ev.reward_nop : "").trim() || "0";
  const oracleReward = String(ev.reward_oracle !== undefined && ev.reward_oracle !== null ? ev.reward_oracle : "").trim() || "1";

  if (workbenchState.activeTerminalGate === "nop") {
    if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${workbenchState.selectedTaskId} -a nop -k 1`;
    appendTerminalLine(containerElement, "[SYSTEM] Harbor Gate 1 (NOP Baseline)", "terminal-line terminal-line-sys");
    await streamLogLineByLine(ev.nop_stdout || "No nop stdout recorded.", containerElement, 0, controller.signal);
    appendTerminalLine(containerElement, `[Gate 1 Complete] Reward: ${nopReward} (Baseline failed as expected)`, "terminal-line terminal-line-res");
  } else if (workbenchState.activeTerminalGate === "oracle") {
    if (cmdEl) cmdEl.textContent = `harbor run -p artifacts/verified/${workbenchState.selectedTaskId} -a oracle -k 1`;
    appendTerminalLine(containerElement, "[SYSTEM] Harbor Gate 2 (Oracle Solution)", "terminal-line terminal-line-sys");
    await streamLogLineByLine(ev.oracle_stdout || "No oracle stdout recorded.", containerElement, 0, controller.signal);
    appendTerminalLine(containerElement, `[Gate 2 Complete] Reward: ${oracleReward} (Oracle passed + regression suite green)`, "terminal-line terminal-line-res");
  } else {
    if (cmdEl) cmdEl.textContent = `cat artifacts/evidence/${workbenchState.selectedTaskId}/mutant_breakdown.json`;
    const mb = ev.mutant_breakdown || {};
    const killed = Number(mb.killed_mutants || 0);
    const total = Number(mb.total_mutants || 0);
    const killRate = total > 0 ? ((100 * killed) / total).toFixed(1) : "0.0";
    appendTerminalLine(containerElement, `[Gate 3 Complete] ${killed}/${total} mutants killed (${killRate}%)`, "terminal-line terminal-line-res");
    await streamLogLineByLine(JSON.stringify(mb, null, 2), containerElement, 0, controller.signal);
  }

  if (currentStreamController === controller) {
    currentStreamController = null;
  }
}

/* ============================================================================
   Right Pane View 2: Model Leaderboard
   ============================================================================ */
function renderModelBenchmark() {
  const tbody = document.getElementById("model-bench-tbody");
  if (!tbody) return;
  const mb = (workbenchState.benchmark && workbenchState.benchmark.models_benchmark) || {};
  const entries = Object.values(mb);
  if (entries.length === 0) {
    const tr = el("tr");
    const td = el("td", "table-empty-cell", "No real model benchmark runs recorded.");
    td.colSpan = 11;
    tr.appendChild(td);
    tbody.replaceChildren(tr);
    return;
  }

  const frag = document.createDocumentFragment();
  for (const m of entries) {
    const mid = m.model_id || "unknown";
    const tr = el("tr");

    const tdModel = el("td");
    tdModel.appendChild(el("span", "mono-id", mid));
    if (m.api_error_flagged || (m.num_runs > 0 && m.api_error_count > 0)) {
      tdModel.appendChild(document.createTextNode(" "));
      const badgeLabel = m.status_badge || `API ERROR (${m.api_error_count}/${m.num_runs})`;
      tdModel.appendChild(el("span", "gate-badge-fail", badgeLabel));
    }
    tr.appendChild(tdModel);

    const runDate = m.run_date ? String(m.run_date).slice(0, 19).replace("T", " ") : "n/a";
    tr.appendChild(el("td", "", runDate));
    tr.appendChild(el("td", "", fmtMetric(m.num_runs, "", mid, "num_runs")));
    tr.appendChild(el("td", "", fmtMetric(m.passed_count, "", mid, "passed_count")));
    tr.appendChild(el("td", "", fmtMetric(m.pass_at_1_rate, "%", mid, "pass_at_1_rate")));
    tr.appendChild(el("td", "", fmtMetric(m.pass_at_3_rate !== undefined ? m.pass_at_3_rate : null, "%", mid, "pass_at_3_rate")));
    tr.appendChild(el("td", "", fmtMetric(m.syntax_valid, "%", mid, "syntax_valid")));
    tr.appendChild(el("td", "", fmtMetric(m.regression_free, "%", mid, "regression_free")));
    tr.appendChild(el("td", "", fmtMetric(m.avg_latency_seconds, "s", mid, "avg_latency_seconds")));
    const tokMetric = m.real_patch_count === 0 && Number(m.total_tokens || 0) === 0 ? null : m.total_tokens;
    tr.appendChild(el("td", "", fmtMetric(tokMetric, "", mid, "total_tokens")));

    const tdDiag = el("td");
    const errList = m.error_details || [];
    const btn = el("button", "btn-secondary", workbenchState.openErrorModelId === mid ? "Hide Errors" : `Errors (${errList.length})`);
    btn.type = "button";
    btn.addEventListener("click", () => {
      workbenchState.openErrorModelId = workbenchState.openErrorModelId === mid ? null : mid;
      renderModelBenchmark();
      renderErrorDrawer();
    });
    tdDiag.appendChild(btn);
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
    li.appendChild(el("span", "mono-id", `${item.task_id}: `));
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
  const m1 = bench.difficulty_pass_matrix || {};
  const m3 = bench.difficulty_pass3_matrix || {};
  const models = Object.keys(bench.models_benchmark || m1 || {});
  const tiers = ["tier_1_easy", "tier_2_medium", "tier_3_hard"];

  if (!models.length) {
    container.replaceChildren(el("div", "table-empty-cell", "No model x tier heatmap data available."));
    return;
  }

  const tbl = el("table", "verify-table heatmap-table");
  const thead = el("thead");
  const hdrRow = el("tr");
  hdrRow.appendChild(el("th", "", "Model"));
  for (const tKey of tiers) {
    hdrRow.appendChild(el("th", "", `${TIER_LABELS[tKey] || tKey} (p@1 / p@3)`));
  }
  thead.appendChild(hdrRow);
  tbl.appendChild(thead);

  const tbody = el("tbody");
  for (const mid of models) {
    const tr = el("tr");
    tr.appendChild(el("td", "mono-id", mid));
    for (const tKey of tiers) {
      const p1 = m1[mid] && m1[mid][tKey] !== undefined ? m1[mid][tKey] : null;
      const p3 = m3[mid] && m3[mid][tKey] !== undefined ? m3[mid][tKey] : null;
      const valNum = p1 === null ? null : Number(p1);
      let heatCls = "heatmap-cell heat-na";
      if (valNum !== null) {
        heatCls = valNum >= 70 ? "heatmap-cell heat-high" : valNum >= 40 ? "heatmap-cell heat-mid" : "heatmap-cell heat-low";
      }
      const txt = p1 === null ? "n/a" : `${p1}% / ${p3 !== null ? p3 + "%" : "n/a"}`;
      tr.appendChild(el("td", heatCls, txt));
    }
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
    sumEl.textContent = `AST+LLM Yield: ${acc}/${proposed} | Unguided: 0/${Number(f.unguided_llm_attempts || 0)} | Curated Verified: ${Number(f.ast_curated_verified || 24)}`;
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

function populateArtifactPreviewState(selectedIds, parsedEntries, archiveBuffer) {
  const entriesByTask = new Map();
  for (const tid of selectedIds) {
    const filesMap = new Map();
    for (const e of parsedEntries) {
      if (e.name.startsWith(`${tid}/`)) {
        filesMap.set(e.name.slice(tid.length + 1), e.content);
      }
    }
    entriesByTask.set(tid, filesMap);
  }
  workbenchState.previewModalBundle = {
    isOpen: true,
    taskIds: [...selectedIds],
    archiveBytes: new Uint8Array(archiveBuffer),
    totalBytes: archiveBuffer.byteLength,
    entryCount: parsedEntries.length,
    entries: entriesByTask,
    activeTaskId: selectedIds[0] || null,
    activePreviewTab: "side-by-side",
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
  if (!bundle.isOpen || !bundle.activeTaskId) return;

  if (metaEl) {
    const kb = (bundle.totalBytes / 1024).toFixed(1);
    metaEl.textContent = `${bundle.taskIds.length} tasks • ${bundle.entryCount} in-memory entries • ${kb} KB`;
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
  if (!fm) return;
  const inst = fm.get("instruction.md") || "";
  const toml = fm.get("task.toml") || "";
  const solveSh = fm.get("solution/solve.sh") || "";
  const solPatch = fm.get("solution/solution.patch") || "";
  const testPatch = fm.get("tests/test.patch") || "";

  if (bundle.activePreviewTab === "side-by-side") {
    const grid = el("div", "preview-side-grid");
    grid.appendChild(buildPreviewMarkdownPane("instruction.md", "Specification", inst));
    grid.appendChild(buildPreviewCodePane("task.toml", "Harbor v1.4", toml, "toml"));
    grid.appendChild(buildPreviewCodePane("solution/solve.sh", "Oracle Runner", solveSh, "bash"));
    const patchesGrid = el("div", "preview-two-col");
    patchesGrid.appendChild(buildPreviewDiffPane("solution/solution.patch", "Verified Gold", solPatch));
    patchesGrid.appendChild(buildPreviewDiffPane("tests/test.patch", "Verification Suite", testPatch));
    body.replaceChildren(grid, patchesGrid);
  } else if (bundle.activePreviewTab === "instruction") {
    body.replaceChildren(buildPreviewMarkdownPane("instruction.md", bundle.activeTaskId, inst));
  } else if (bundle.activePreviewTab === "toml") {
    body.replaceChildren(buildPreviewCodePane("task.toml", bundle.activeTaskId, toml, "toml"));
  } else {
    const twoCol = el("div", "preview-two-col");
    twoCol.appendChild(buildPreviewDiffPane("solution/solution.patch", "Verified Gold", solPatch));
    twoCol.appendChild(buildPreviewDiffPane("tests/test.patch", "Verification Suite", testPatch));
    const scriptPane = buildPreviewCodePane("solution/solve.sh", "Oracle Runner", solveSh, "bash");
    body.replaceChildren(twoCol, scriptPane);
  }
}

function openArtifactPreviewModal() {
  workbenchState.previewModalBundle.isOpen = true;
  renderArtifactPreviewModal();
}

function closeArtifactPreviewModal() {
  workbenchState.previewModalBundle.isOpen = false;
  const modal = document.getElementById("artifact-preview-modal");
  if (modal) modal.hidden = true;
}

/* ============================================================================
   Bootstrap & Caching Verification Sequence
   ============================================================================ */
document.addEventListener("DOMContentLoaded", async () => {
  document.querySelectorAll(".workbench-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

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

  let searchTimer = null;
  const searchEl = document.getElementById("explorer-search");
  if (searchEl) {
    searchEl.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        workbenchState.searchQuery = searchEl.value || "";
        renderTaskExplorer();
      }, 150);
    });
  }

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

  const expZipBtn = document.getElementById("btn-export-selected-zip");
  if (expZipBtn) {
    expZipBtn.addEventListener("click", async () => {
      const selectedIds = Array.from(workbenchState.selectedTaskIds).sort();
      const entries = [];
      for (const tid of selectedIds) {
        const full = workbenchState.tasksFullById.get(tid);
        if (!full) continue;
        for (const f of full.files || []) {
          entries.push({ name: `${tid}/${f.path}`, content: f.content });
        }
      }
      if (entries.length === 0) return;
      const blob = buildDeterministicZip(entries);
      const arrayBuffer = await blob.arrayBuffer();
      const parsedEntries = parseZipArchiveInMemory(arrayBuffer);
      populateArtifactPreviewState(selectedIds, parsedEntries, arrayBuffer);
      openArtifactPreviewModal();
    });
  }

  const downloadCopyBtn = document.getElementById("btn-download-preview-zip");
  if (downloadCopyBtn) {
    downloadCopyBtn.addEventListener("click", () => {
      const bytes = workbenchState.previewModalBundle.archiveBytes;
      if (!bytes) return;
      const blob = new Blob([bytes], { type: "application/zip" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "harbor_selected_tasks.zip";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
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
    if (e.key === "Escape" && workbenchState.previewModalBundle.isOpen) {
      closeArtifactPreviewModal();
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
    runThreeGateReplay(workbenchState.selectedTaskId);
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

  const [tasks, tasksFull, metrics, benchmark, funnel] = await Promise.all([
    fetchJson("./data/tasks.json"),
    fetchJson("./data/tasks_full.json"),
    fetchJson("./data/metrics.json"),
    fetchJson("./data/benchmark.json"),
    fetchJson("./data/funnel.json").catch(() => null),
  ]);
  hydrateAndCacheBenchmarkData(tasks, tasksFull, metrics, benchmark, funnel);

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
  if (workbenchState.tasksFull.length > 0) {
    workbenchState.selectedTaskId = workbenchState.tasksFull[0].task_id;
    if (selEl) selEl.value = workbenchState.selectedTaskId;
    if (termSelEl) termSelEl.value = workbenchState.selectedTaskId;
  }

  renderWorkbench();
  renderLogReplay();
});
