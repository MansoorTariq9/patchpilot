# PatchPilot — Autonomous GitHub Issue-to-PR Agent

An autonomous AI engineering agent that **connects to any GitHub repository**, reads open issues (or custom bug prompts), **discovers the target file from the repository tree**, generates a minimal surgical patch with a color-coded unified diff, and **opens a real Pull Request on GitHub**.

Also includes an isolated Python test sandbox with self-healing retry loops (up to 3 attempts) for instant 1-click demos.

## Architecture

```mermaid
flowchart LR
    CI["Failing CI / Bug Scenario"] --> Repro["Isolated Pytest Sandbox"]
    Repro -->|Traceback| Agent["PatchPilot LLM Agent"]
    Agent --> Patch["Minimal Candidate Patch"]
    Patch --> Verify["Re-Run Pytest Sandbox"]
    Verify -->|Fail (Retry ≤ 3x)| Agent
    Verify -->|Pass| PR["Unified Diff + PR Summary + Risk/Confidence"]
```

## Key Features
* **Real Execution Sandbox:** Runs actual `pytest` in a temporary isolated directory with strict timeout and cleanup.
* **Self-Healing Retry Loop:** Feeds any remaining failure traceback back to the agent automatically until all tests pass (up to 3 attempts).
* **Drop-In GitHub Action:** Includes [`github-action/patchpilot.yml`](github-action/patchpilot.yml) ready to copy into any repo's `.github/workflows/`.
* **Color-Coded Diff & PR Viewer:** Inspect exact line additions/deletions, blast radius, confidence, risk level, and Markdown PR notes.
* **3 Pre-Loaded Production Failure Scenarios:**
  1. *Silent AM→PM Coercion & Double-Booking* (`scheduler.py`)
  2. *RRF Hybrid Search Rank & Accumulation Bug* (`retrieval.py`)
  3. *Spoken Email Normalizer Corrupting Substrings* (`normalizer.py`)

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add OPENAI_API_KEY
uvicorn app.main:app --reload --port 8005
```

Open `http://localhost:8005` and click **▶ Run Autonomous Fix**!

## Run Tests
```bash
pytest -v
```
