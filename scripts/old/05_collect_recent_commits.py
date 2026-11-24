"""
Step 6: collect RECENT commits (last 85 days) from the repos AgentPack found.

WHY: GitHub deletes CI records on public repos after 90 days (since Oct 1, 2026).
AgentPack's own commits are from 2025, so their CI history is gone. But the REPOS
are still useful: we know agents work there. So we take those repos and grab their
recent commits, whose CI records still exist. (Approved by the TA, Nov 22.)

We only use repos where CI can start on a push (push-all / push-some from script 02).
GitHub's commit list gives the repo's MAIN branch, which is what push-some repos test.

Each commit gets tagged using the same signs AgentPack used:
  Claude Code   message has "Co-Authored-By: Claude" or "Generated with [Claude Code]"
  Cursor Agent  author is "Cursor Agent" / cursoragent@cursor.com
  Copilot       author is the Copilot coding agent              (best guess, check by hand)
  Devin         author is devin-ai-integration                   (best guess, check by hand)
  bot           any other [bot] account (dependabot etc.)       -> left out
  human         everything else
Codex is hard to spot from a commit alone (AgentPack found it through PR links), so
Codex commits will mostly show up as "human". That's a known limitation.

To keep API calls reasonable: we keep ALL agent commits, plus a random sample of
human commits from the SAME repos (as many as the agent commits, at least 5).
Repos with no agent commits in the window are skipped.

Input : data/processed/repos.csv
Output: data/raw/recent_commits_all.csv   (everything we saw)
        data/raw/recent_commits.csv       (agent + sampled human -> use this next)

Run:  python scripts/old/05_collect_recent_commits.py
"""

import csv
import random
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from github_api import get

REPOS = Path("data/processed/repos.csv")
OUT_ALL = Path("data/raw/recent_commits_all.csv")
OUT = Path("data/raw/recent_commits.csv")
DAYS = 85          # a bit under GitHub's 90-day limit, to be safe
MAX_PAGES = 3      # up to 300 commits per repo
USEFUL = {"push-all", "push-some"}

CLAUDE_RE = re.compile(r"co-authored-by:\s*claude|generated with \[claude code\]", re.IGNORECASE)
FIELDS = ["repo", "sha", "date", "author_type", "agent", "author_name", "author_login", "message"]


def tag(c):
    """Return (author_type, agent) for one commit from the GitHub API."""
    msg = c["commit"]["message"] or ""
    name = (c["commit"]["author"] or {}).get("name") or ""
    email = (c["commit"]["author"] or {}).get("email") or ""
    login = (c.get("author") or {}).get("login") or ""
    who = f"{name} {email} {login}".lower()

    if CLAUDE_RE.search(msg):
        return "agent", "Claude Code"
    if "cursoragent@cursor.com" in who or "cursor agent" in who:
        return "agent", "Cursor Agent"
    if login.lower() == "copilot" or "copilot-swe-agent" in who:
        return "agent", "Copilot"
    if "devin-ai-integration" in who:
        return "agent", "Devin"
    if login.endswith("[bot]") or "[bot]" in name:
        return "bot", ""
    return "human", ""


def recent_commits(repo, since):
    rows = []
    for page in range(1, MAX_PAGES + 1):
        data = get(f"https://api.github.com/repos/{repo}/commits",
                   params={"since": since, "per_page": 100, "page": page})
        if not data:
            break
        for c in data:
            if len(c.get("parents", [])) > 1:
                continue  # skip merge commits (our plan filters these out)
            kind, agent = tag(c)
            rows.append({"repo": repo, "sha": c["sha"], "date": c["commit"]["author"]["date"],
                         "author_type": kind, "agent": agent,
                         "author_name": c["commit"]["author"]["name"],
                         "author_login": (c.get("author") or {}).get("login") or "",
                         "message": c["commit"]["message"]})
        if len(data) < 100:
            break
    return rows


def main():
    random.seed(42)
    since = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    repos = [r["repo"] for r in csv.DictReader(open(REPOS, encoding="utf-8")) if r["class"] in USEFUL]
    print(f"{len(repos)} push-all / push-some repos, commits since {since[:10]}")

    everything, keep = [], []
    for i, repo in enumerate(repos, 1):
        rows = recent_commits(repo, since)
        everything += rows
        agents = [r for r in rows if r["author_type"] == "agent"]
        humans = [r for r in rows if r["author_type"] == "human"]
        if agents:
            keep += agents + random.sample(humans, min(len(humans), max(len(agents), 5)))
        print(f"[{i}/{len(repos)}] {repo}: {len(rows)} commits, {len(agents)} agent, {len(humans)} human")

    for path, rows in [(OUT_ALL, everything), (OUT, keep)]:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)

    print("\nAll recent commits:", dict(Counter(r["agent"] or r["author_type"] for r in everything)))
    print("Kept for CI lookup:", dict(Counter(r["agent"] or r["author_type"] for r in keep)),
          f"from {len({r['repo'] for r in keep})} repos")
    print(f"Saved {OUT_ALL} and {OUT}")


if __name__ == "__main__":
    main()
