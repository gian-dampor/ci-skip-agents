"""
Step 3: sort every repo by WHEN its CI starts (the `on:` part of each workflow).

This is the TA's idea: AgentPack commits are often on side branches, so CI only
runs on them if the repo runs CI on pushes to ALL branches.

Each repo gets one class:
  push-all      some workflow runs on every push, any branch   -> best for us
  push-some     push only on certain branches (like main)      -> maybe
  no-push       only pull_request / schedule / manual triggers -> agent commits won't get CI
  no-ci         repo has no workflow files
  repo-gone     repo was deleted or made private

We also look for skip rules inside the workflow files:
  has_paths_filter        `paths` / `paths-ignore` (skip when only some files change)
  has_concurrency_cancel  newer push cancels the older run
  custom_skip_logic       an `if:` that checks for words like "skip" or "ignore",
                          e.g.  if: "!contains(github.event.head_commit.message, 'skip')"

Input : data/raw/workflows/   (from script 01)
Output: data/processed/repos.csv

Run:  python scripts/old/02_classify_repos.py
"""

import csv
import json
import re
from collections import Counter
from pathlib import Path

import yaml

WF_DIR = Path("data/raw/workflows")
OUT = Path("data/processed/repos.csv")

# contains(..., 'skip')  /  startsWith(..., '[ignore')  and similar
CUSTOM_SKIP_RE = re.compile(r"(contains|startsWith|endsWith)\([^)]*(skip|ignore)", re.IGNORECASE)


def triggers_of(wf):
    """Return the `on:` part as a dict like {"push": {...}, "pull_request": None}."""
    on = wf.get("on", wf.get(True))  # PyYAML reads the key `on` as True
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {t: None for t in on}
    if isinstance(on, dict):
        return on
    return {}


def push_scope(push):
    """How widely does this push trigger fire? 'all', 'some', or 'tags-only'."""
    if not isinstance(push, dict):
        return "all"                        # plain `push` with no settings
    branches = push.get("branches")
    if branches:
        branches = branches if isinstance(branches, list) else [branches]
        return "all" if any(b in ("*", "**") for b in branches) else "some"
    if push.get("branches-ignore"):
        return "all"                        # every branch except a few
    if push.get("tags") or push.get("tags-ignore"):
        return "tags-only"                  # only fires when you push a tag
    return "all"                            # e.g. only `paths` set: still every branch


def classify(folder):
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    info = {"repo": meta["repo"], "n_workflows": len(meta["workflows"]), "triggers": "",
            "has_paths_filter": False, "has_concurrency_cancel": False,
            "custom_skip_logic": False, "custom_skip_example": ""}
    if not meta["repo_found"]:
        return {**info, "class": "repo-gone"}
    if not meta["workflows"]:
        return {**info, "class": "no-ci"}

    scopes, all_triggers = set(), set()
    for name in meta["workflows"]:
        text = (folder / name).read_text(encoding="utf-8")
        try:
            wf = yaml.safe_load(text) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(wf, dict):
            continue
        trig = triggers_of(wf)
        all_triggers.update(map(str, trig))
        if "push" in trig:
            scopes.add(push_scope(trig["push"]))
        for settings in trig.values():
            if isinstance(settings, dict) and ("paths" in settings or "paths-ignore" in settings):
                info["has_paths_filter"] = True
        conc = wf.get("concurrency")
        if isinstance(conc, dict) and conc.get("cancel-in-progress") is True:
            info["has_concurrency_cancel"] = True
        match = CUSTOM_SKIP_RE.search(text)
        if match and not info["custom_skip_logic"]:
            info["custom_skip_logic"] = True
            line = text[:match.start()].count("\n")
            info["custom_skip_example"] = f"{name}: {text.splitlines()[line].strip()[:150]}"

    info["triggers"] = ";".join(sorted(all_triggers))
    if "all" in scopes:
        cls = "push-all"
    elif "some" in scopes:
        cls = "push-some"
    else:
        cls = "no-push"
    return {**info, "class": cls}


def main():
    folders = [f for f in WF_DIR.iterdir() if (f / "meta.json").exists()]
    if not folders:
        print("No workflow data yet. Run script 01 first.")
        return
    rows = [classify(f) for f in folders]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    counts = Counter(r["class"] for r in rows)
    print(f"\n{len(rows)} repos:")
    for cls in ["push-all", "push-some", "no-push", "no-ci", "repo-gone"]:
        print(f"  {cls:10} {counts[cls]}")
    print(f"\nRepos with custom skip logic: {sum(r['custom_skip_logic'] for r in rows)}"
          "  (open repos.csv and check these by hand)")
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()
