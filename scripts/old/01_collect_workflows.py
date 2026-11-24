"""
Step 2: download the GitHub Actions workflow files, ONCE PER REPO.

WHY: workflow files are the repo's CI rules. The `on:` part says WHEN CI starts
(on every push? only on PRs?). Script 02 uses that to decide which repos are worth
looking at.

WHY once per repo (not per commit): a repo's rules rarely change between commits,
and this saves thousands of API calls. We read the rules as they were at the repo's
latest sampled commit. If that commit is gone, we fall back to the repo's main branch.

Input : data/raw/commits.csv   (from script 00)
Output: data/raw/workflows/<owner>__<name>/*.yml  + meta.json (what we found)

Run:  python scripts/old/01_collect_workflows.py
"""

import csv
import json
from pathlib import Path

from github_api import get, get_raw

# some commits have huge messages or file lists; let the CSV reader handle big fields
csv.field_size_limit(2**31 - 1)

COMMITS = Path("data/raw/commits.csv")
OUT_DIR = Path("data/raw/workflows")
API = "https://api.github.com/repos"


def latest_sha_per_repo():
    latest = {}  # repo -> (date, sha)
    with open(COMMITS, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["repo"] not in latest or row["date"] > latest[row["repo"]][0]:
                latest[row["repo"]] = (row["date"], row["sha"])
    return {repo: sha for repo, (_, sha) in latest.items()}


def fetch(repo, sha):
    folder = OUT_DIR / repo.replace("/", "__")
    if (folder / "meta.json").exists():
        return "cached"

    # 1) try the rules as they were at our commit
    ref_used = sha
    listing = get(f"{API}/{repo}/contents/.github/workflows", params={"ref": sha})
    # 2) commit gone? try the main branch instead
    if listing is None:
        ref_used = "default branch"
        listing = get(f"{API}/{repo}/contents/.github/workflows")
    # 3) still nothing: is the whole repo gone, or does it just have no CI?
    repo_found = True
    if listing is None:
        repo_found = get(f"{API}/{repo}") is not None
        listing = []

    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for item in listing:
        if item.get("type") == "file" and item["name"].endswith((".yml", ".yaml")):
            (folder / item["name"]).write_text(get_raw(item["download_url"]), encoding="utf-8")
            names.append(item["name"])

    meta = {"repo": repo, "repo_found": repo_found, "ref_used": ref_used, "workflows": names}
    (folder / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    if not repo_found:
        return "repo gone"
    return f"{len(names)} workflows" if names else "no workflows"


def main():
    repos = latest_sha_per_repo()
    print(f"{len(repos)} repos to check")
    for i, (repo, sha) in enumerate(repos.items(), 1):
        print(f"[{i}/{len(repos)}] {repo}: {fetch(repo, sha)}")


if __name__ == "__main__":
    main()
