const statusChip = document.getElementById("statusChip");
const runBtn = document.getElementById("runBtn");
const ghRepoInput = document.getElementById("ghRepoInput");
const ghTokenInput = document.getElementById("ghTokenInput");
const ghConnectBtn = document.getElementById("ghConnectBtn");
const ghMeta = document.getElementById("ghMeta");
const ghIssuesWrap = document.getElementById("ghIssuesWrap");
const ghIssueList = document.getElementById("ghIssueList");
const ghIssueTitle = document.getElementById("ghIssueTitle");
const ghIssueBody = document.getElementById("ghIssueBody");
const ghFileSelect = document.getElementById("ghFileSelect");

const scenarioList = document.getElementById("scenarioList");
const tabIssueBtn = document.getElementById("tabIssueBtn");
const sourceTabLabel = document.getElementById("sourceTabLabel");
const testsTabBtn = document.getElementById("testsTabBtn");
const sandboxIssueBar = document.getElementById("sandboxIssueBar");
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
const createPrBtn = document.getElementById("createPrBtn");
const createPrBtnDiff = document.getElementById("createPrBtnDiff");
const prCreatedBanner = document.getElementById("prCreatedBanner");
const traceLog = document.getElementById("traceLog");
const step1Label = document.getElementById("step1Label");
const step2Label = document.getElementById("step2Label");

const actionBtn = document.getElementById("actionBtn");
const actionModal = document.getElementById("actionModal");
const closeModalBtn = document.getElementById("closeModalBtn");
const yamlViewer = document.getElementById("yamlViewer");
const copyYamlBtn = document.getElementById("copyYamlBtn");

let currentMode = "github";
let scenarios = [];
let activeScenario = null;
let lastGithubResult = null;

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

