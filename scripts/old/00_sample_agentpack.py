"""
Step 1: take a sample of agent commits from AgentPack (the prof's dataset).

AgentPack: https://huggingface.co/datasets/nuprl/AgentPack
Columns: event_id, agent, repo, sha, description (commit message), patch (diff), date

WHY sample: AgentPack has over a million commits. We can't call the GitHub API for all
of them (rate limit is 5,000 calls/hour per token). So we take a random sample, balanced
across the 3 agents, with a cap per repo so one huge repo doesn't take over.

WHY stream: the full dataset is big. Streaming reads it piece by piece instead of
downloading everything first.

We DROP the `patch` column (too big) but keep the list of changed files, which we
need later for features like doc_only / test_only.

BEFORE RUNNING:
  1. Accept the terms on the dataset page (it's gated).
  2. Run `huggingface-cli login` once and paste your HF token.

Run:  python scripts/old/00_sample_agentpack.py          (2000 per agent)
      python scripts/old/00_sample_agentpack.py 17       (pilot: ~50 commits total)
Output: data/raw/commits.csv
"""

import csv
import sys
import re
from collections import Counter
from pathlib import Path

from datasets import load_dataset

PER_AGENT = int(sys.argv[1]) if len(sys.argv) > 1 else 2000  # commits per agent
MAX_PER_REPO = 50     # stops one busy repo from filling the sample
OUT = Path("data/raw/commits.csv")

# a diff line looks like:  diff --git a/src/app.py b/src/app.py
FILE_RE = re.compile(r"^diff --git a/(\S+) b/", re.MULTILINE)


def main():
    ds = load_dataset("nuprl/AgentPack", data_dir="train", split="train", streaming=True)
    ds = ds.shuffle(seed=42, buffer_size=10_000)  # random order, same every run (seed)

    per_agent = Counter()
    per_repo = Counter()
    OUT.parent.mkdir(parents=True, exist_ok=True)

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["repo", "sha", "agent", "date", "message", "files"])
        for row in ds:
            agent, repo = row["agent"], row["repo"]
            if per_agent[agent] >= PER_AGENT or per_repo[repo] >= MAX_PER_REPO:
                continue
            files = FILE_RE.findall(row["patch"] or "")
            w.writerow([repo, row["sha"], agent, row["date"], row["description"], ";".join(files)])
            per_agent[agent] += 1
            per_repo[repo] += 1
            if sum(per_agent.values()) % 500 == 0:
                print(dict(per_agent))
            if len(per_agent) >= 3 and all(c >= PER_AGENT for c in per_agent.values()):
                break

    print("done:", dict(per_agent), "from", len(per_repo), "repos")


if __name__ == "__main__":
    main()
