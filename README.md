# Unnecessary CI Runs Caused by AI Coding Agents

COIS-3060H group project. We study how AI coding agents skip (or don't skip) CI compared with humans,
and build a classifier + GitHub Action that recommends when an agent commit can skip CI.

## Research questions
- **RQ1**: How do AI coding agents use CI-skip mechanisms compared with humans?
- **RQ2**: How many unnecessary CI runs do agent iterations cause?
- **RQ3**: Can existing CI-skip models accurately predict which agent commits can skip CI?
- **RQ4**: How much CI could the tool save, and at what risk?

## Folder layout
```
data/raw/         original data (prof's dataset, API responses). Never edit by hand.
data/processed/   cleaned tables (commits, ci_runs, workflows, tasks)
scripts/          Python scripts, numbered in the order you run them
notebooks/        exploration and charts
```

## Setup
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```
Make a GitHub token (Settings > Developer settings > Personal access tokens, read-only public repo access is enough)
and put it in a file called `.env`:
```
GITHUB_TOKEN=your_token_here
```
`.env` is in `.gitignore`, so it never gets pushed. **Never commit your token.**

## Data
Agent commits come from **AgentPack** ([nuprl/AgentPack](https://huggingface.co/datasets/nuprl/AgentPack)),
given to us by the prof. It has `agent, repo, sha, description, patch, date`.
It does **not** have CI runs, workflow files, or PRs, so we get those from the GitHub REST API.

The dataset is gated: accept the terms on its page, then run `huggingface-cli login`.

## Run the pilot (about 50 commits)
```bash
python scripts/00_sample_agentpack.py 17
python scripts/01_collect_workflows.py data/raw/commits.csv
python scripts/02_collect_ci_runs.py data/raw/commits.csv
python scripts/03_pilot_summary.py
```
Scripts 01 and 02 skip commits they already did, so if one stops halfway, just run it again.

## Pipeline
| Step | Script | Output | Status | Owner |
|---|---|---|---|---|
| 1 | `scripts/00_sample_agentpack.py` | `data/raw/commits.csv` | started | Gian |
| 2 | `scripts/01_collect_workflows.py` | `data/raw/workflows/` | started | Gian |
| 3 | `scripts/02_collect_ci_runs.py` | `data/raw/runs/` | started | Gian |
| 4 | `scripts/03_pilot_summary.py` (pilot table) | `data/processed/pilot.csv` | started | Gian |
| 3b | Find the PR for each commit (`/commits/{sha}/pulls`) for task-level RQ2 | | todo | |
| 3c | Human commits from the same repos + time window | | todo | |
| 4 | Label runs (skipped / U1 / U2 / U3) | `data/processed/` | todo | |
| 5 | RQ1 + RQ2 analysis | notebooks | todo | |
| 6 | Classifier (RQ3) + replay (RQ4) | | todo | |
| 7 | GitHub Action (advise-only) + demo | | todo | |
