"""
Step 2: download the GitHub Actions workflow files for each commit.

WHY: CI-run records only tell us "CI ran" or "CI didn't run". The workflow YAML
tells us WHY. For example, a `paths-ignore: ['**.md']` rule means a README-only
commit is skipped by the config, not by the agent. We need this for:
  - RQ1: config-skip vs agent-skip
  - U1 label: "the commit only changed files the workflow doesn't build/test"

We fetch the workflows *at that commit* (ref=sha), because workflow files change over time.

Input : a CSV with columns `repo` (like "owner/name") and `sha`
Output: data/raw/workflows/<owner>__<name>/<sha>/<file>.yml

Run:  python scripts/01_collect_workflows.py data/raw/commits.csv
"""

import base64
import csv
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("GITHUB_TOKEN")
HEADERS = {"Accept": "application/vnd.github+json"}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

OUT_DIR = Path("data/raw/workflows")


def get(url, params=None):
    """GET with simple rate-limit handling. Returns JSON, or None if not found."""
    while True:
        r = requests.get(url, headers=HEADERS, params=params, timeout=30)
        if r.status_code == 404:
            return None  # repo deleted, or no .github/workflows folder at this commit
        if r.status_code in (403, 429):
            # out of API calls: wait until the limit resets
            reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset - time.time(), 5)
            print(f"  rate limited, sleeping {wait:.0f}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r.json()


def fetch_workflows(repo, sha):
    folder = OUT_DIR / repo.replace("/", "__") / sha
    if folder.exists():
        return "cached"  # already done: lets us stop and restart safely

    listing = get(f"https://api.github.com/repos/{repo}/contents/.github/workflows",
                  params={"ref": sha})
    folder.mkdir(parents=True, exist_ok=True)
    if not listing:
        return "no workflows"

    for item in listing:
        if not item["name"].endswith((".yml", ".yaml")):
            continue
        file_json = get(item["url"])  # this URL already includes ?ref=sha
        text = base64.b64decode(file_json["content"]).decode("utf-8", errors="replace")
        (folder / item["name"]).write_text(text, encoding="utf-8")
    return f"{len(listing)} files"


def main(csv_path):
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    print(f"{len(rows)} commits to process")
    for i, row in enumerate(rows, 1):
        status = fetch_workflows(row["repo"], row["sha"])
        print(f"[{i}/{len(rows)}] {row['repo']} {row['sha'][:7]}: {status}")


# TODO (next step, try it yourself first):
# Write a function `skip_rules(yaml_text)` that uses `yaml.safe_load` and returns:
#   has_paths_filter        -> any trigger under `on:` has `paths` or `paths-ignore`
#   has_concurrency_cancel  -> `concurrency: ... cancel-in-progress: true`
# Watch out: PyYAML reads the key `on:` as the boolean True, not the string "on".

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/01_collect_workflows.py <commits.csv>")
    main(sys.argv[1])
