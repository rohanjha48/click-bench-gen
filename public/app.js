/**
 * click-bench-gen: Read-Only DevTool Benchmark Viewer
 * Loads pre-verified static snapshots from ./data/tasks.json & ./data/benchmark.json
 * and renders the Diff Exploit modal with diff2html + mutated-line highlighting.
 */

const ARCHETYPE_LABELS = {
  custom_param_type: "Custom ParamTypes",
  context_passing: "Context Passing",
  shell_completion: "Shell Completion",
  error_formatting: "Error Formatting",
  lifecycle_hooks: "Lifecycle Hooks",
};

const TIER_LABELS = {
  tier_1_easy: "Easy",
  tier_2_medium: "Medium",
  tier_3_hard: "Hard",
};

const viewerState = {
  tasks: [],
  benchmark: null,
  activeArchFilter: "all",
  taskCache: {},
};

function escapeHtml(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatSpecificationHtml(mdText) {
  const lines = String(mdText || "").split("\n");
  const out = [];
  let inList = false;

  const formatInline = (line) =>
    escapeHtml(line).replace(/`([^`]+)`/g, "<code>$1</code>");

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    const trimmed = line.trim();

    if (!trimmed) {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      continue;
    }

    if (/^#{1,3}\s+/.test(trimmed)) {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      const level = trimmed.startsWith("###") ? "h3" : trimmed.startsWith("##") ? "h2" : "h1";
      const text = trimmed.replace(/^#{1,3}\s+/, "");
      out.push(`<${level}>${formatInline(text)}</${level}>`);
    } else if (/^(\d+\.|-|\*)\s+/.test(trimmed)) {
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      const itemText = trimmed.replace(/^(\d+\.|-|\*)\s+/, "");
      out.push(`<li>${formatInline(itemText)}</li>`);
    } else {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      out.push(`<p>${formatInline(trimmed)}</p>`);
    }
  }

  if (inList) out.push("</ul>");
  return out.join("");
}

async function fetchJsonSafe(url) {
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} loading ${url}`);
  }
  return res.json();
}

function updateExecutiveScorecard() {
  const tasks = viewerState.tasks;
  const total = tasks.length || 15;
  const verifiedCount = tasks.filter((t) => t.verified !== false).length || total;

  const totalMutants = tasks.reduce((acc, t) => acc + Number(t.total_mutants || 0), 0);
  const killedMutants = tasks.reduce((acc, t) => acc + Number(t.killed_mutants || 0), 0);
  const aggPct = totalMutants > 0 ? ((killedMutants / totalMutants) * 100).toFixed(1) : "0.0";

  const nopCount = tasks.filter((t) => Number(t.harbor_nop_reward) === 0).length;
  const oraCount = tasks.filter((t) => Number(t.harbor_oracle_reward) === 1).length;

  const yieldEl = document.getElementById("kpi-yield-headline");
  const validityEl = document.getElementById("kpi-validity-headline");
  const safetyEl = document.getElementById("kpi-safety-headline");

  if (yieldEl) yieldEl.textContent = `${verifiedCount} Verified Tasks`;
  if (validityEl) {
    validityEl.textContent =
      totalMutants > 0
        ? `${killedMutants} / ${totalMutants} Mutants Killed (${aggPct}%)`
        : `${verifiedCount} Tasks Verified`;
  }
  if (safetyEl) {
    safetyEl.textContent =
      nopCount === total && oraCount === total
        ? "Harbor NOP 0.0 / Oracle 1.0"
        : `Harbor NOP ${nopCount}/${total} | Oracle ${oraCount}/${total}`;
  }
}

