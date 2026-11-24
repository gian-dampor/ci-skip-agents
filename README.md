# Do AI coding agents skip CI? (COIS-3060H group project)

**CI** (Continuous Integration) = GitHub automatically runs tests every time someone pushes a commit.
Developers can tell GitHub to **skip** that, for example by writing `[skip ci]` in the commit message.

We study **how often AI coding agents (Claude Code, Codex, Cursor) skip CI, and how they do it**,
using the commit messages in the AgentPack dataset.

---

## Where we are now (Nov 24, 2026)

The prof's direction: **use AgentPack, read ALL of it (not random samples), and look at the commit
messages** for skip keywords. Find out what % of agent commits skip CI, whether the skip is explicit,
and what patterns the messages have. We write the analysis script; the prof / TA can run it on the full data.

| Step | What | Status | Who |
|---|---|---|---|
| 1 | Scan AgentPack commit messages for skip keywords (`scripts/07_scan_skip_keywords.py`) | script done, small run next | Gian |
| 2 | Analyze patterns: which keywords, which kinds of commits, % per agent (script 08) | to do | |
| 3 | Send script to the prof / TA (Daniel) to run on all of AgentPack | to do | |
| 4 | Human skips for comparison (RQ3): from the AIDev dataset | to do, ask Daniel | |
| 5 | Update the report (Part 3 data section) to match this plan | to do | |

**Want to help? Put your name in the "Who" column and tell the group.**

---

## Setup (once per computer)

1. Install Git and Python (Windows, in a terminal), then close and reopen VS Code:
   ```
   winget install --id Git.Git -e
   winget install -e --id Python.Python.3.12
   ```
2. Get the code (log in with the GitHub account that was invited to this repo):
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
4. **Get the data from Gian.** Only Gian runs the AgentPack scan (it needs a Hugging Face login).
   He shares the results as a zip: unzip it so you have `ci-skip-agents\data\processed\...`.
   You do **not** need a Hugging Face account or any token.

**Every time you come back:** `cd Documents\ci-skip-agents`, then `.venv\Scripts\activate`, then `git pull`.

---

## What to run now

> **Groupmates:** you don't run the scan. Use the results Gian shares (step 4 above).
> The commands below are for Gian and the prof / TA.

**Small run** (first 20,000 commits of each AgentPack file, about 380,000 commits):
```
python scripts/07_scan_skip_keywords.py --limit 20000
```
**Full run** (all of AgentPack, about 63 GB to read, hours; for the prof / TA):
```
python scripts/07_scan_skip_keywords.py
```
**See the results** (anyone with the shared data can run this, no login needed):
```
python scripts/07_scan_skip_keywords.py --summary
python scripts/07_scan_skip_keywords.py --limit 20000 --summary
```

It does **not** pick commits at random: it reads each file from the top. If it stops, run the same
command again and it continues with the next file.

**What you get** (small run in `data/processed/sample_20000/`, full run in `data/processed/`):
| File | What's in it |
|---|---|
| `skip_counts.csv` | for each AgentPack file: how many commits, how many skip commits |
| `skip_commits.csv` | every commit with an **official** skip keyword (explicit skip) |
| `skip_possible.csv` | other skip-like wording that GitHub does NOT treat as a skip, to check by hand |

Official skip keywords (from [GitHub's docs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)):
`[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`, `skip-checks: true`.

---

## Rules for the repo
- **Code goes on GitHub, data does not.** `data/` is too big; share it as a zip if needed.
- **Never upload your `.env` file or any token.** (It's already blocked by `.gitignore`.)
- Before you change anything: `git pull`. After: `git add .`, `git commit -m "what you did"`, `git push`.

---

## Old approach (on hold) — `scripts/old/`

Before the prof's advice, we tried to get **CI run records** from GitHub for agent commits.
Don't run these unless we decide to go back to it.

What we learned (useful for the report):
- **GitHub deletes CI run records after 90 days** on public repos (since Oct 1, 2026,
  [changelog](https://github.blog/changelog/2026-10-01-actions-retention-now-covers-checks-runs-and-statuses)).
  AgentPack is from 2025, so its CI history is gone. Commit messages are NOT deleted, which is why
  we now use messages.
- Of 673 AgentPack repos we checked: 24% deleted, 37% no CI, only 10% run CI on every push.
- In the last 85 days of 72 repos: agents never used `[skip ci]` (0 of ~4,000 agent commits).

Old run order (for reference): `00 → 01 → 02 → 05 → 03 → 06`, all in `scripts/old/`
(these need a GitHub token in a `.env` file: `GITHUB_TOKEN=...`).
