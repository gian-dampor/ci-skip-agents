# Do AI coding agents skip CI? (COIS-3060H group project)

**CI** (Continuous Integration) = GitHub automatically runs tests every time someone pushes code.
Developers can tell GitHub to **skip** that, for example by writing `[skip ci]` in the commit message.

We study **how AI coding agents (Claude Code, Copilot, Cursor, Devin...) use CI compared with humans**:
when they skip it, how often their CI fails, how much it costs, and when skipping would be safe.

---

## Research questions

We use **one dataset for every RQ**: the **CISkip dataset** from Prof. Ghaleb, built from the AIDev v5 repos.
It has the last 90 days of PRs, commits and CI runs for **agents and humans**.

| RQ | Question | Who |
|---|---|---|
| RQ1 | To what extent do AI coding agents skip CI compared to humans? | Henry Lee |
| RQ2 | How do CI reliability and execution costs inform CI-skipping decisions for agents and humans? | Krish Chougule |
| RQ3 | What makes a CI skip safe? | Gian Dampor |
| RQ4 | To what extent can we predict safe CI skips? (SmartBuildSkip) | Joseph Gosselin |

---

## Setup (once per computer)

1. Install Git and Python (Windows, in a terminal), then close and reopen VS Code:
   ```
   winget install --id Git.Git -e
   winget install -e --id Python.Python.3.12
   ```
2. Get the code:
   ```
   cd Documents
   git clone https://github.com/gian-dampor/ci-skip-agents
   cd ci-skip-agents
   ```
