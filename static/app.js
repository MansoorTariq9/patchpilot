const scenarioList = document.getElementById("scenarioList");
const sourceTabLabel = document.getElementById("sourceTabLabel");
const issueTitle = document.getElementById("issueTitle");
const issueDesc = document.getElementById("issueDesc");
const codeEditor = document.getElementById("codeEditor");
const testsEditor = document.getElementById("testsEditor");
const diffMeta = document.getElementById("diffMeta");
const diffViewer = document.getElementById("diffViewer");
const prEmpty = document.getElementById("prEmpty");
const prCard = document.getElementById("prCard");
const prStatusBadge = document.getElementById("prStatusBadge");
const prConfBadge = document.getElementById("prConfBadge");
const prRiskBadge = document.getElementById("prRiskBadge");
const prAttemptsBadge = document.getElementById("prAttemptsBadge");
const prTitle = document.getElementById("prTitle");
const prRootCause = document.getElementById("prRootCause");
const prFixStrategy = document.getElementById("prFixStrategy");
const prBody = document.getElementById("prBody");
const traceLog = document.getElementById("traceLog");
const statusChip = document.getElementById("statusChip");
const runBtn = document.getElementById("runBtn");

const actionBtn = document.getElementById("actionBtn");
const actionModal = document.getElementById("actionModal");
const closeModalBtn = document.getElementById("closeModalBtn");
const yamlViewer = document.getElementById("yamlViewer");
const copyYamlBtn = document.getElementById("copyYamlBtn");

let scenarios = [];
let activeScenario = null;

function escapeHtml(s) {
  return String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function switchTab(name) {
  document.querySelectorAll(".e-tab").forEach((b) => b.classList.toggle("active", b.dataset.etab === name));
  document.querySelectorAll(".e-content").forEach((c) => c.classList.toggle("active", c.id === `etab-${name}`));
}

document.querySelectorAll(".e-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.etab));
});

function resetPipeline() {
  document.querySelectorAll(".p-step").forEach((el) => {
    el.className = "p-step";
  });
}

function markStep(phase, status) {
  const el = document.querySelector(`.p-step[data-phase="${phase}"]`);
  if (!el) return;
  el.className = `p-step ${status === "fail" || status === "retry" || status === "warn" ? "fail" : "done"}`;
}

function renderDiff(unifiedDiff, additions, deletions, filename) {
  diffMeta.textContent = `${filename} · +${additions} additions, -${deletions} deletions`;
  if (!unifiedDiff) {
    diffViewer.innerHTML = '<div class="diff-line">No code changes required.</div>';
    return;
  }
  diffViewer.innerHTML = unifiedDiff
    .split("\n")
    .map((line) => {
      let cls = "diff-line";
      if (line.startsWith("+") && !line.startsWith("+++")) cls += " diff-add";
      else if (line.startsWith("-") && !line.startsWith("---")) cls += " diff-del";
      else if (line.startsWith("@@")) cls += " diff-hunk";
      return `<div class="${cls}">${escapeHtml(line)}</div>`;
    })
    .join("");
}

function selectScenario(s) {
  activeScenario = s;
  sourceTabLabel.textContent = s.filename;
  issueTitle.textContent = s.title;
  issueDesc.textContent = s.issue_description;
  codeEditor.value = s.code;
  testsEditor.value = s.tests;
  diffViewer.innerHTML = "";
  diffMeta.textContent = "Run the autonomous agent to generate a verified unified diff.";
  prCard.style.display = "none";
  prEmpty.style.display = "block";
  traceLog.innerHTML = '<div class="empty-log">Ready. Click <strong>Run Autonomous Fix</strong> to reproduce the failure in pytest, self-heal, and open a PR diff.</div>';
  resetPipeline();
  switchTab("source");
  document.querySelectorAll(".scenario-card").forEach((c) => {
    c.classList.toggle("active", c.dataset.id === s.id);
  });
}

