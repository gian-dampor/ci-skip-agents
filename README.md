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
cd Documents
git clone https://github.com/gian-dampor/ci-skip-agents
cd ci-skip-agents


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

## NEW (Nov 24, prof's advice): skip keywords in ALL of AgentPack
Stick with AgentPack and look at commit **messages** (they are never deleted, unlike CI records).
No GitHub calls, no workflows needed for this step.
```bash
python scripts/07_scan_skip_keywords.py            # streams all 19 files (~63 GB), smallest first, resumable
python scripts/07_scan_skip_keywords.py --summary  # print results so far
```
Outputs: `data/processed/skip_counts.csv`, `skip_commits.csv`, `skip_possible.csv` (check by hand).

## Run it
```bash
python scripts/00_sample_agentpack.py 300     # 300 commits per agent
python scripts/01_collect_workflows.py         # CI rules, once per repo
python scripts/02_classify_repos.py            # sort repos by when CI starts
python scripts/03_collect_ci_runs.py           # CI runs, only for useful repos
python scripts/04_summary.py                   # numbers + labelled table
```
### Part 2: recent commits (the main analysis)
GitHub deletes CI records on public repos after 90 days (since Oct 1, 2026), so 2025 commits
(AgentPack, AIDev) have no CI history left. Plan approved by the TA (Nov 22): use AgentPack's
**repos**, but collect their **last 85 days** of commits, tag agent vs human, then get CI runs.
```bash
python scripts/05_collect_recent_commits.py                     # needs repos.csv from script 02
python scripts/03_collect_ci_runs.py data/raw/recent_commits.csv
python scripts/06_summary_recent.py                             # agents vs humans table
```

Scripts 01, 03 and 05 skip what they already did, so if one stops halfway, just run it again.

### Why the repo filter (TA feedback)
AgentPack commits are often on side branches with no PR. CI only runs on them if the repo
runs CI on **push to all branches**. Script 02 sorts repos into:
`push-all` (best), `push-some` (only some branches, like main), `no-push` (PR / schedule / manual only),
`no-ci`, `repo-gone`. Script 03 only asks GitHub about commits in `push-all` / `push-some` repos.

Script 02 also flags **custom skip logic** in workflows (an `if:` checking for "skip" or "ignore"),
not just the official `[skip ci]` keywords. Check those by hand in `data/processed/repos.csv`.

## Pipeline
| Step | Script | Output | Status | Owner |
|---|---|---|---|---|
| 1 | `00_sample_agentpack.py` | `data/raw/commits.csv` | done | Gian |
| 2 | `01_collect_workflows.py` | `data/raw/workflows/` | done | Gian |
| 3 | `02_classify_repos.py` | `data/processed/repos.csv` | done | Gian |
| 4 | `03_collect_ci_runs.py` | `data/raw/runs/` | done | Gian |
| 5 | `04_summary.py` | `data/processed/commits_labelled.csv` | done | Gian |
| 6 | `05_collect_recent_commits.py` (agent + human, last 85 days) | `data/raw/recent_commits.csv` | done | Gian |
| 7 | `06_summary_recent.py` (agents vs humans) | `data/processed/recent_labelled.csv` | done | Gian |
| 8 | Label unnecessary runs (U1 / U2 / U3) | | todo | |
| 9 | RQ1 + RQ2 analysis | notebooks | todo | |
| 10 | Classifier (RQ3) + replay (RQ4) | | todo | |
| 11 | GitHub Action (advise-only) + demo | | todo | |
