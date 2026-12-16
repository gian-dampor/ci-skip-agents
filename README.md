# Do AI coding agents skip CI? (COIS-3060H group project)

**CI** (Continuous Integration) = GitHub automatically runs tests every time someone pushes code.
Developers can tell GitHub to **skip** that, for example by writing `[skip ci]` in the commit message.

We study **how AI coding agents (Claude Code, Copilot, Cursor, Devin...) use CI compared with humans**:
when they skip it, how often their CI fails, how much it costs, and when skipping would be safe.

---

## Where we are now (Dec 16, 2026)

We now use **one dataset for every RQ**: the **CISkip dataset** from Prof. Ghaleb (shared Dec 8),
built from the AIDev v5 repos. It has the last 90 days of PRs, commits and CI runs for **agents and humans**.

| RQ | Question | Who | Status |
|---|---|---|---|
| RQ1 | To what extent do AI coding agents skip CI compared to humans? | Henry | to do |
| RQ2 | How do CI reliability and execution costs inform CI-skipping decisions for agents and humans? | Kirsh | to do |
| RQ3 | What makes a CI skip safe? (`scripts/09_rq3_safe_skip.py`) | Gian | first results |
| RQ4 | To what extent can we predict safe CI skips? (SmartBuildSkip) | Joe | to do |

### Getting the CISkip data
1. Download it from the SharePoint link in the group chat (README + `data/` folder with 3 files).
2. Put the 3 files here: `data/raw/ciskip/prs.csv.gz`, `commits.csv.gz`, `runs.csv.gz`.
3. They are **not uploaded to GitHub** (too big, `runs.csv.gz` is over 200 MB). `.gitignore` already blocks `data/raw/`.

**Two rules when you use it:**
- Drop rows labelled `bot_other` (bots like Dependabot, not humans).
- For CI questions, keep only commits where CI ran (`n_runs > 0`).

Compare agents and humans **inside the same repo**, then combine the repos.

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
Full results are in `data/processed/`.

**Next (new direction from the prof and TA, Nov 27):** the prof is collecting a new 2026 AIDev
dataset with agent and human PRs **and their CI runs**. When it's ready, we compare agent vs human PRs on:
CI failure rate, CI cost (time and runs per PR), which jobs fail (test / lint / build),
how many PRs could have safely skipped CI, and maybe a model that predicts CI pass/fail.

| Step | What | Status | Who |
|---|---|---|---|
| 1 | Scan all AgentPack commit messages for skip keywords (`scripts/07_scan_skip_keywords.py`) | done | Gian |
| 2 | Check the "possible" skips by hand (`data/processed/skip_possible.csv`) | to do | |
| 3 | Wait for the prof's 2026 AIDev dataset | waiting | |
| 4 | Agents vs humans: CI failure rate, cost, skip-safety | to do (needs step 3) | |

**Want to help? Put your name in the "Who" column and tell the group.**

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