async function loadScenarios() {
  const res = await fetch("/api/scenarios");
  const data = await res.json();
  scenarios = data.scenarios || [];
  scenarioList.innerHTML = "";
  for (const s of scenarios) {
    const div = document.createElement("div");
    div.className = "scenario-card";
    div.dataset.id = s.id;
    div.innerHTML = `
      <div class="sc-top">
        <span class="sc-tag">${escapeHtml(s.tag)}</span>
        <span class="sc-sev ${s.severity}">${s.severity}</span>
      </div>
      <div class="sc-title">${escapeHtml(s.title)}</div>
      <div class="sc-file">${escapeHtml(s.filename)}</div>
    `;
    div.onclick = () => selectScenario(s);
    scenarioList.appendChild(div);
  }
  if (scenarios.length) selectScenario(scenarios[0]);
}

runBtn.addEventListener("click", async () => {
  if (!activeScenario) return;
  runBtn.disabled = true;
  runBtn.textContent = "Running Agent...";
  statusChip.textContent = "Running CI Loop...";
  statusChip.className = "chip running";
  resetPipeline();
  traceLog.innerHTML = '<div class="empty-log">Executing baseline pytest in isolated sandbox...</div>';

  try {
    const res = await fetch("/api/agent/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: activeScenario.title,
        filename: activeScenario.filename,
        code: codeEditor.value,
        tests: testsEditor.value,
        issue_description: activeScenario.issue_description,
      }),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();

    traceLog.innerHTML = "";
    for (const st of data.steps || []) {
      markStep(st.phase, st.status);
      const entry = document.createElement("div");
      entry.className = "log-entry";
      entry.innerHTML = `
        <div class="log-head ${st.status}">${escapeHtml(st.phase)} · ${escapeHtml(st.status)}</div>
        <div class="log-msg">${escapeHtml(st.message)}</div>
        ${st.detail ? `<pre class="log-detail">${escapeHtml(st.detail)}</pre>` : ""}
      `;
      traceLog.appendChild(entry);
    }

    renderDiff(data.diff.unified_diff, data.diff.additions, data.diff.deletions, activeScenario.filename);

    prEmpty.style.display = "none";
    prCard.style.display = "block";
    prStatusBadge.textContent = data.ok ? "ALL TESTS PASS" : "NEEDS REVIEW";
    prStatusBadge.className = `pr-badge ${data.ok ? "green" : "muted"}`;
    prConfBadge.textContent = `Confidence: ${data.confidence}%`;
    prRiskBadge.textContent = `Risk: ${data.risk_level}`;
    prAttemptsBadge.textContent = `Attempts: ${data.attempts}`;
    prTitle.textContent = data.pr_title || activeScenario.title;
    prRootCause.textContent = data.root_cause;
    prFixStrategy.textContent = data.fix_strategy;
    prBody.textContent = data.pr_body;

    statusChip.textContent = data.ok
      ? `Fixed in ${data.attempts} attempt(s) · ${data.total_duration_ms} ms`
      : "Draft PR Ready";
    statusChip.className = `chip ${data.ok ? "pass" : "warn"}`;
    switchTab("diff");
  } catch (err) {
    statusChip.textContent = "Error";
    statusChip.className = "chip warn";
    traceLog.innerHTML = `<div class="log-entry"><div class="log-head fail">error</div><div class="log-msg">${escapeHtml(err.message)}</div></div>`;
  } finally {
    runBtn.disabled = false;
    runBtn.textContent = "▶ Run Autonomous Fix";
  }
});

actionBtn.addEventListener("click", async () => {
  const res = await fetch("/api/github-action");
  yamlViewer.textContent = await res.text();
  actionModal.style.display = "flex";
});
closeModalBtn.addEventListener("click", () => (actionModal.style.display = "none"));
copyYamlBtn.addEventListener("click", async () => {
  await navigator.clipboard.writeText(yamlViewer.textContent);
  copyYamlBtn.textContent = "Copied!";
  setTimeout(() => (copyYamlBtn.textContent = "Copy YAML"), 1800);
});

loadScenarios();
