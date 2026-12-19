# Do AI coding agents skip CI? (COIS-3060H group project)

**CI** (Continuous Integration) = GitHub automatically runs tests every time someone pushes code.
Developers can tell GitHub to **skip** that, for example by writing `[skip ci]` in the commit message.

We study **how AI coding agents (Claude Code, Copilot, Cursor, Devin...) use CI compared with humans**:
when they skip it, how often their CI fails, how much it costs, and when skipping would be safe.

---

## Where we are now (Dec 16, 2026)

We now use **one dataset for every RQ**: the **CISkip dataset** from Prof. Ghaleb (shared Dec 8),
built from the AIDev v5 repos. It has the last 90 days of PRs, commits and CI runs for **agents and humans**.

| RQ | Question | Who |
|---|---|---|
| RQ1 | To what extent do AI coding agents skip CI compared to humans? (`scripts/rq1_analysis.py`) | Henry Lee |
| RQ2 | How do CI reliability and execution costs inform CI-skipping decisions for agents and humans? | Kirsh Chougule |
| RQ3 | What makes a CI skip safe? (`scripts/09_rq3_safe_skip.py`) | Gian Dampor |
| RQ4 | To what extent can we predict safe CI skips? (SmartBuildSkip) | Joseph Gosselin |

### Getting the CISkip data

| File | What's in it |
|---|---|
| `prs.csv.gz` | One row per PR |
| `commits.csv.gz` | One row per commit, with the change type and CI results |
| `runs.csv.gz` | One row per CI run |

**Option 1 (easiest): use the cleaned files**
1. Download the 3 cleaned files from the link in the group chat.
2. Put them in `data/raw/ciskip/`.

**Option 2: clean the original files yourself**
1. Put the 3 original files (SharePoint link from Daniel) in `data/raw/ciskip/`.
2. Run `python scripts/10_clean_ciskip.py` (about 3 minutes).
3. The cleaned files are saved in `data/raw/ciskip/clean/`, with `_clean` in their names.

**Cleaned or original?** Only the cleaned files have a `who` column (human or agent).
The cleaned commits also have `change_type` (doc-only, test-only, source changed, other) and `ci_ran` (1 if CI ran).

**Good to know**
- The data is not on GitHub because it's too big.
- Don't unzip the files. Python reads `.gz` directly.
- Don't open them in Excel. It stops at about 1 million rows.

**Rules for every RQ**
- No `bot_other` rows (bots like Dependabot). The cleaned files already have them removed.
- For CI results, use only commits where CI ran (`ci_ran == 1`).
- Compare agents and humans **inside the same repo**, then combine the repos.

### Scripts
| Script | RQ | What it does | Who |
|---|---|---|---|
| `scripts/10_clean_ciskip.py` | all | Cleans the original data: removes bots, adds `who`, `change_type` and `ci_ran` | Gian Dampor |
| `scripts/09_rq3_safe_skip.py` | RQ3 | CI failure rate by change type (doc-only, test-only, source, other), agents vs humans: across all repos, inside the same repo, a test for whether the gaps are real, and whether bigger changes fail more | Gian Dampor |
| `scripts/rq1_analysis.py` | RQ1 | How often agents and humans skip CI: skip keywords in PR titles, recorded skipped runs and PRs with no CI, across all repos and inside the same repo. Also skips by change type. Saves tables and 4 charts in `results/rq1/` | Henry Lee |
| _add yours_ | RQ2 | | Kirsh Chougule |
| _add yours_ | RQ4 | | Joseph Gosselin |

Run any script from the main folder, for example `python scripts/09_rq3_safe_skip.py`.
If you used Option 2 for the data, run RQ1 like this:
```
python scripts/rq1_analysis.py --data data/raw/ciskip/clean --prs prs_clean.csv.gz --commits commits_clean.csv.gz
```
When you add your script, put a row in this table with one line on what it does.
Pilot scripts (not used for the final results): `07_scan_skip_keywords.py` searches AgentPack commits for skip keywords, and `08_aidev_human_vs_agent.py` was the first human vs agent skip comparison. The first approach is in `scripts/old/`. More on the pilot further down.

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

## How to run it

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

## Rules for the repo
- **Result tables go on GitHub** (`data/processed/`). Raw data (`data/raw/`) stays out, it's too big.
- **Never upload your `.env` file or any token.** (It's already blocked by `.gitignore`.)
- Before you change anything: `git pull`. After: `git add .`, `git commit -m "what you did"`, `git push`.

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
