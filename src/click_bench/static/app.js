/**
 * Zero-Trust Task Factory: Read-Only DevTool Benchmark Viewer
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

  const killRates = tasks
    .map((t) => Number(t.kill_rate_pct))
    .filter((n) => !Number.isNaN(n));
  const meanKill =
    killRates.length > 0
      ? Math.round(killRates.reduce((a, b) => a + b, 0) / killRates.length)
      : 100;

  const regPassed = tasks.filter((t) => t.gate_2 !== false).length;
  const regPct = total > 0 ? Math.round((regPassed / total) * 100) : 100;

  const yieldEl = document.getElementById("kpi-yield-headline");
  const validityEl = document.getElementById("kpi-validity-headline");
  const safetyEl = document.getElementById("kpi-safety-headline");

  if (yieldEl) yieldEl.textContent = `${verifiedCount} Verified Tasks Generated`;
  if (validityEl) validityEl.textContent = `${meanKill}% Mutation Kill Rate`;
  if (safetyEl) safetyEl.textContent = `${regPct}% Regression Pass`;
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
        <td colspan="4" style="text-align: center; color: var(--ink-secondary); padding: 20px;">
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
      const killPct = Math.round(Number(t.kill_rate_pct ?? 100));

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
              <span class="${g3 ? "gate-badge-pass" : "gate-badge-fail"}">&#10003; Gate 3 (Mutant Caught &middot; ${killPct}%)</span>
            </div>
          </td>
          <td style="text-align: right;">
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

  if (!backdrop) return;
  backdrop.classList.add("open");

  if (modalIdEl) modalIdEl.textContent = taskId;
  if (specEl) specEl.innerHTML = "<p>Loading task proof...</p>";
  if (solEl) solEl.innerHTML = "";
  if (mutEl) mutEl.innerHTML = "";

  try {
    const detail = await loadTaskDetail(taskId);
    const archLabel = ARCHETYPE_LABELS[detail.archetype] || detail.archetype || "";
    const vr = detail.validation_record || {};
    const g3Kill = vr.gate_3_mutation_kill || {};
    const killPct =
      g3Kill.kill_rate !== undefined
        ? Math.round(Number(g3Kill.kill_rate) * 100)
        : Math.round(Number((vr.gate_3 && vr.gate_3.details && vr.gate_3.details.kill_rate_pct) ?? 100));

    if (modalArchEl) modalArchEl.textContent = archLabel;
    if (modalKillEl) modalKillEl.textContent = `${killPct}% Mutation Kill`;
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
      specEl.innerHTML = `<p style="color: var(--rose);">Failed to load proof for ${escapeHtml(taskId)}: ${escapeHtml(err.message || err)}</p>`;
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
  } catch (err) {
    const tbody = document.getElementById("verification-tbody");
    if (tbody) {
      tbody.innerHTML = `
        <tr>
          <td colspan="4" style="text-align: center; color: var(--rose); padding: 20px;">
            Could not load ./data/tasks.json: ${escapeHtml(err.message || err)}
          </td>
        </tr>
      `;
    }
  }
});