function setMode(mode) {
  currentMode = mode;
  document.querySelectorAll(".mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
  document.querySelectorAll(".mode-panel").forEach((p) => p.classList.toggle("active", p.id === `mode-${mode}`));
  resetPipeline();
  prCreatedBanner.style.display = "none";
  createPrBtn.style.display = "none";
  createPrBtnDiff.style.display = "none";

  if (mode === "github") {
    runBtn.textContent = "⚡ Solve Issue & Diff";
    tabIssueBtn.style.display = "inline-block";
    testsTabBtn.style.display = "none";
    sandboxIssueBar.style.display = "none";
    sourceTabLabel.textContent = "Source File";
    step1Label.textContent = "1. Scan Repo & Context";
    step2Label.textContent = "2. Locate Target File";
    switchTab("issue");
  } else {
    runBtn.textContent = "▶ Run Autonomous Fix";
    tabIssueBtn.style.display = "none";
    testsTabBtn.style.display = "inline-block";
    sandboxIssueBar.style.display = "block";
    step1Label.textContent = "1. Reproduce Failure";
    step2Label.textContent = "2. Diagnose Root Cause";
    if (activeScenario) sourceTabLabel.textContent = activeScenario.filename;
    switchTab("source");
  }
}

document.querySelectorAll(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => setMode(btn.dataset.mode));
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

function renderTrace(steps) {
  traceLog.innerHTML = "";
  for (const st of steps || []) {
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
}

// GITHUB CONNECT
ghConnectBtn.addEventListener("click", async () => {
  const repoUrl = ghRepoInput.value.trim();
  if (!repoUrl) return;
  ghConnectBtn.disabled = true;
  ghConnectBtn.textContent = "Connecting...";
  ghMeta.textContent = "";
  try {
    const res = await fetch("/api/github/inspect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repo_url: repoUrl, token: ghTokenInput.value.trim() || null }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || "Failed to connect");
    const data = await res.json();

    ghMeta.textContent = `✓ ${data.full_name} (${data.default_branch}) · ${data.file_count} files · ${data.issues.length} open issues${data.can_open_pr ? " · PRs enabled" : ""}`;

    // Populate file dropdown
    ghFileSelect.innerHTML = '<option value="">Auto-detect best file from repository</option>';
    for (const f of data.files || []) {
      const opt = document.createElement("option");
      opt.value = f;
      opt.textContent = f;
      ghFileSelect.appendChild(opt);
    }

    // Populate issues list
    ghIssuesWrap.style.display = "flex";
    ghIssueList.innerHTML = "";
    if (!data.issues.length) {
      ghIssueList.innerHTML = '<div class="empty-log">No open issues — type your own issue in the center pane!</div>';
    } else {
      for (const iss of data.issues) {
        const div = document.createElement("div");
        div.className = "issue-item";
        div.innerHTML = `<span class="inum">#${iss.number}</span>${escapeHtml(iss.title)}`;
        div.onclick = () => {
          ghIssueTitle.value = iss.title;
          ghIssueBody.value = iss.body || "";
          switchTab("issue");
        };
        ghIssueList.appendChild(div);
      }
    }
  } catch (err) {
    ghMeta.textContent = `Error: ${err.message}`;
    ghMeta.style.color = "#fca5a5";
  } finally {
    ghConnectBtn.disabled = false;
    ghConnectBtn.textContent = "Connect & Load Repo";
  }
});

// SOLVE ACTION
runBtn.addEventListener("click", async () => {
  if (currentMode === "github") await runGithubSolve();
  else await runSandboxSolve();
});

async function runGithubSolve() {
  const repoUrl = ghRepoInput.value.trim();
  const title = ghIssueTitle.value.trim();
  if (!repoUrl || !title) {
    alert("Enter a GitHub repository and an issue title first.");
    switchTab("issue");
    return;
  }

  runBtn.disabled = true;
  runBtn.textContent = "Solving Issue...";
  statusChip.textContent = "Analyzing Repo...";
  statusChip.className = "chip running";
  resetPipeline();
  prCreatedBanner.style.display = "none";
  traceLog.innerHTML = '<div class="empty-log">Scanning repository tree, locating target file, and generating minimal patch...</div>';

  try {
    const res = await fetch("/api/github/solve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        repo_url: repoUrl,
        issue_title: title,
        issue_body: ghIssueBody.value.trim(),
        target_file: ghFileSelect.value || null,
        token: ghTokenInput.value.trim() || null,
      }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || "Solve failed");
    const data = await res.json();
    lastGithubResult = data;

    sourceTabLabel.textContent = data.file_path.split("/").pop();
    codeEditor.value = data.patched_code;
    renderTrace(data.steps);
    markStep("verify", "done");
    renderDiff(data.diff.unified_diff, data.diff.additions, data.diff.deletions, data.file_path);

    prEmpty.style.display = "none";
    prCard.style.display = "block";
    prStatusBadge.textContent = "DIFF READY";
    prStatusBadge.className = "pr-badge green";
    prConfBadge.textContent = `Confidence: ${data.confidence}%`;
    prRiskBadge.textContent = `Risk: ${data.risk_level}`;
    prAttemptsBadge.textContent = `File: ${data.file_path}`;
    prTitle.textContent = data.pr_title;
    prRootCause.textContent = data.root_cause;
    prFixStrategy.textContent = data.fix_strategy;
    prBody.textContent = data.pr_body;

    createPrBtn.style.display = "inline-block";
    createPrBtnDiff.style.display = "inline-block";

    statusChip.textContent = `Patched ${data.file_path} · ${data.total_duration_ms} ms`;
    statusChip.className = "chip pass";
    switchTab("diff");
  } catch (err) {
    statusChip.textContent = "Error";
    statusChip.className = "chip warn";
    traceLog.innerHTML = `<div class="log-entry"><div class="log-head fail">error</div><div class="log-msg">${escapeHtml(err.message)}</div></div>`;
  } finally {
    runBtn.disabled = false;
    runBtn.textContent = "⚡ Solve Issue & Diff";
  }
}

async function handleOpenPR() {
  if (!lastGithubResult) return;
  const token = ghTokenInput.value.trim();
  if (!token) {
    alert("Paste a GitHub Personal Access Token (with repo Contents + Pull Requests write permission) in the left sidebar to open a real PR.");
    ghTokenInput.focus();
    return;
  }
  createPrBtn.disabled = true;
  createPrBtnDiff.disabled = true;
  createPrBtn.textContent = "Opening PR on GitHub...";
  createPrBtnDiff.textContent = "Opening PR...";

  try {
    const res = await fetch("/api/github/create-pr", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        owner: lastGithubResult.owner,
        repo: lastGithubResult.repo,
        base_branch: lastGithubResult.base_branch,
        file_path: lastGithubResult.file_path,
        patched_code: lastGithubResult.patched_code,
        pr_title: lastGithubResult.pr_title,
        pr_body: lastGithubResult.pr_body,
        token,
      }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || "Failed to open PR");
    const pr = await res.json();

    prCreatedBanner.style.display = "block";
    prCreatedBanner.innerHTML = `✅ Pull Request #${pr.pr_number} opened on GitHub! <a href="${escapeHtml(pr.pr_url)}" target="_blank" rel="noopener">View PR #${pr.pr_number} on GitHub ↗</a>`;
    statusChip.textContent = `PR #${pr.pr_number} Opened!`;
    switchTab("pr");
  } catch (err) {
    alert(`Could not open PR: ${err.message}`);
  } finally {
    createPrBtn.disabled = false;
    createPrBtnDiff.disabled = false;
    createPrBtn.textContent = "↗ Open Real Pull Request on GitHub";
    createPrBtnDiff.textContent = "↗ Open Real Pull Request";
  }
}

createPrBtn.addEventListener("click", handleOpenPR);
createPrBtnDiff.addEventListener("click", handleOpenPR);

// SANDBOX MODE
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
  traceLog.innerHTML = '<div class="empty-log">Ready. Click <strong>Run Autonomous Fix</strong> to reproduce the failure, self-heal, and open a PR diff.</div>';
  resetPipeline();
  if (currentMode === "sandbox") switchTab("source");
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
  if (scenarios.length) activeScenario = scenarios[0];
}

async function runSandboxSolve() {
  if (!activeScenario) return;
  runBtn.disabled = true;
  runBtn.textContent = "Running Agent...";
  statusChip.textContent = "Running CI Loop...";
  statusChip.className = "chip running";
  resetPipeline();
  traceLog.innerHTML = '<div class="empty-log">Executing baseline tests in isolated sandbox...</div>';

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

    renderTrace(data.steps);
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
}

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
