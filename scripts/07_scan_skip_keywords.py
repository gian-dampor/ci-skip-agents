"""
Step (new, prof's advice Nov 24): search ALL of AgentPack's commit messages for CI-skip keywords.

WHY: the prof said to stick with AgentPack and look at the commit MESSAGES.
GitHub deletes old CI records, but commit messages are kept forever, and AgentPack
already has them. So this needs no GitHub calls and no CI runs.

A random sample (like our 900) finds almost no skip commits because they are rare.
So instead of sampling, we read EVERY commit and keep the ones that matter.

Skip keywords (from GitHub's docs, skip-workflow-runs):
  [skip ci]  [ci skip]  [no ci]  [skip actions]  [actions skip]  skip-checks: true
We also save "possible" skips (other wording like "skip ci" without brackets,
"[skip build]", "[ci-skip]") in a separate file to check by hand.

HOW: AgentPack is 27 files (~63 GB compressed, mostly code diffs). We STREAM each
file from Hugging Face (nothing is saved to disk), read it line by line, and only
look closely at lines that contain the word "skip". Smallest files go first, so you
get results quickly. Each finished file is remembered, so if it stops, run it again
and it continues with the next file.

Note: for Codex, AgentPack's "description" is the PR description, not a commit message.

Needs: `hf auth login` done once (AgentPack is gated).

Output:
  data/processed/skip_counts.csv     commits and skip commits per file (agent + month)
  data/processed/skip_commits.csv    every commit with an official skip keyword
  data/processed/skip_possible.csv   other skip-like wording, to check by hand

Run:  python scripts/07_scan_skip_keywords.py                  (ALL of AgentPack: for the prof / Daniel)
      python scripts/07_scan_skip_keywords.py --limit 20000     (small run: first 20,000 commits per file)
      python scripts/07_scan_skip_keywords.py --summary         (just print the results so far)

A small run and a full run save to different folders, so they never mix:
  --limit N -> data/processed/sample_N/      no limit -> data/processed/
"""

import csv
import gzip
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = "datasets/nuprl/AgentPack/train"
LIMIT = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
OUT_DIR = Path("data/processed") / (f"sample_{LIMIT}" if LIMIT else "")
COUNTS = OUT_DIR / "skip_counts.csv"
HITS = OUT_DIR / "skip_commits.csv"
POSSIBLE = OUT_DIR / "skip_possible.csv"

OFFICIAL_RE = re.compile(r"\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:\s*true",
                         re.IGNORECASE)
POSSIBLE_RE = re.compile(r"\[?\s*(skip[ _-]?(ci|build|tests?|checks?|ci/cd|workflow|actions?)|ci[ _-]skip)\s*\]?",
                         re.IGNORECASE)
QUICK_RE = re.compile(rb"skip", re.IGNORECASE)  # cheap first filter on the raw line
FIELDS = ["file", "agent", "repo", "sha", "date", "keyword", "message"]


def agent_of(filename):
    return {"claude": "Claude Code", "codex": "Codex", "cursor": "Cursor Agent"}[filename.split("-")[0]]


def scan(stream, filename):
    """Read one gzip stream. Return (n_commits, official hits, possible hits)."""
    n, hits, possible = 0, [], []
    with gzip.GzipFile(fileobj=stream) as gz:
        for raw in io.BufferedReader(gz, buffer_size=1 << 20):
            if LIMIT and n >= LIMIT:
                break  # small run: stop this file early
            n += 1
            if not QUICK_RE.search(raw):
                continue  # no "skip" anywhere in this commit: nothing to check
            row = json.loads(raw)
            msg = row.get("description") or ""
            base = {"file": filename, "agent": row.get("agent") or agent_of(filename),
                    "repo": row.get("repo"), "sha": row.get("sha"), "date": row.get("date"),
                    "message": msg[:2000]}
            m = OFFICIAL_RE.search(msg)
            if m:
                hits.append({**base, "keyword": m.group(0)})
                continue
            m = POSSIBLE_RE.search(msg)
            if m:
                possible.append({**base, "keyword": m.group(0)})
            if n % 100_000 == 0:
                print(f"    {n:,} commits read...")
    return n, hits, possible


def append(path, rows, fields):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerows(rows)


def done_files():
    if not COUNTS.exists():
        return set()
    return {r["file"] for r in csv.DictReader(open(COUNTS, encoding="utf-8"))}


def summary():
    if not COUNTS.exists():
        print("No results yet.")
        return
    csv.field_size_limit(2**31 - 1)
    total, skips = Counter(), Counter()
    for r in csv.DictReader(open(COUNTS, encoding="utf-8")):
        total[r["agent"]] += int(r["commits"])
        skips[r["agent"]] += int(r["skip_commits"])
    kw = Counter()
    if HITS.exists():
        for r in csv.DictReader(open(HITS, encoding="utf-8")):
            kw[(r["agent"], r["keyword"].lower())] += 1
    print(f"\n{'agent':14}{'commits read':>14}{'skip commits':>14}{'skip %':>9}")
    for a in sorted(total):
        print(f"{a:14}{total[a]:>14,}{skips[a]:>14,}{100 * skips[a] / max(total[a], 1):>8.3f}%")
    if kw:
        print("\nWhich keywords:")
        for (a, k), v in sorted(kw.items()):
            print(f"  {a:14} {k:20} {v}")
    print(f"\nFiles finished: {len(done_files())} of 19. Possible skips to check by hand: {POSSIBLE}")


def main():
    from huggingface_hub import HfFileSystem
    fs = HfFileSystem()
    files = sorted(fs.ls(REPO, detail=True), key=lambda f: f["size"])
    files = [f for f in files if f["name"].endswith(".jsonl.gz")]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    done = done_files()

    for i, f in enumerate(files, 1):
        name = f["name"].rsplit("/", 1)[-1]
        if name in done:
            continue
        print(f"[{i}/{len(files)}] {name} ({f['size'] / 1e9:.2f} GB)")
        with fs.open(f["name"], "rb", block_size=8 << 20) as stream:
            n, hits, possible = scan(stream, name)
        append(HITS, hits, FIELDS)
        append(POSSIBLE, possible, FIELDS)
        # counts last: a file only counts as done once its hits are saved
        append(COUNTS, [{"file": name, "agent": agent_of(name), "commits": n,
                         "skip_commits": len(hits), "possible": len(possible)}],
               ["file", "agent", "commits", "skip_commits", "possible"])
        print(f"    done: {n:,} commits, {len(hits)} skip, {len(possible)} possible")
    summary()


if __name__ == "__main__":
    summary() if "--summary" in sys.argv else main()