3. Make the project's Python environment and install the libraries:
   ```
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   You should see `(.venv)` at the start of the line.
   (On Mac/Linux: `source .venv/bin/activate` instead.)

**Every time you come back:** `cd Documents\ci-skip-agents`, then `.venv\Scripts\activate`, then `git pull`.

---

## Get the data

1. Download the 3 cleaned files. The link is in our report.
2. Put them in the `data/` folder.

| File | What's in it |
|---|---|
| `data/prs.csv.gz` | One row per PR |
| `data/commits.csv.gz` | One row per commit, with the change type and CI results |
| `data/runs.csv.gz` | One row per CI run |

The files are **already cleaned**, so you don't need to run `10_clean_ciskip.py`. That script shows how we did it:
- Removed `bot_other` rows (bots like Dependabot).
- Added `who` (human or agent).
- Added `change_type` to commits (doc-only, test-only, source changed, other).
- Added `ci_ran` to commits (1 if CI ran).

**Good to know:** the data is too big for GitHub. Don't unzip the files, Python reads `.gz` directly. Don't open them in Excel, it stops at about 1 million rows.

---

## Run the scripts

Run these from the main folder:
```
python scripts/rq1_analysis.py
python scripts/rq2_analysis.py
python scripts/rq2_cost.py
python scripts/09_rq3_safe_skip.py
```

**RQ4** has 4 scripts. Run them **in this order**, because each one uses files from the one before:
```
python scripts/clean_data.py
python scripts/rq4_classifier_human_data_trained.py
python scripts/rq4_smartbuildskip_per_repo.py
python scripts/rq4_classifier_comparison.py
```
1. `clean_data.py` makes the train and test files in `data/rq4/` (takes about 30 seconds).
2. The other 3 train the models and save their results in `results/rq4_results/`. They can take a while (several minutes each), so let them finish.

### Extra: does repo history help RQ4? (future work, not in the report)
`rq4_repo_history_experiment.py` uses the same data, split and settings as RQ4, but adds 3 repo history features: the repo's past failure rate, failures in its last 10 builds, and builds since its last failure. These only use builds **before** each commit, so nothing from the future leaks in. Run it after `clean_data.py`:
```
python scripts/rq4_repo_history_experiment.py
```
It saves `results/rq4_results/repo_history_experiment.csv`. In our run, repo history raised the AUC on first failures from about 0.49 to 0.70 for humans and 0.64 for agents. A check with shuffled labels gave AUC 0.49 to 0.50, as expected.

| Script | RQ | What it does | Results | Who |
|---|---|---|---|---|
| `rq1_analysis.py` | RQ1 | How often agents and humans skip CI: skip keywords in PR titles, recorded skipped runs and PRs with no CI. Also skips by change type. | Tables and 4 charts in `results/rq1/` | Henry Lee |
| `rq2_analysis.py` | RQ2 | How often CI fails for agents and humans, for commits and for PRs, across all repos and inside the same repo. | Tables and 1 chart in `results/rq2/` | Krish Chougule |
| `rq2_cost.py` | RQ2 | How much CI time agents and humans use per commit, inside the same repo, and how much CI time went to commits where nothing failed. | Printed on screen | Krish Chougule, Gian Dampor |
| `09_rq3_safe_skip.py` | RQ3 | CI failure rate by change type and by size, agents vs humans, with a test for whether the gaps are real. | Printed on screen, saved in `results/rq3/` | Gian Dampor |
| `clean_data.py` | RQ4 | Gets the data ready for RQ4: keeps commits with a pass or fail result, sorts them by date, splits humans and agents, and splits each into older (train, 90%) and newer (test, 10%) commits. | Train and test files in `data/rq4/` | Joseph Gosselin |
| `rq4_classifier_human_data_trained.py` | RQ4 | Trains a SmartBuildSkip-style model on human commits and tests it on human and agent commits: precision, recall and F1, and how much CI is saved at thresholds from 0% to 50%. | `results_prediction.csv`, `results_savings.csv` in `results/rq4_results/` | Joseph Gosselin |
| `rq4_smartbuildskip_per_repo.py` | RQ4 | Same model, scored inside each repo, with a Wilcoxon test comparing humans and agents. | `c1_*.csv` in `results/rq4_results/` | Joseph Gosselin |
| `rq4_classifier_comparison.py` | RQ4 | Compares the paper's model with a second model that uses more features (each with paper and tuned settings), ranked with the Scott-Knott ESD test. | `c2_*.csv` in `results/rq4_results/` | Joseph Gosselin |
| `10_clean_ciskip.py` | all | Cleans the original data (already done). | `data/` | Gian Dampor |

**Rules for every RQ**
- For CI results, use only commits where CI ran (`ci_ran == 1`).
- Compare agents and humans **inside the same repo**, then combine the repos.

---

## Rules for the repo
- **Result tables and charts go on GitHub** in `results/`. The big data files in `data/` stay out.
- **Never upload your `.env` file or any token.** (It's already blocked by `.gitignore`.)
- Before you change anything: `git pull`. After: `git add .`, `git commit -m "what you did"`, `git push`.

---

## Pilot (Nov 29, 2026): AgentPack scan

Before we had the CISkip data, we tried AgentPack. We dropped it as main data because it has no humans and no CI runs.

**Done:** we scanned **all 1,876,164 AgentPack commits** for official skip keywords.

| Agent | Commits | Explicit skips | Rate |
|---|---|---|---|
| Claude Code | 1,070,995 | 387 | 0.036% |
| Cursor | 135,269 | 14 | 0.010% |
| Codex | 669,900 | 7 | 0.001% |

Agents almost never skip CI on purpose (370 `[skip ci]`, 38 `[ci skip]`, 0 for the other keywords).
Full results are in `data/processed/`. This is only a pilot: our final results use the CISkip data above.

`08_aidev_human_vs_agent.py` was our first human vs agent skip comparison. It's also part of the pilot.

### Run the pilot again (optional)

**See the results** (no login needed, uses the files already in `data/processed/`):
```
python scripts/07_scan_skip_keywords.py --summary
```

**Run the scan yourself** (needs a free Hugging Face account: run `hf auth login` first, or `huggingface-cli login` on older versions).
The script reads AgentPack straight from Hugging Face, so nothing big is downloaded.

- Small test (first 20,000 commits of each of the 19 files, about 380,000 commits, quick):
  ```
  python scripts/07_scan_skip_keywords.py --limit 20000
  ```
- Full run (all of AgentPack, about 63 GB to read, takes hours):
  ```
  python scripts/07_scan_skip_keywords.py
  ```

It reads each file from the top (not random) and does the smallest files first.
If it stops, run the same command again and it continues with the next file.

**What you get** (full run in `data/processed/`, `--limit N` runs in `data/processed/sample_N/`):

| File | What's in it |
|---|---|
| `skip_counts.csv` | for each AgentPack file: how many commits, how many skip commits |
| `skip_commits.csv` | every commit with an **official** skip keyword (explicit skip) |
| `skip_possible.csv` | other skip-like wording that GitHub does NOT treat as a skip, to check by hand |

Official skip keywords (from [GitHub's docs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)):
`[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`, `skip-checks: true`.

**Notes on the data:**
- For Codex, AgentPack stores the PR description, not the commit message.
- We read 135,269 Cursor commits; the AgentPack paper reports 186,044. Still checking why.

---

## Old approach (on hold): `scripts/old/`

Before the prof's advice, we tried to get **CI run records** from GitHub for agent commits.

What we learned:
- **GitHub deletes CI run records after 90 days** on public repos (since Oct 1, 2026,
  [changelog](https://github.blog/changelog/2026-10-01-actions-retention-now-covers-checks-runs-and-statuses)).
  AgentPack is from 2025, so its CI history is gone. Commit messages are NOT deleted, which is why
  we switched to messages.
- Of 673 AgentPack repos we checked: 24% deleted or private, 37% no CI, only 10% run CI on every push.
- Small test on the last 85 days of 72 repos: agents never used `[skip ci]`, and humans used more CI
  per commit than Claude Code (9.4 runs / 148 min vs 6.3 runs / 52 min). Small sample, first look only.

Old run order (for reference): `00 → 01 → 02 → 05 → 03 → 06`, all in `scripts/old/`
(these need a GitHub token in a `.env` file: `GITHUB_TOKEN=...`).