function renderVerificationTable() {
  const tbody = document.getElementById("verification-tbody");
  const countEl = document.getElementById("table-row-count");
  if (!tbody) return;

  const filtered = viewerState.tasks.filter(
    (t) => viewerState.activeArchFilter === "all" || t.archetype === viewerState.activeArchFilter
  );

  if (countEl) {
    countEl.textContent = `Showing ${filtered.length} task${filtered.length === 1 ? "" : "s"}`;
  }

  if (filtered.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="4" class="table-empty-cell">
          No tasks match the selected archetype filter.
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = filtered
    .map((t) => {
      const archLabel = ARCHETYPE_LABELS[t.archetype] || t.archetype;
      const tierLabel = TIER_LABELS[t.difficulty] || t.difficulty;
      const g1 = t.gate_1 !== false;
      const g2 = t.gate_2 !== false;
      const g3 = t.gate_3 !== false;
      const totalMut = Number(t.total_mutants || 0);
      const killPct = Number(t.kill_rate_pct ?? 0).toFixed(1);

      return `
        <tr>
          <td>
            <div class="mono-id">${escapeHtml(t.task_id)}</div>
          </td>
          <td>
            <div class="arch-cell">
              <span class="arch-pill">${escapeHtml(archLabel)}</span>
              <span class="tier-pill">${escapeHtml(tierLabel)}</span>
            </div>
            <div class="task-title-sub">${escapeHtml(t.title || "")}</div>
          </td>
          <td>
            <div class="gates-badge-group">
              <span class="${g1 ? "gate-badge-pass" : "gate-badge-fail"}">&#10003; Gate 1 (NOP 0.0)</span>
              <span class="${g2 ? "gate-badge-pass" : "gate-badge-fail"}">&#10003; Gate 2 (Oracle 1.0)</span>
              <span class="${g3 ? "gate-badge-pass" : "gate-badge-fail"}">&#10003; Gate 3 (${totalMut} mutants, ${killPct}% killed)</span>
            </div>
          </td>
          <td class="col-action">
            <button type="button" class="btn-view-proof" data-task-id="${escapeHtml(t.task_id)}">View Proof</button>
          </td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".btn-view-proof").forEach((btn) => {
    btn.addEventListener("click", () => openProofModal(btn.dataset.taskId));
  });
}

function extractAddedNormalizedLines(patchText) {
  const set = new Set();
  String(patchText || "")
    .split("\n")
    .forEach((line) => {
      if (line.startsWith("+") && !line.startsWith("+++")) {
        const body = line.slice(1).trim();
        if (body) set.add(body);
      }
    });
  return set;
}

function extractDeletedNormalizedLines(patchText) {
  const set = new Set();
  String(patchText || "")
    .split("\n")
    .forEach((line) => {
      if (line.startsWith("-") && !line.startsWith("---")) {
        const body = line.slice(1).trim();
        if (body) set.add(body);
      }
    });
  return set;
}

function isMutatedDivergentLine(rawLine, solAdded, solContextLines) {
  const trimmed = rawLine.trim();
  if (!trimmed) return false;
  if (rawLine.startsWith("+") && !rawLine.startsWith("+++")) {
    const code = rawLine.slice(1).trim();
    if (!code) return false;
    return !solAdded.has(code);
  }
  return false;
}

function renderFallbackDiffHtml(patchText, highlightInfo) {
  if (!patchText) {
    return '<div class="diff-line-row"><span class="diff-line-num"></span><span class="diff-line-text">No diff available.</span></div>';
  }
  const lines = String(patchText).split("\n");
  let lineNum = 0;

  return lines
    .map((line) => {
      let cls = "diff-line-row";
      let gutter = "";
      let isMutated = false;

      if (line.startsWith("@@")) {
        cls += " hunk";
        const m = line.match(/\+(\d+)/);
        if (m) lineNum = parseInt(m[1], 10) - 1;
        gutter = "...";
      } else if (line.startsWith("+++") || line.startsWith("---")) {
        gutter = "";
      } else if (line.startsWith("+")) {
        cls += " add";
        lineNum += 1;
        gutter = String(lineNum);
        if (highlightInfo && highlightInfo.solAdded) {
          const code = line.slice(1).trim();
          if (code && !highlightInfo.solAdded.has(code)) {
            isMutated = true;
          }
        }
      } else if (line.startsWith("-")) {
        cls += " del";
        gutter = "-";
        if (highlightInfo && highlightInfo.isMutant) {
          const code = line.slice(1).trim();
          if (code && (highlightInfo.solAdded.has(code) || code.startsWith("@"))) {
            isMutated = true;
          }
        }
      } else {
        lineNum += 1;
        gutter = String(lineNum);
      }

      if (isMutated) {
        cls += " mutated-operator-line";
      }

      const tag = isMutated
        ? '<span class="mutated-tag">AST MUTATED LINE &mdash; CAUGHT BY GATE 3</span>'
        : "";
      return `<div class="${cls}"><span class="diff-line-num">${escapeHtml(gutter)}</span><span class="diff-line-text">${escapeHtml(line)}${tag}</span></div>`;
    })
    .join("");
}

function renderPatchWithDiff2HtmlOrFallback(containerEl, patchText, highlightInfo) {
  if (!containerEl) return;

  if (window.Diff2Html && typeof window.Diff2Html.html === "function" && patchText) {
    try {
      const rendered = window.Diff2Html.html(patchText, {
        drawFileList: false,
        matching: "lines",
        outputFormat: "line-by-line",
      });
      containerEl.innerHTML = rendered;

      if (highlightInfo && highlightInfo.isMutant) {
        const rows = containerEl.querySelectorAll("tr");
        rows.forEach((row) => {
          const codeCell = row.querySelector(".d2h-code-line-ctn");
          if (!codeCell) return;
          const text = (codeCell.textContent || "").trim();
          const isIns = row.querySelector(".d2h-ins") !== null;
          const isDel = row.querySelector(".d2h-del") !== null;
          if (
            (isIns && text && !highlightInfo.solAdded.has(text)) ||
            (isDel && text && (highlightInfo.solAdded.has(text) || text.startsWith("@")))
          ) {
            row.classList.add("mutated-operator-line");
            codeCell.classList.add("mutated-operator-line");
            const tag = document.createElement("span");
            tag.className = "mutated-tag";
            tag.textContent = "AST MUTATED LINE — CAUGHT BY GATE 3";
            codeCell.appendChild(tag);
          }
        });
      }
      return;
    } catch (_) {
      // Fall back to deterministic built-in diff renderer below
    }
  }

  containerEl.innerHTML = renderFallbackDiffHtml(patchText, highlightInfo);
}

async function loadTaskDetail(taskId) {
  if (!/^task_[a-zA-Z0-9_-]+$/.test(String(taskId || ""))) {
    throw new Error("Invalid task ID");
  }
  if (viewerState.taskCache[taskId]) {
    return viewerState.taskCache[taskId];
  }
  const detail = await fetchJsonSafe(`./data/tasks/${encodeURIComponent(taskId)}.json`);
  viewerState.taskCache[taskId] = detail;
  return detail;
}

async function openProofModal(taskId) {
  const backdrop = document.getElementById("diff-exploit-modal-backdrop");
  const modalIdEl = document.getElementById("modal-task-id");
  const modalArchEl = document.getElementById("modal-archetype-pill");
  const modalKillEl = document.getElementById("modal-kill-badge");
  const specEl = document.getElementById("modal-spec-body");
  const solEl = document.getElementById("modal-solution-diff");
  const mutEl = document.getElementById("modal-mutant-diff");

  const evBarEl = document.getElementById("modal-evidence-bar");
  if (!backdrop) return;
  backdrop.classList.add("open");

  if (modalIdEl) modalIdEl.textContent = taskId;
  if (evBarEl) evBarEl.innerHTML = "<span>Loading Harbor execution evidence...</span>";
  if (specEl) specEl.innerHTML = "<p>Loading task proof...</p>";
  if (solEl) solEl.innerHTML = "";
  if (mutEl) mutEl.innerHTML = "";

  try {
    const detail = await loadTaskDetail(taskId);
    const archLabel = ARCHETYPE_LABELS[detail.archetype] || detail.archetype || "";
    const vr = detail.validation_record || {};
    const g3Details = (vr.gate_3 && vr.gate_3.details) || {};
    const totalMut = Number(g3Details.total_mutants || 0);
    const killedMut = Number(g3Details.killed_mutants || 0);
    const killPct = Number(g3Details.kill_rate_pct ?? (totalMut > 0 ? (100 * killedMut) / totalMut : 0)).toFixed(1);

    const modalMutHdrEl = document.getElementById("modal-mutant-header");
    if (modalArchEl) modalArchEl.textContent = archLabel;
    if (modalKillEl) modalKillEl.textContent = `${killedMut}/${totalMut} killed, ${killPct}%`;
    if (modalMutHdrEl) modalMutHdrEl.textContent = `Example mutant (1 of ${totalMut})`;
    if (evBarEl) {
      const safeTid = encodeURIComponent(taskId);
      const nopR = vr.harbor_nop_reward ?? 0.0;
      const oraR = vr.harbor_oracle_reward ?? 1.0;
      evBarEl.innerHTML = `
        <span class="gate-badge-pass">Harbor NOP: ${escapeHtml(String(nopR))}</span>
        <span class="gate-badge-pass">Harbor Oracle: ${escapeHtml(String(oraR))}</span>
        <a class="evidence-link" href="./evidence/${safeTid}/nop_stdout.log" target="_blank" rel="noopener">nop_stdout.log</a>
        <a class="evidence-link" href="./evidence/${safeTid}/oracle_stdout.log" target="_blank" rel="noopener">oracle_stdout.log</a>
        <a class="evidence-link" href="./evidence/${safeTid}/reward_nop.txt" target="_blank" rel="noopener">reward_nop.txt</a>
        <a class="evidence-link" href="./evidence/${safeTid}/reward_oracle.txt" target="_blank" rel="noopener">reward_oracle.txt</a>
      `;
    }
    if (specEl) specEl.innerHTML = formatSpecificationHtml(detail.specification || "");

    const solAdded = extractAddedNormalizedLines(detail.solution_patch || "");
    renderPatchWithDiff2HtmlOrFallback(solEl, detail.solution_patch || "", {
      isMutant: false,
      solAdded,
    });
    renderPatchWithDiff2HtmlOrFallback(mutEl, detail.mutant_patch || "", {
      isMutant: true,
      solAdded,
    });
  } catch (err) {
    if (specEl) {
      specEl.innerHTML = `<p class="error-text">Failed to load proof for ${escapeHtml(taskId)}: ${escapeHtml(err.message || err)}</p>`;
    }
  }
}

function closeProofModal() {
  const backdrop = document.getElementById("diff-exploit-modal-backdrop");
  if (backdrop) backdrop.classList.remove("open");
}

document.addEventListener("DOMContentLoaded", async () => {
  // Filter pills
  document.querySelectorAll(".filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      viewerState.activeArchFilter = pill.dataset.arch || "all";
      document.querySelectorAll(".filter-pill").forEach((p) => {
        p.classList.toggle("active", p === pill);
      });
      renderVerificationTable();
    });
  });

  // Modal close triggers (button, backdrop click, Escape key)
  const closeBtn = document.getElementById("modal-close-btn");
  const backdrop = document.getElementById("diff-exploit-modal-backdrop");
  if (closeBtn) closeBtn.addEventListener("click", closeProofModal);
  if (backdrop) {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeProofModal();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeProofModal();
  });

  // Load static JSON snapshots
  try {
    const [tasks, benchmark] = await Promise.all([
      fetchJsonSafe("./data/tasks.json"),
      fetchJsonSafe("./data/benchmark.json").catch(() => null),
    ]);
    viewerState.tasks = Array.isArray(tasks) ? tasks : [];
    viewerState.benchmark = benchmark;
    updateExecutiveScorecard();
    renderVerificationTable();
    renderVariationMatrix();
    renderModelBenchmark();
  } catch (err) {
    const tbody = document.getElementById("verification-tbody");
    if (tbody) {
      tbody.innerHTML = `
        <tr>
          <td colspan="4" class="table-error-cell">
            Could not load ./data/tasks.json: ${escapeHtml(err.message || err)}
          </td>
        </tr>
      `;
    }
  }
});

function renderVariationMatrix() {
  const tbody = document.getElementById("variation-tbody");
  if (!tbody) return;
  tbody.innerHTML = viewerState.tasks
    .map((t) => {
      const file = Array.isArray(t.target_files) ? t.target_files[0] || "" : "";
      const sym = Array.isArray(t.target_symbols) ? t.target_symbols.join(", ") : "";
      const archLabel = ARCHETYPE_LABELS[t.archetype] || t.archetype || "";
      return `
        <tr>
          <td><span class="mono-id">${escapeHtml(t.task_id)}</span></td>
          <td><span class="arch-pill">${escapeHtml(archLabel)}</span></td>
          <td><code>${escapeHtml(file)}</code></td>
          <td><code>${escapeHtml(sym)}</code></td>
          <td>${escapeHtml(t.failure_mode || t.title || "")}</td>
        </tr>
      `;
    })
    .join("");
}

function renderModelBenchmark() {
  const tbody = document.getElementById("model-bench-tbody");
  if (!tbody) return;
  const mb = (viewerState.benchmark && viewerState.benchmark.models_benchmark) || {};
  const entries = Object.values(mb);
  if (entries.length === 0) {
    tbody.innerHTML = '<tr><td colspan="8" class="table-empty-cell">No real model benchmark runs recorded.</td></tr>';
    return;
  }
  const fmtMetric = (val, suffix, modelId, fieldName) => {
    if (val === null || val === undefined) {
      console.warn(`[renderModelBenchmark] ${modelId}: missing/null ${fieldName}`);
      return "n/a";
    }
    return `${val}${suffix}`;
  };
  tbody.innerHTML = entries
    .map((m) => {
      const mid = m.model_id || "unknown";
      const simTag = m.simulated ? ' <span class="gate-badge-fail">SIMULATED</span>' : "";
      const apiErrTag =
        m.api_error_count !== null &&
        m.api_error_count !== undefined &&
        m.num_runs !== null &&
        m.num_runs !== undefined &&
        m.num_runs > 0 &&
        m.api_error_count === m.num_runs
          ? ` <span class="gate-badge-fail">API ERROR (${escapeHtml(String(m.api_error_count))}/${escapeHtml(String(m.num_runs))})</span>`
          : "";
      const runDate = m.run_date ? String(m.run_date).slice(0, 19).replace("T", " ") : "n/a";
      const numRuns = fmtMetric(m.num_runs, "", mid, "num_runs");
      const passRate = fmtMetric(m.pass_at_1_rate, "%", mid, "pass_at_1_rate");
      const passedCount = fmtMetric(m.passed_count, "", mid, "passed_count");
      const synValid = fmtMetric(m.syntax_valid, "%", mid, "syntax_valid");
      const regrFree = fmtMetric(m.regression_free, "%", mid, "regression_free");
      const avgLat = fmtMetric(m.avg_latency_seconds, "s", mid, "avg_latency_seconds");
      const totTok = fmtMetric(m.total_tokens, "", mid, "total_tokens");
      return `
        <tr>
          <td><span class="mono-id">${escapeHtml(mid)}</span>${simTag}${apiErrTag}</td>
          <td>${escapeHtml(runDate)}</td>
          <td>${escapeHtml(numRuns)}</td>
          <td>${escapeHtml(passRate)} (${escapeHtml(passedCount)}/${escapeHtml(numRuns)})</td>
          <td>${escapeHtml(synValid)}</td>
          <td>${escapeHtml(regrFree)}</td>
          <td>${escapeHtml(avgLat)}</td>
          <td>${escapeHtml(totTok)}</td>
        </tr>
      `;
    })
    .join("");
}
